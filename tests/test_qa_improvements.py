"""Cải thiện vai QA (12/11/2026): bằng chứng về test (testcheck), gộp nhãn cùng họ giữa hai vai LLM,
ngưỡng confidence theo vai, gọi lại khi nhà cung cấp quá tải (503/timeout) và chạy lại vai lỗi."""
import os
os.environ.setdefault("GITHUB_APP_ID", "1")
os.environ.setdefault("GITHUB_WEBHOOK_SECRET", "x")

from types import SimpleNamespace as NS

import httpx
import pytest
from openai import APIStatusError, APITimeoutError

from app.config import settings
from app.review import postprocess, testcheck
from app.review.agent import OpenAICompatBackend, transient_wait
from app.review.diff_utils import parse_diff
from app.review.pipeline import run_llm_review
from app.review.schemas import AgentOutput, Finding

DIFF = "\n".join([
    "diff --git a/app/utils.py b/app/utils.py",
    "--- a/app/utils.py",
    "+++ b/app/utils.py",
    "@@ -1,2 +1,8 @@",
    " import os",
    " ",
    "+def parse_duration(text):",
    "+    return int(text[:-1])",
    "+",
    "+def safe_int(value, default=0):",
    "+    return int(value)",
    "+",
    "diff --git a/tests/test_utils.py b/tests/test_utils.py",
    "--- a/tests/test_utils.py",
    "+++ b/tests/test_utils.py",
    "@@ -1,1 +1,3 @@",
    " from app.utils import safe_int",
    "+def test_safe_int():",
    "+    assert safe_int('4') == 4",
    "",
])
META = {"pr_number": 1, "title": "t", "body": ""}


def _files():
    return parse_diff(DIFF, [])


def _by_path():
    return {f.path: f for f in _files()}


def _repo(tmp_path, with_tests=True):
    (tmp_path / "app").mkdir(parents=True)
    (tmp_path / "app" / "utils.py").write_text(
        "import os\n\ndef parse_duration(text):\n    return int(text[:-1])\n\ndef safe_int(value, default=0):\n    return int(value)\n",
        encoding="utf-8")
    if with_tests:
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "test_utils.py").write_text(
            "from app.utils import safe_int\ndef test_safe_int():\n    assert safe_int('4') == 4\n", encoding="utf-8")
    return str(tmp_path)


def _f(file="app/utils.py", line=3, cat="test", title="Thiếu test cho parse_duration", expl="", role="QA",
       sev="medium", conf=0.8, source="llm"):
    return Finding(file=file, line=line, severity=sev, category=cat, title=title, explanation=expl or title,
                   confidence=conf, role=role, source=source)


# ---------- Đề xuất 1 + 2: bằng chứng về test ----------

def test_new_symbols_and_test_index(tmp_path):
    assert testcheck.new_symbols(_by_path()["app/utils.py"]) == {"parse_duration": 3, "safe_int": 6}
    idx = testcheck.TestIndex(_repo(tmp_path), _files())
    assert idx.files == ["tests/test_utils.py"] and idx.changed_tests == ["tests/test_utils.py"]
    assert idx.tests_for("safe_int") == ["tests/test_utils.py"]
    assert idx.tests_for("parse_duration") == []
    assert idx.tests_for("safe") == []                      # phải khớp nguyên từ, không khớp tiền tố
    empty = testcheck.TestIndex(str(tmp_path / "khong-ton-tai"))
    assert not empty.has_tests


def test_prompt_section_lists_new_symbols_with_test_status(tmp_path):
    idx = testcheck.TestIndex(_repo(tmp_path), _files())
    text = testcheck.prompt_section(idx, _files(), se_present=True)
    assert "Bằng chứng về test" in text
    assert "app/utils.py:6 safe_int — đã có test: tests/test_utils.py" in text
    assert "app/utils.py:3 parse_duration — CHƯA có file test nào nhắc tới" in text
    assert "File test thay đổi trong PR: tests/test_utils.py" in text
    assert "Vai SE đang review cùng PR" in text
    assert "Vai SE" not in testcheck.prompt_section(idx, _files(), se_present=False)
    no_tests = testcheck.prompt_section(testcheck.TestIndex(_repo(tmp_path / "x", with_tests=False)), _files(), False)
    assert "KHÔNG có file test nào" in no_tests


def test_drop_missing_test_claims_only_when_named_function_is_tested(tmp_path):
    idx = testcheck.TestIndex(_repo(tmp_path), _files())
    untested = _f(title="Thiếu test cho parse_duration")
    tested = _f(line=6, title="Hàm safe_int không có test", expl="safe_int mới thêm chưa được kiểm thử")
    unnamed = _f(title="Thiếu test cho nhánh lỗi", expl="Không có test cho trường hợp chuỗi rỗng")
    not_test = _f(line=6, cat="bug", title="safe_int không bắt ValueError")
    english = _f(line=6, title="Missing tests for safe_int")
    kept, removed = testcheck.drop_missing_test_claims([untested, tested, unnamed, not_test, english], idx, _by_path())
    assert [k.title for k in kept] == [untested.title, unnamed.title, not_test.title]
    assert [r["title"] for r in removed] == [tested.title, english.title]
    assert removed[0]["ground"] == "T" and "tests/test_utils.py" in removed[0]["reason"]
    assert removed[0]["finding"]["title"] == tested.title    # giữ nguyên finding để chấm lại offline
    # repo không có file test -> không chứng minh được gì -> không loại
    none = testcheck.TestIndex(_repo(tmp_path / "y", with_tests=False), _files())
    assert testcheck.drop_missing_test_claims([tested], none, _by_path()) == ([tested], [])


def test_drop_keeps_regression_test_claim_for_existing_function(tmp_path):
    """Hàm CŨ bị sửa (def nằm ở dòng ngữ cảnh, chỉ thân hàm là dòng '+'): test có sẵn không chứng minh nhánh mới
    đã được kiểm -> nhận xét "thiếu regression test" phải được giữ (eval 12/11: case bugfix-no-regression-test)."""
    diff = "\n".join([
        "diff --git a/app/utils.py b/app/utils.py", "--- a/app/utils.py", "+++ b/app/utils.py",
        "@@ -1,2 +1,4 @@",
        " def chunk(items, size):",
        "+    if size <= 0:",
        "+        raise ValueError('size must be positive')",
        "     return [items[i:i + size] for i in range(0, len(items), size)]",
        "",
    ])
    files = parse_diff(diff, [])
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_utils.py").write_text("from app.utils import chunk\ndef test_chunk():\n    assert chunk([1], 1)\n", encoding="utf-8")
    idx = testcheck.TestIndex(str(tmp_path), files)
    assert idx.tests_for("chunk") == ["tests/test_utils.py"]
    claim = _f(line=2, title="Bug fix chunk(size <= 0) thiếu regression test")
    assert testcheck.drop_missing_test_claims([claim], idx, {f.path: f for f in files}) == ([claim], [])


# ---------- Đề xuất 3: gộp hai vai LLM cùng chỗ khi nhãn cùng họ ----------

def test_dedupe_merges_llm_roles_with_same_aspect_but_keeps_test_apart():
    se = _f(line=14, cat="bug", title="Nuốt exception", role="SE", conf=0.9)
    qa = _f(line=14, cat="maintainability", title="Nuốt lỗi (silent failure)", role="QA", conf=0.9)
    kept = postprocess.dedupe([se, qa])
    assert len(kept) == 1 and kept[0].title == "Nuốt exception"
    assert "maintainability" in kept[0].categories and "Nuốt lỗi" in kept[0].explanation
    # "test" là khía cạnh riêng của QA, "performance" cũng vậy -> không gộp
    assert len(postprocess.dedupe([_f(line=14, cat="bug", role="SE"), _f(line=15, cat="test", role="QA")])) == 2
    assert len(postprocess.dedupe([_f(line=14, cat="bug", role="SE"), _f(line=14, cat="performance", role="QA")])) == 2


# ---------- Đề xuất 4: ngưỡng confidence theo vai ----------

def test_apply_policy_role_threshold():
    files = _files()
    se = _f(line=3, cat="bug", title="se", role="SE", conf=0.65)
    qa = _f(line=6, cat="test", title="qa", role="QA", conf=0.65)
    inline, overflow = postprocess.apply_policy([se, qa], files, 0.6, "medium", 10)
    assert {f.title for f in inline} == {"se", "qa"}
    inline, overflow = postprocess.apply_policy([se, qa], files, 0.6, "medium", 10, min_conf_by_role={"QA": 0.7})
    assert [f.title for f in inline] == ["se"] and overflow == []
    assert settings.min_confidence_roles() == {"QA": 0.7}
    assert type(settings)(min_confidence_by_role="QA=0.75,DevOps=abc,SE", github_app_id="1",
                          github_webhook_secret="x").min_confidence_roles() == {"QA": 0.75}


# ---------- Đề xuất 6: gọi lại khi quá tải, chạy lại vai lỗi ----------

def _status_error(code):
    return APIStatusError("overloaded", response=httpx.Response(code, request=httpx.Request("POST", "http://x")), body=None)


def test_transient_wait_classifies_errors():
    w = settings.llm_retry_wait
    assert transient_wait(_status_error(503), 0) == w and transient_wait(_status_error(529), 1) == 2 * w
    assert transient_wait(_status_error(400), 0) is None
    assert transient_wait(APITimeoutError(httpx.Request("POST", "http://x")), 0) == w


def test_openai_backend_retries_on_503_then_succeeds(monkeypatch):
    import app.review.agent as agent_mod
    sleeps = []
    monkeypatch.setattr(agent_mod.time, "sleep", lambda s: sleeps.append(s))
    ok = NS(choices=[NS(message=NS(content='{"summary":"s","findings":[]}'))], usage=NS(prompt_tokens=3, completion_tokens=2))
    calls = []

    def create(**kw):
        calls.append(kw)
        if len(calls) == 1:
            raise _status_error(503)
        return ok

    be = OpenAICompatBackend()
    be.client = NS(chat=NS(completions=NS(create=create)))
    assert be.run("SE", "p").summary == "s" and len(calls) == 2 and sleeps == [settings.llm_retry_wait]

    def always(**kw):
        raise _status_error(503)
    be.client = NS(chat=NS(completions=NS(create=always)))
    with pytest.raises(APIStatusError):
        be.run("SE", "p")

    def bad_request(**kw):
        raise _status_error(400)
    be.client = NS(chat=NS(completions=NS(create=bad_request)))
    n_before = len(sleeps)
    with pytest.raises(APIStatusError):
        be.run("SE", "p")
    assert len(sleeps) == n_before                           # 400 không phải lỗi tạm thời -> không đợi, không gọi lại


class _FlakyQA:
    """QA lỗi ở lần gọi đầu (như 503 của Gemini), lần sau trả nhận xét; SE luôn ổn."""
    def __init__(self):
        self.prompts = []
        self.qa_calls = 0

    def run(self, role, prompt):
        self.prompts.append((role, prompt))
        if role == "QA":
            self.qa_calls += 1
            if self.qa_calls == 1:
                raise RuntimeError("Error code: 503 - high demand")
            return AgentOutput(summary="QA xong", findings=[
                _f(line=3, title="Thiếu test cho parse_duration", expl="parse_duration mới thêm không có test"),
                _f(line=6, title="Thiếu test cho safe_int", expl="safe_int không có test"),
            ])
        return AgentOutput(summary="SE xong", findings=[_f(line=4, cat="bug", title="int() không bắt lỗi", role="SE")])

    def run_json(self, role, prompt, system=None):
        return {"remove": []}


def test_pipeline_retries_failed_role_once_without_duplicates(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "role_retry_wait", 0)
    steps = []
    be = _FlakyQA()
    res = run_llm_review(be, ["SE", "QA"], _files(), _repo(tmp_path), META, [], verify_mode="off",
                         on_step=lambda n, d="": steps.append(n))
    assert res.failed_roles == [] and res.role_stats["QA"]["retried"] == 1 and res.role_stats["QA"]["failed"] == 1
    assert "QA:failed" in steps and "QA:retry" in steps and steps.count("QA:done") == 1
    qa_titles = sorted(f.title for f in res.findings if f.role == "QA")
    assert qa_titles == ["Thiếu test cho parse_duration"]           # safe_int đã có test -> bị testcheck loại
    assert res.stats["removed_by_testcheck"] == 1 and res.removed[-1]["ground"] == "T"
    assert res.role_stats["QA"]["raw"] == 2 and res.role_stats["QA"]["kept"] == 1
    assert res.summaries["QA"] == "QA xong"
    qa_prompt = next(p for r, p in be.prompts if r == "QA")
    assert "Bằng chứng về test" in qa_prompt and "safe_int — đã có test" in qa_prompt
    assert "Vai SE đang review cùng PR" in qa_prompt
    se_prompt = next(p for r, p in be.prompts if r == "SE")
    assert "Bằng chứng về test" not in se_prompt


def test_pipeline_role_retry_can_be_disabled(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "role_retry_wait", -1)
    res = run_llm_review(_FlakyQA(), ["SE", "QA"], _files(), _repo(tmp_path), META, [], verify_mode="off")
    assert res.failed_roles == ["QA"] and "lỗi khi chạy" in res.summaries["QA"]
    assert [f.role for f in res.findings] == ["SE"]
