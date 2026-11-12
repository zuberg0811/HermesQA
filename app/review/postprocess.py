"""Lọc, dedupe, xếp hạng và map finding -> comment GitHub."""
import hashlib

from app.review.schemas import Finding, SEVERITY_RANK
from app.review.diff_utils import ChangedFile, commentable_line


def fingerprint(f: Finding) -> str:
    """Dấu vân tay ổn định giữa các lần chạy, để lần push sau không đăng lại comment cũ.

    Không dùng số dòng (trôi khi thêm/bớt code phía trên) và không dùng tiêu đề của LLM (mỗi lần
    chạy diễn đạt một kiểu). Dùng: file + loại + NỘI DUNG dòng code. Static tool có mã luật ổn định
    nên thêm mã luật để hai luật khác nhau trên cùng một dòng không trùng dấu.
    """
    code = " ".join(f.existing_code.split())
    if f.source == "llm":
        raw = f"{f.file}|llm|{f.category}|{code or ' '.join(f.title.lower().split())}"
    else:
        raw = f"{f.file}|{f.source}|{f.title}|{code or f.line}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def split_new(findings: list[Finding], seen: set[str]) -> tuple[list[Finding], list[Finding]]:
    """Tách (chưa đăng, đã đăng ở lần trước) theo dấu vân tay. Gán luôn f.fingerprint."""
    new, repeated = [], []
    for f in findings:
        f.fingerprint = f.fingerprint or fingerprint(f)
        (repeated if f.fingerprint in seen else new).append(f)
    return new, repeated

SEV_EMOJI = {"critical": "🚨", "high": "🔴", "medium": "🟠", "low": "🟡"}

# Hai finding cách nhau <= DEDUPE_LINE_TOL dòng trong cùng file được coi là cùng vị trí.
DEDUPE_LINE_TOL = 2
# Hai vai LLM cùng chỗ với hai nhãn trong họ này là MỘT lỗi được gọi hai tên (SE "bug: nuốt exception" + QA
# "maintainability: nuốt lỗi" cùng dòng, đo 12/11/2026). "test" và "performance" là khía cạnh riêng -> giữ cả hai.
_SAME_ASPECT = {"bug", "maintainability", "style", "security"}


def _is_llm(f: Finding) -> bool:
    return f.source == "llm"


def _same_spot(a: Finding, b: Finding) -> bool:
    return a.file == b.file and abs(a.line - b.line) <= DEDUPE_LINE_TOL


def _is_duplicate(kept: Finding, new: Finding) -> bool:
    """Quy tắc gộp `new` vào `kept` (kept luôn đứng trước theo thứ tự sort: static trước LLM).

    - Cùng nguồn (static-static, LLM-LLM): phải cùng category, hoặc với LLM-LLM là
      hai category cùng họ (_SAME_ASPECT). Hai vai LLM (SE, QA) cố ý báo hai khía
      cạnh khác nhau của cùng đoạn code (bug + thiếu test) — gộp theo vị trí bất kể
      nhãn sẽ mất lỗi thật (đo được: mất 2 TP trên bộ Python), nên "test" không
      bao giờ bị gộp vào nhãn khác. Nhãn của finding bị gộp đi vào `categories`.
    - Khác nguồn (static tool vs LLM): cùng vị trí là đủ, VỚI điều kiện finding
      LLM không nghiêm trọng hơn finding static. Lý do gộp: hai bên dùng hai
      taxonomy khác nhau cho cùng một lỗi (ruff E711 gọi là "bug", LLM gọi là
      "maintainability"), và LLM đã được dặn KHÔNG lặp lại lỗi static nên thứ nó
      báo thêm ngay tại đó thường là nhận xét phụ về cùng đoạn code. Đòi cùng
      category làm bước gộp gần như vô hiệu (FP của `both` ~ tổng FP hai nguồn).
      Lý do có điều kiện severity: LLM tự chấm severity và hay thổi phồng; nếu
      nó cho rằng chỗ đó có lỗi nặng hơn thứ static thấy (semgrep "medium" cạnh
      nil-deref "critical"), đó là hai lỗi khác nhau — giữ cả hai. Nhờ vậy
      `conclusion()` (chỉ nhìn finding chính) không bao giờ bỏ sót critical.
    """
    if not _same_spot(kept, new):
        return False
    if not _is_llm(kept) and not _is_llm(new):
        # Static-static: chỉ gộp khi ĐÚNG cùng một dòng, bất kể category. Hai công cụ chỉ cùng một dòng gần
        # như luôn là cùng một lỗi với hai nhãn (hadolint DL3004 "devops" vs semgrep no-sudo "security" — đo
        # được 7 FP kiểu này trên bộ Python), và người đọc muốn một comment mỗi dòng, các luật khác đính kèm.
        # KHÔNG nới ra ±DEDUPE_LINE_TOL dòng kể cả khi cùng category: hai luật static là hai mô tả tất định
        # về hai dòng khác nhau (stale CI-ACTION-V12 dòng 5 bị gộp mất vào EOL-RUNNER dòng 3 cùng "devops";
        # PY-BLOCKING-ASYNC dòng 5 mất vào PY-SLEEP-ASYNC dòng 4 — kiểm tra 2026-11-12).
        # Hạn chế: nhãn category/severity của cụm lấy theo finding chính (nặng nhất); các nhãn còn lại
        # chỉ còn trong phần đính kèm.
        return kept.line == new.line
    if kept.category == new.category:
        return True
    if _is_llm(kept) and _is_llm(new):
        return kept.category in _SAME_ASPECT and new.category in _SAME_ASPECT
    if _is_llm(kept) == _is_llm(new):
        return False
    return SEVERITY_RANK[new.severity] <= SEVERITY_RANK[kept.severity]


def _attach(primary: Finding, other: Finding) -> None:
    """Đính finding bị gộp vào finding chính để comment không mất thông tin.
    Category khác nhau thì ghi vào `categories` phụ (eval/score.py và policy đọc được), không chỉ vào văn bản."""
    for c in (other.category, *other.categories):
        if c and c != primary.category and c not in primary.categories:
            primary.categories.append(c)
    note = " ".join(other.explanation.split())
    if len(note) > 300:
        note = note[:297] + "..."
    sep = chr(10) * 2
    primary.explanation = f"{primary.explanation.rstrip()}{sep}_Cùng vị trí ({other.role}): **{other.title}** — {note}_"


def dedupe(findings: list[Finding]) -> list[Finding]:
    """Gộp finding trùng vị trí (xem `_is_duplicate`), giữ 1 finding chính mỗi cụm.

    Finding chính là cái đứng trước theo thứ tự: static tool trước LLM (mô tả
    tất định, không bịa), rồi severity, rồi confidence. Cùng category mà hai
    bên cùng thấy thì severity của cụm lấy mức cao nhất — không hạ mức.
    Finding bị gộp được đính vào explanation của finding chính.
    """
    kept: list[Finding] = []
    for f in sorted(findings, key=lambda x: (_is_llm(x), -SEVERITY_RANK[x.severity], -x.confidence)):
        k = next((k for k in kept if _is_duplicate(k, f)), None)
        if k is None:
            kept.append(f)
            continue
        if k.category == f.category and SEVERITY_RANK[f.severity] > SEVERITY_RANK[k.severity]:
            k.severity = f.severity
        _attach(k, f)
    return kept


def apply_policy(findings: list[Finding], files: list[ChangedFile], min_conf: float, min_sev: str, max_comments: int,
                 min_conf_by_role: dict[str, float] | None = None):
    """Lọc theo ngưỡng rồi chia (đăng inline, phần dư). `min_conf_by_role` ({vai: ngưỡng}, xem
    settings.min_confidence_by_role) chỉ đè min_conf khi cao hơn: vai hay báo nhầm (QA) phải chắc hơn mới được đăng."""
    by_path = {f.path: f for f in files}
    by_role = min_conf_by_role or {}
    inline, overflow = [], []
    for f in sorted(findings, key=lambda x: (-SEVERITY_RANK[x.severity], -x.confidence)):
        threshold = max(min_conf, by_role.get(f.role, 0.0))
        if f.confidence < threshold or SEVERITY_RANK[f.severity] < SEVERITY_RANK[min_sev]:
            continue
        cf = by_path.get(f.file)
        line = commentable_line(cf, f.line) if cf else None
        if line and len(inline) < max_comments:
            f.line = line
            inline.append(f)
        else:
            overflow.append(f)
    return inline, overflow


def to_github_comment(f: Finding) -> dict:
    body = f"{SEV_EMOJI[f.severity]} **[{f.severity.upper()} · {f.category}] {f.title}**\n\n{f.explanation}"
    if f.suggested_fix:
        fix = f.suggested_fix.strip()
        body += f"\n\n**Gợi ý sửa:**\n```\n{fix}\n```" if "\n" in fix or len(fix) > 60 else f"\n\n**Gợi ý sửa:** {fix}"
    body += f"\n\n<sub>{f.role} · confidence {f.confidence:.0%} · 👍/👎 hoặc trả lời để HermesQA học</sub>"
    # Dấu ẩn (GitHub không hiển thị HTML comment) nối comment này với finding, để phản hồi
    # của người (reply / reaction) tìm về đúng finding — xem app/feedback.py.
    f.fingerprint = f.fingerprint or fingerprint(f)
    body += f"\n<!-- hermesqa:fp={f.fingerprint} -->"
    return {"path": f.file, "line": f.line, "side": "RIGHT", "body": body}


def conclusion(findings: list[Finding], block_on_critical: bool) -> str:
    has_crit = any(f.severity == "critical" for f in findings)
    if has_crit and block_on_critical:
        return "failure"
    if has_crit or any(f.severity == "high" for f in findings):
        return "neutral"
    return "success"
