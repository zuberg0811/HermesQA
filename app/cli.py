"""CLI chạy review offline trên repo local — dùng để dev nhanh và chạy eval cho đồ án.
Dùng chung app.review.pipeline với worker, để hai đường chạy không lệch nhau.
Ví dụ:
  python -m app.cli --repo ./some-repo --base main --head feature-x --out report.md
  python -m app.cli --repo . --diff-file pr.diff --skip-static
"""
import argparse
import json
import logging
import os
import shutil
import subprocess
import tempfile

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("hermesqa.cli")

from app.config import settings
from app.review import postprocess, report, static_tools
from app.review.agent import get_backend
from app.review.diff_utils import parse_diff
from app.review.pipeline import LLMReview, attach_code_to_static, run_llm_review, scope_static_to_diff
from app.review.router import select_roles
from app.review.schemas import ReviewConfig
from app.review.static_tools import collect as collect_static
from app.runlog import RunContext


def _model_name() -> str:
    return settings.anthropic_model if settings.agent_backend == "anthropic" else settings.llm_model
import yaml


def _git(repo: str, *args: str) -> str:
    return subprocess.check_output(["git", "-C", repo, *args], text=True, encoding="utf-8", errors="replace").strip()


def _materialize_head(repo: str, head: str) -> tuple[str, str | None]:
    """Trả (thư mục chứa đúng bản code của `head`, worktree tạm cần xoá hoặc None).

    Diff lấy bằng `git diff base...head` luôn đúng, nhưng sandbox static mount thư mục trên đĩa, context cho LLM
    (diff_utils.file_context) và stale (_read_lines) cũng đọc file trên đĩa. Nếu working tree đang ở commit khác
    `head` (ví dụ repo ở main, --head feature-x) thì ba bước đó nhìn nhầm bản cũ: bandit ra 0 trên case md5 khi
    tree ở main, ra B324 khi checkout đúng nhánh (kiểm tra 2026-11-12). Vì vậy khi head khác HEAD, tạo một
    `git worktree` tạm trỏ đúng commit đó và dùng nó làm repo_dir; cùng commit thì dùng thẳng working tree
    (giữ được thay đổi chưa commit khi --head HEAD, mặc định)."""
    try:
        cur = _git(repo, "rev-parse", "HEAD")
        want = _git(repo, "rev-parse", f"{head}^{{commit}}")
    except subprocess.CalledProcessError:
        return repo, None                    # repo chưa có commit / head lạ: để bước sau báo lỗi như cũ
    if cur == want:
        return repo, None
    wt = tempfile.mkdtemp(prefix="hqa-wt-")  # thư mục rỗng: git worktree add chấp nhận
    subprocess.run(["git", "-C", repo, "worktree", "add", "--detach", "-q", wt, want], check=True)
    log.info("head %s khác commit đang checkout -> worktree tạm %s", head, wt)
    return wt, wt


def _drop_worktree(repo: str, wt: str) -> None:
    subprocess.run(["git", "-C", repo, "worktree", "remove", "--force", wt], capture_output=True)
    shutil.rmtree(wt, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--base", default="main")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--diff-file", help="dùng diff sẵn thay vì git diff")
    ap.add_argument("--out", default="report.md")
    ap.add_argument("--json", help="ghi findings ra JSON (cho eval)")
    ap.add_argument("--meta", help="ghi thông tin phụ ra JSON: file bị bỏ qua, finding bị loại, thống kê ghim")
    ap.add_argument("--skip-static", action="store_true")
    ap.add_argument("--no-stale", action="store_true", help="không quét khoá hết hạn / code lỗi thời (app.review.stale)")
    ap.add_argument("--stale-scope", choices=["diff", "file"], help="code lỗi thời: chỉ dòng '+' (diff, mặc định) hay cả file thay đổi")
    ap.add_argument("--verify", choices=["factcheck", "legacy", "off"],
                    help="bước kiểm chứng sau khi LLM sinh finding (mặc định: VERIFY_MODE trong cấu hình)")
    ap.add_argument("--no-verify", action="store_true", help="tương đương --verify off")
    ap.add_argument("--roles", help="VD: SE,QA")
    ap.add_argument("--run-source", default="cli", help="nhãn nguồn trong run log: cli | eval")
    ap.add_argument("--no-runlog", action="store_true", help="không ghi nhật ký lần chạy (dashboard)")
    ap.add_argument("--profile", help="profile LLM khai báo trong .env (LLM_<TÊN>_MODEL...), VD: gemini | muse; "
                                      "mặc định: LLM_PROFILE hoặc LLM_BASE_URL/LLM_MODEL")
    ap.add_argument("--memory-file", help="ghi chú repo (lớp 1-3 tự học) nạp từ FILE thay vì DB: JSON [{note, source, kind, "
                                          "file, category}] hoặc .md mỗi dòng một ghi chú; chọn theo lô file như worker")
    ap.add_argument("--reflect-out", help="sau review, agent tự rút ghi chú về repo (lớp 2) và NỐI vào file JSON này; "
                                          "trỏ cùng file với --memory-file để mô phỏng chuỗi PR của một repo (A/B memory)")
    a = ap.parse_args()

    if a.profile:
        try:
            settings.use_profile(a.profile)
        except ValueError as e:
            raise SystemExit(f"--profile: {e}")
    log.info("model: %s (%s)", _model_name(), settings.llm_profile or settings.agent_backend)

    if a.diff_file:
        diff = open(a.diff_file, encoding="utf-8").read()
    else:
        diff = subprocess.check_output(["git", "-C", a.repo, "diff", f"{a.base}...{a.head}"],
                                       text=True, encoding="utf-8", errors="replace")

    # --diff-file: người dùng tự chịu trách nhiệm working tree khớp diff (aacr_eval/demo đã checkout đúng commit)
    repo_dir, worktree = (a.repo, None) if a.diff_file else _materialize_head(a.repo, a.head)
    try:
        return _review(a, diff, repo_dir)
    finally:
        if worktree:
            _drop_worktree(a.repo, worktree)


def _review(a, diff: str, repo_dir: str) -> int:
    """Toàn bộ pipeline review; `repo_dir` chứa đúng bản code của --head (xem _materialize_head)."""
    cfg_path = os.path.join(repo_dir, ".hermesqa.yml")
    cfg = ReviewConfig.model_validate(yaml.safe_load(open(cfg_path, encoding="utf-8")) or {}) if os.path.exists(cfg_path) else ReviewConfig()
    files = [f for f in parse_diff(diff, cfg.ignore) if not f.is_binary and not f.is_deleted]
    if not files:
        print("Không có file để review"); return 0
    changed = {f.path for f in files}

    pr_meta = {"pr_number": 0, "title": f"{a.base}..{a.head}", "body": "", "owner": "local", "repo": os.path.basename(os.path.abspath(a.repo)), "head_sha": a.head}
    ctx = None if a.no_runlog else RunContext(a.run_source, pr_meta, _model_name())
    step = ctx.step if ctx else (lambda name, detail="": None)

    static = []
    tools = None
    if not a.skip_static:
        step("static", "quét trong sandbox")
        from app.sandbox import run_static_analysis   # import muộn: --skip-static không cần Docker SDK
        out_dir = tempfile.mkdtemp(prefix="hqa-out-")
        run_static_analysis(repo_dir, out_dir, targets=sorted(changed))
        all_static = collect_static(out_dir)
        static = scope_static_to_diff([f for f in all_static if f.file in changed], files)
        tools = static_tools.tool_status(out_dir, all_static)
        for name, st in tools.items():
            if st["state"] == "failed":
                log.error("cong cu static THAT BAI: %s (ket qua thieu phan cua no)", name)
    if settings.stale_enabled and not a.no_stale:
        # Khoá hết hạn / code lỗi thời: thuần Python, chạy cả khi --skip-static (trang web demo không có Docker)
        from app.review import stale
        step("stale", "tìm khoá hết hạn và code lỗi thời")
        try:
            stale_f = stale.scan(files, repo_dir, scope=a.stale_scope)
            static += stale_f
            tools = {**(tools or {}), "stale": {"state": "ok", "findings": len(stale_f)}}
        except Exception as e:   # như worker: lỗi ở bước phụ này không làm đổ cả review, nhưng report phải nói rõ
            log.exception("stale scan THAT BAI: %s", e)
            tools = {**(tools or {}), "stale": {"state": "failed", "findings": 0}}
    attach_code_to_static(static, files)
    if not a.skip_static:
        step("static:done", f"{len(static)} finding")

    roles = [r for r in a.roles.split(",") if r.strip()] if a.roles is not None else select_roles(files, cfg.roles)
    mode = "off" if a.no_verify else (a.verify or settings.verify_mode)

    # Memory từ file: không cần Postgres, nhưng chọn ghi chú theo lô file + vai y hệt worker (memory.rank_memory)
    mem_rows: list[dict] = []
    repo_memory = ""
    if a.memory_file or a.reflect_out:
        from app import memory   # import muộn: app.memory tạo engine SQLAlchemy, CLI thường không cần DB
        if a.memory_file:
            mem_rows = memory.load_memory_file(a.memory_file)
            repo_memory = memory.memory_from_rows(mem_rows) if mem_rows else ""
            log.info("memory: %d ghi chú từ %s", len(mem_rows), a.memory_file)

    res = LLMReview()
    backend = get_backend() if roles else None
    if roles:
        for role in roles:
            print(f"[agent] {role} ...")
        res = run_llm_review(backend, roles, files, repo_dir, pr_meta, static, cfg.conventions, repo_memory, mode, on_step=step)
        for role in res.failed_roles:
            print(f"[agent] {role} LỖI: {res.summaries.get(role)}")

    step("postprocess", "gộp trùng, lọc theo ngưỡng")
    all_f = postprocess.dedupe(static + res.findings)
    inline, overflow = postprocess.apply_policy(all_f, files, settings.min_confidence, settings.min_severity_to_comment, cfg.max_comments or settings.max_comments_per_pr,
                                                min_conf_by_role=settings.min_confidence_roles())
    final = inline + overflow
    for f in final:
        f.fingerprint = postprocess.fingerprint(f)

    # Lớp 2 ngoài DB: phản tư rồi nối ghi chú vào file (worker làm việc này qua reflect.learn -> repo_memory)
    new_notes: list[dict] = []
    if a.reflect_out and backend is not None and not res.failed_roles:
        from app.review import reflect
        step("reflect", "agent tự rút ghi chú về repo")
        try:
            new_notes = reflect.reflect(backend, pr_meta, final, res.removed, [r["note"] for r in mem_rows], cfg.conventions)
            memory.append_memory_file(a.reflect_out, new_notes)
            log.info("reflect: %d ghi chú mới -> %s", len(new_notes), a.reflect_out)
        except Exception as e:   # như worker: học hỏi không được làm hỏng review
            log.warning("reflect THAT BAI: %s", e)

    md = report.build_markdown(pr_meta, roles, res.summaries, final, settings.llm_model, tools,
                               skipped=res.skipped, removed=res.removed)
    open(a.out, "w", encoding="utf-8").write(md)
    if a.json:
        json.dump([f.model_dump() for f in final], open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.meta:
        os.makedirs(os.path.dirname(os.path.abspath(a.meta)), exist_ok=True)
        json.dump({**res.meta(), "verify_mode": mode, "roles": roles, "memory_notes": len(mem_rows), "reflect_notes": new_notes},
                  open(a.meta, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\n{len(final)} findings -> {a.out}")
    if ctx:
        ctx.finish(source=a.run_source, pr_meta=pr_meta, roles=roles, res=res, static=static, final=final,
                   tools=tools, model=_model_name(), verify_mode=mode, skip_static=a.skip_static,
                   extra={"eval_case": os.path.basename(a.json)[:-5]} if a.run_source == "eval" and a.json else None)
        print(f"[runlog] {ctx.run_id}")
    for f in final:
        print(f"  [{f.severity:8}] {f.file}:{f.line}  {f.title}  ({f.role}, {f.confidence:.0%}, ghim={f.anchor or '-'})")
    for s in res.skipped:
        print(f"  [bỏ qua] {s.path}: {s.reason} {s.detail}")
    if res.failed_roles:
        # báo kết quả KHÔNG đầy đủ để caller (vd eval) biết mà chạy lại
        print(f"\nCẢNH BÁO: {len(res.failed_roles)} vai lỗi: {', '.join(res.failed_roles)}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
