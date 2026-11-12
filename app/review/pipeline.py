"""Phần LLM của pipeline review, dùng CHUNG cho CLI (eval) và worker (GitHub).

Trước đây cli.py và worker.py mỗi bên tự chép một bản các bước này, nên một sửa đổi có thể
được nối vào bên này mà quên bên kia (đã xảy ra với bộ lọc nhiễu bandit — bug D3). Gom về một
hàm để "đường eval đo" và "đường người dùng đi" là cùng một đường.

Thứ tự bước (phần tất định in hoa):
  1. CHỌN FILE gửi LLM (loại secret / generated)            selection.select_for_llm
  2. CHE dòng static tool đánh dấu là bí mật                diff_utils.render_patch(redact)
  3. CHIA FILE theo vai, CHIA LÔ theo ngân sách ký tự       selection.files_for_role / build_batches
  4. LLM review từng lô, kèm checklist theo loại file       agent + rules
  5. LOẠI finding ngoài phạm vi lô, GHIM bằng existing_code diff_utils.anchor_finding
  6. kiểm tra sự thật (LLM nêu căn cứ, PHẦN MỀM kiểm căn cứ) agent.verify
"""
import logging
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from app.config import settings
from app.review import testcheck
from app.review.agent import AgentBackend, build_user_prompt, verify
from app.review.diff_utils import ChangedFile, anchor_finding, file_context, render_patch
from app.review.rules import resolve_rules
from app.review.schemas import Finding
from app.review.selection import Skipped, build_batches, files_for_role, select_for_llm

log = logging.getLogger("hermesqa.pipeline")

STATIC_SUMMARY_LIMIT = 40


@dataclass
class LLMReview:
    findings: list[Finding] = field(default_factory=list)
    summaries: dict[str, str] = field(default_factory=dict)
    failed_roles: list[str] = field(default_factory=list)
    skipped: list[Skipped] = field(default_factory=list)      # file không được (hoặc chỉ được một phần) review
    removed: list[dict] = field(default_factory=list)         # finding bị loại sau khi sinh, kèm lý do
    stats: Counter = field(default_factory=Counter)
    role_stats: dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))   # theo vai: calls, raw, kept, removed, tokens

    def meta(self) -> dict:
        return {"skipped": [s.__dict__ for s in self.skipped], "removed": self.removed,
                "stats": dict(self.stats), "failed_roles": self.failed_roles,
                "role_stats": {r: dict(c) for r, c in self.role_stats.items()}}


def _usage_since(backend, before: tuple[int, int]) -> tuple[int, int]:
    """Token của lượt gọi vừa xong (backend chỉ nhớ lượt gần nhất; mỗi bước pipeline gọi đúng 1 lượt)."""
    cur = getattr(backend, "last_usage", (0, 0))
    return cur if cur != before else (0, 0)


def static_summary_for(static: list[Finding], paths: set[str]) -> str:
    rel = [f for f in static if f.file in paths]
    lines = [f"- {f.file}:{f.line} [{f.severity}] {f.title}: {f.explanation[:120]}" for f in rel[:STATIC_SUMMARY_LIMIT]]
    if len(rel) > STATIC_SUMMARY_LIMIT:
        lines.append(f"- (... và {len(rel) - STATIC_SUMMARY_LIMIT} phát hiện static khác không liệt kê ở đây)")
    return "\n".join(lines)


def _fix_path(path: str, known: list[str]) -> str:
    """LLM hay thêm 'a/', 'b/', './' vào đường dẫn. Đưa về đường dẫn có thật nếu khớp duy nhất."""
    p = path.replace("\\", "/").strip()
    if p in known:
        return p
    for prefix in ("./", "a/", "b/", "/"):
        if p.startswith(prefix) and p[len(prefix):] in known:
            return p[len(prefix):]
    tail = [k for k in known if k.endswith("/" + p) or p.endswith("/" + k)]
    return tail[0] if len(tail) == 1 else p


def scope_static_to_diff(static: list[Finding], files: list[ChangedFile]) -> list[Finding]:
    """Chỉ giữ finding static nằm TRONG hunk của diff (dòng thêm mới hoặc dòng ngữ cảnh quanh đó).

    Công cụ static quét cả file, nên trên repo thật phần lớn cảnh báo rơi vào code không hề thay đổi
    (pilot AACR: 240/275 finding static ngoài hunk). Chúng không phải việc của PR này, và GitHub cũng
    từ chối đăng review comment lên dòng ngoài hunk. File không có trong diff thì bỏ.
    """
    by_path = {f.path: f for f in files}
    kept = []
    for s in static:
        cf = by_path.get(s.file)
        if cf is not None and s.line in cf.new_lines:
            kept.append(s)
    dropped = len(static) - len(kept)
    if dropped:
        log.info("bỏ %d finding static nằm ngoài hunk của diff", dropped)
    return kept


def attach_code_to_static(static: list[Finding], files: list[ChangedFile]) -> None:
    """Gắn nội dung dòng vào finding static (dùng cho dấu vân tay: số dòng trôi giữa các lần push, nội dung thì không)."""
    by_path = {f.path: f for f in files}
    for s in static:
        cf = by_path.get(s.file)
        if cf and not s.existing_code:
            s.existing_code = cf.new_lines.get(s.line, "")
            s.anchor = "tool"


def run_llm_review(backend: AgentBackend, roles: list[str], files: list[ChangedFile], repo_dir: str,
                   pr_meta: dict, static: list[Finding], conventions: str = "", repo_memory="",
                   verify_mode: str | None = None, on_step=None) -> LLMReview:
    """on_step(name, detail): callback tiến độ cho run log/web realtime; None = không báo."""
    mode = verify_mode or settings.verify_mode
    step = on_step or (lambda name, detail="": None)
    res = LLMReview()
    kept, res.skipped = select_for_llm(files)
    by_path = {f.path: f for f in kept}

    redact: dict[str, set[int]] = defaultdict(set)
    for s in static:
        if s.source == "gitleaks":
            redact[s.file].add(s.line)
    res.stats["redacted_lines"] = sum(len(v) for v in redact.values())

    seen_trunc: set[str] = set()
    # Bằng chứng về test cho vai QA (app.review.testcheck): quét repo một lần cho cả lần chạy, chỉ khi có QA.
    tindex = testcheck.TestIndex(repo_dir, kept) if "QA" in roles else None

    def run_role(role: str) -> None:
        """Chạy trọn một vai. Ném lỗi khi một lô hỏng; findings / removed chỉ được ghi vào `res` khi cả vai
        xong, để lần chạy lại (xem cuối hàm) không nhân đôi nhận xét của các lô đã qua."""
        role_files = files_for_role(role, kept)
        if not role_files:
            res.summaries[role] = "Không có file thuộc phạm vi của vai này."
            return
        items = [{"path": f.path,
                  "patch": render_patch(f, redact[f.path]),
                  "context": file_context(repo_dir, f.path, f.added_lines, redact=redact[f.path])}
                 for f in role_files]
        batches, truncated = build_batches(items, settings.max_prompt_chars, settings.max_file_chars)
        for t in truncated:
            if t.path not in seen_trunc:
                seen_trunc.add(t.path)
                res.skipped.append(t)

        rs = res.role_stats[role]
        notes: list[str] = []
        found: list[Finding] = []
        removed_all: list[dict] = []
        raw_n = kept_n = removed_n = 0
        step(f"{role}:start", f"{len(role_files)} file, {len(batches)} lô")
        try:
            for batch in batches:
                paths = [it["path"] for it in batch]
                # repo_memory: chuỗi (như cũ) hoặc callable(paths, role) -> chuỗi: memory chọn theo lô
                # (memory.memory_for_batch) để ghi chú về file khác không chiếm chỗ trong prompt.
                mem = repo_memory(paths, role) if callable(repo_memory) else repo_memory
                extra = ""
                if role == "QA" and tindex is not None:
                    extra = testcheck.prompt_section(tindex, [by_path[p] for p in paths if p in by_path],
                                                     se_present="SE" in roles)
                prompt = build_user_prompt(pr_meta, batch, static_summary_for(static, set(paths)),
                                           conventions, mem, resolve_rules(paths), extra=extra)
                mark = getattr(backend, "last_usage", (0, 0))
                out = backend.run(role, prompt)
                res.stats["llm_calls"] += 1
                res.stats["raw_findings"] += len(out.findings)
                rs["calls"] += 1
                raw_n += len(out.findings)
                tin, tout = _usage_since(backend, mark)
                rs["tokens_in"] += tin; rs["tokens_out"] += tout
                res.stats["tokens_in"] += tin; res.stats["tokens_out"] += tout

                in_scope = []
                for f in out.findings:
                    f.file = _fix_path(f.file, paths)
                    if f.file not in paths:
                        res.stats["dropped_out_of_scope"] += 1
                        removed_all.append({"role": role, "file": f.file, "line": f.line, "title": f.title,
                                            "ground": "scope", "check": "file không nằm trong lô được giao"})
                        continue
                    res.stats["anchor_" + anchor_finding(f, by_path[f.file])] += 1
                    in_scope.append(f)
                out.findings = in_scope

                if mode != "off" and out.findings:
                    res.stats["verify_calls"] += 1
                    rs["verify_calls"] += 1
                    step(f"{role}:verify", f"kiểm chứng {len(out.findings)} nhận xét")
                mark = getattr(backend, "last_usage", (0, 0))
                out, removed = verify(mode, backend, role, out, batch, by_path)
                tin, tout = _usage_since(backend, mark)
                rs["tokens_in"] += tin; rs["tokens_out"] += tout
                res.stats["tokens_in"] += tin; res.stats["tokens_out"] += tout
                removed_all += removed
                res.stats["removed_by_factcheck"] += len(removed)
                removed_n += len(removed)
                if role == "QA" and tindex is not None:
                    # "Thiếu test" cho hàm mà file test của repo đã nhắc tới: phần mềm loại, không cần hỏi model.
                    out.findings, dropped = testcheck.drop_missing_test_claims(out.findings, tindex, by_path, role)
                    removed_all += dropped
                    res.stats["removed_by_testcheck"] += len(dropped)
                    removed_n += len(dropped)
                kept_n += len(out.findings)
                for f in out.findings:
                    f.file = _fix_path(f.file, paths)
                    if mode == "legacy":            # bản cũ sinh lại finding nên phải ghim lại
                        anchor_finding(f, by_path.get(f.file))
                    f.role, f.source = role, "llm"
                found += out.findings
                if out.summary:
                    notes.append(out.summary)
        finally:
            # Ghi đè (không cộng dồn) để lần chạy lại không đếm trùng; calls / tokens cộng dồn vì là chi phí thật.
            rs["raw"], rs["kept"], rs["removed"] = raw_n, kept_n, removed_n
        res.findings += found
        res.removed += removed_all
        res.summaries[role] = " ".join(notes) or "Không có nhận xét."
        step(f"{role}:done", f"giữ {kept_n}/{raw_n} nhận xét")

    def mark_failed(role: str, e: Exception, retried: bool = False) -> None:
        log.exception("role %s failed%s: %s", role, " (lần chạy lại)" if retried else "", e)
        if role not in res.failed_roles:
            res.failed_roles.append(role)
        res.role_stats[role]["failed"] += 1
        step(f"{role}:failed", str(e)[:200])
        res.summaries[role] = f"(lỗi khi chạy: {e})"

    for role in roles:
        try:
            run_role(role)
        except Exception as e:  # một vai lỗi (LLM quá tải, JSON hỏng) không được làm hỏng cả review
            mark_failed(role, e)

    # Vai lỗi được chạy lại ĐÚNG MỘT LẦN sau khi các vai khác xong: cơn quá tải 503 của nhà cung cấp thường qua
    # sau vài chục giây (log worker 2/11: 5/5 lần vai lỗi là 503 hoặc timeout). role_retry_wait < 0 = tắt.
    if res.failed_roles and settings.role_retry_wait >= 0:
        for role in list(res.failed_roles):
            step(f"{role}:retry", f"đợi {settings.role_retry_wait}s rồi chạy lại vai")
            time.sleep(settings.role_retry_wait)
            try:
                run_role(role)
            except Exception as e:
                mark_failed(role, e, retried=True)
                continue
            res.failed_roles.remove(role)
            res.role_stats[role]["retried"] += 1
    return res
