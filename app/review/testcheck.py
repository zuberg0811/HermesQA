"""Bằng chứng về test cho vai QA, tính bằng phần mềm (cải thiện vai QA, 12/11/2026 — đề xuất 1 và 2).

Nhận xét chủ lực của QA là "hàm X mới thêm không có test". Bước kiểm chứng (agent.fact_check) chỉ nhìn
diff/context của file bị nhận xét nên không thể bác loại nhận xét này: trên 142 lần chạy eval, factcheck chưa
từng loại một nhận xét QA nào, và precision QA (0,44–0,70) thấp nhất trong ba vai. Ở đây phần mềm quét các
file test của repo tại commit đang review:
  - TestIndex: danh sách file test + nội dung, tra "tên hàm X có xuất hiện trong file test nào không".
  - prompt_section(): mục "Bằng chứng về test" đưa vào prompt của QA (hàm mới nào đã / chưa có test).
  - drop_missing_test_claims(): sau khi QA trả lời, nhận xét "thiếu test" cho hàm mà file test đã nhắc tới
    bị loại và ghi vào `removed` với ground "T", để report và dashboard thấy được lý do.
Thận trọng: chỉ loại khi nhận xét NÊU TÊN hàm và MỌI tên nêu ra đều có trong file test; không nêu tên thì giữ;
repo không có file test nào thì không loại gì (không chứng minh được).
"""
import logging
import os
import re

from app.review.diff_utils import ChangedFile
from app.review.router import is_test
from app.review.schemas import Finding
from app.review.selection import is_generated_path

log = logging.getLogger("hermesqa.testcheck")

MAX_TEST_FILES = 400
MAX_TEST_FILE_BYTES = 400_000
MIN_SYMBOL_LEN = 3

# Tên hàm / lớp / phương thức được ĐỊNH NGHĨA trên một dòng, cho các ngôn ngữ router.CODE_EXT nhận.
_DEF_PATTERNS = [
    re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\("),                                   # Python
    re.compile(r"^\s*(?:export\s+)?(?:abstract\s+)?class\s+([A-Za-z_]\w*)\b"),                    # Python/JS/TS/Java/Kotlin/C#
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\("),  # JS/TS
    re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"),  # arrow fn
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*\("),                               # Go
    re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+([A-Za-z_]\w*)"),                 # Rust
    re.compile(r"^\s*(?:override\s+|open\s+|private\s+|public\s+|internal\s+)*fun\s+(?:<[^>]*>\s*)?(?:[\w.]+\.)?([A-Za-z_]\w*)\s*\("),  # Kotlin
    re.compile(r"^\s*(?:(?:public|private|protected|internal|static|final|abstract|virtual|override|async|synchronized)\s+)+[\w<>\[\],.?]+\s+([A-Za-z_]\w*)\s*\("),  # Java/C#
    re.compile(r"^\s*def\s+(?:self\.)?([A-Za-z_]\w*[?!]?)"),                                      # Ruby
]
_KEYWORDS = {"if", "for", "while", "switch", "return", "new", "else", "catch", "try", "with", "elif", "case", "do",
             "match", "super", "typeof", "await", "yield", "import", "from", "except", "raise", "assert", "not",
             "and", "or", "in", "is", "def", "class", "function", "func", "fn", "async", "test", "it", "describe"}

# Câu nhận xét là lời khẳng định "thiếu test" (tiếng Việt lẫn tiếng Anh).
_CLAIM_VI = ("thiếu test", "thiếu unit test", "thiếu kiểm thử", "thiếu regression test", "không có test", "chưa có test",
             "chưa được test", "không được test", "chưa có kiểm thử", "chưa được kiểm thử", "không có kiểm thử",
             "chưa có unit test", "không có unit test", "không có regression test", "chưa được kiểm tra bằng test",
             "chưa được bao phủ", "không được bao phủ")
_CLAIM_EN = re.compile(r"\b(?:missing|no|lacks?|without|needs?|add)\s+(?:unit |regression |a |any )?tests?\b|\buntested\b|\bnot (?:covered|tested)\b", re.I)


def defined_symbols(lines: dict[int, str]) -> dict[str, int]:
    """Tên hàm/lớp định nghĩa trong các dòng {số dòng: nội dung} -> dòng đầu tiên gặp."""
    out: dict[str, int] = {}
    for no in sorted(lines):
        row = lines[no]
        for pat in _DEF_PATTERNS:
            m = pat.match(row)
            if m:
                name = m.group(1).rstrip("?!")
                if len(name) >= MIN_SYMBOL_LEN and name not in _KEYWORDS and name not in out:
                    out[name] = no
                break
    return out


def new_symbols(cf: ChangedFile) -> dict[str, int]:
    """Hàm/lớp định nghĩa trên dòng '+' của diff (mới thêm hoặc đổi chữ ký)."""
    return defined_symbols({n: cf.new_lines[n] for n in cf.added_only if n in cf.new_lines})


class TestIndex:
    """File test của repo tại commit đang review (kể cả file test có trong diff) và nội dung của chúng."""

    def __init__(self, repo_dir: str | None, files: list[ChangedFile] | None = None):
        self.files: list[str] = []
        self._texts: dict[str, str] = {}
        self._cache: dict[str, list[str]] = {}
        self.changed_tests = [f.path for f in files or [] if is_test(f.path) and not f.is_deleted and not f.is_binary]
        self._scan(repo_dir)

    def _scan(self, repo_dir: str | None) -> None:
        if not repo_dir or not os.path.isdir(repo_dir):
            return
        for root, dirs, names in os.walk(repo_dir):
            dirs[:] = [d for d in dirs if not d.startswith(".") and not is_generated_path(d + "/x")]
            for name in names:
                rel = os.path.relpath(os.path.join(root, name), repo_dir).replace("\\", "/")
                if not is_test(rel) or is_generated_path(rel):
                    continue
                full = os.path.join(root, name)
                try:
                    if os.path.getsize(full) > MAX_TEST_FILE_BYTES:
                        continue
                    with open(full, encoding="utf-8", errors="replace") as fh:
                        self._texts[rel] = fh.read()
                except OSError:
                    continue
                self.files.append(rel)
                if len(self.files) >= MAX_TEST_FILES:
                    log.info("testcheck: dừng ở %d file test", MAX_TEST_FILES)
                    return

    @property
    def has_tests(self) -> bool:
        return bool(self.files)

    def tests_for(self, symbol: str) -> list[str]:
        """File test có nhắc tới `symbol` như một từ nguyên vẹn."""
        if symbol in self._cache:
            return self._cache[symbol]
        pat = re.compile(r"(?<![\w$])" + re.escape(symbol) + r"(?![\w$])")
        hits = [p for p, text in self._texts.items() if pat.search(text)]
        self._cache[symbol] = hits
        return hits


def prompt_section(index: TestIndex, files: list[ChangedFile], se_present: bool) -> str:
    """Mục "Bằng chứng về test" cho prompt của QA về các file trong một lô."""
    lines = ["# Bằng chứng về test (phần mềm quét toàn bộ repo tại commit này — tin mục này hơn suy đoán)"]
    if index.has_tests:
        sample = ", ".join(index.files[:4]) + (", ..." if len(index.files) > 4 else "")
        lines.append(f"- Repo có {len(index.files)} file test (ví dụ: {sample}).")
    else:
        lines.append("- Repo KHÔNG có file test nào. Nếu báo thiếu test thì gom thành ĐÚNG MỘT nhận xét cho cả PR "
                     "(severity tối đa medium), không báo từng hàm.")
    changed = [p for p in index.changed_tests if any(p == f.path for f in files)]
    if changed:
        lines.append(f"- File test thay đổi trong PR: {', '.join(changed)} → đọc kỹ assertion bị xoá / làm yếu, test bị skip hay comment out.")
    rows = []
    for cf in files:
        if is_test(cf.path):
            continue
        for name, no in new_symbols(cf).items():
            hits = index.tests_for(name)
            status = (f"đã có test: {', '.join(hits[:3])} → KHÔNG báo thiếu test cho hàm này" if hits
                      else "CHƯA có file test nào nhắc tới")
            rows.append(f"  - {cf.path}:{no} {name} — {status}")
    if rows:
        lines.append("- Hàm/lớp MỚI trong diff và test đã nhắc tới tên nó:")
        lines += rows
    else:
        lines.append("- Diff không thêm hàm/lớp mới nào → không báo \"thiếu test cho hàm mới\".")
    if se_present:
        lines.append("- Vai SE đang review cùng PR này: KHÔNG báo bug logic / bảo mật (SE lo), chỉ tập trung test, edge case, rủi ro hồi quy.")
    return "\n".join(lines) + "\n"


def is_missing_test_claim(f: Finding) -> bool:
    text = f"{f.title}\n{f.explanation}".lower()
    return any(k in text for k in _CLAIM_VI) or bool(_CLAIM_EN.search(text))


def drop_missing_test_claims(findings: list[Finding], index: TestIndex, by_path: dict[str, ChangedFile],
                             role: str = "QA") -> tuple[list[Finding], list[dict]]:
    """Loại nhận xét "thiếu test" nêu tên hàm mà file test của repo đã nhắc tới. Trả (giữ, bị loại)."""
    if not index.has_tests:
        return findings, []
    kept, removed = [], []
    for f in findings:
        cf = by_path.get(f.file)
        if f.category != "test" or cf is None or not is_missing_test_claim(f):
            kept.append(f)
            continue
        text = f"{f.title}\n{f.explanation}"
        # Chỉ xét hàm MỚI (định nghĩa trên dòng '+'). Với hàm cũ bị sửa, test có sẵn không chứng minh được là
        # nhánh vừa sửa đã được kiểm: eval 12/11 cho thấy "thiếu regression test cho chunk()" bị loại nhầm vì
        # chunk đã có test từ trước -> sót đáp án duy nhất của case bugfix-no-regression-test.
        named = [s for s in new_symbols(cf) if re.search(r"(?<![\w$])" + re.escape(s) + r"(?![\w$])", text)]
        tested = {s: index.tests_for(s) for s in named}
        if not named or not all(tested.values()):
            kept.append(f)
            continue
        where = sorted({p for hits in tested.values() for p in hits})
        removed.append({"role": role, "file": f.file, "line": f.line, "title": f.title, "ground": "T",
                        "evidence": "; ".join(f"{s}: {', '.join(h[:2])}" for s, h in tested.items())[:200],
                        "reason": f"hàm {', '.join(named)} đã có test trong {', '.join(where[:3])}"[:200],
                        "check": "phần mềm tìm thấy tên hàm trong file test của repo",
                        "finding": f.model_dump()})
        log.info("[%s] loại '%s': %s", role, f.title, removed[-1]["reason"])
    return kept, removed
