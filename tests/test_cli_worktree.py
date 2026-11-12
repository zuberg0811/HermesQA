"""app.cli phải nhìn đúng bản code của --head dù working tree đang ở commit khác (lỗi phát hiện 2026-11-12:
repo ở main, --head case/x -> sandbox/context/stale đọc bản main). Không gọi LLM, không cần Docker."""
import os
import subprocess

import pytest

from app import cli


def _git(repo, *args):
    subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "r"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@t"); _git(r, "config", "user.name", "t")
    (r / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(r, "add", "."); _git(r, "commit", "-q", "-m", "main")
    _git(r, "checkout", "-q", "-b", "feat")
    (r / "a.py").write_text("import hashlib\nx = hashlib.md5(b'1')\n", encoding="utf-8")
    _git(r, "add", "."); _git(r, "commit", "-q", "-m", "feat")
    _git(r, "checkout", "-q", "main")
    return str(r)


def test_head_khac_checkout_thi_tao_worktree_dung_ban_code(repo):
    repo_dir, wt = cli._materialize_head(repo, "feat")
    try:
        assert wt is not None and repo_dir == wt and os.path.isdir(wt)
        assert "md5" in open(os.path.join(repo_dir, "a.py"), encoding="utf-8").read()   # bản của feat, không phải main
        assert "md5" not in open(os.path.join(repo, "a.py"), encoding="utf-8").read()   # working tree gốc không bị đụng
    finally:
        cli._drop_worktree(repo, wt)
    assert not os.path.exists(wt)
    out = subprocess.check_output(["git", "-C", repo, "worktree", "list"], text=True)
    assert out.strip().count("\n") == 0                                                  # chỉ còn working tree chính


def test_head_trung_checkout_thi_dung_thang_working_tree(repo):
    assert cli._materialize_head(repo, "HEAD") == (repo, None)
    assert cli._materialize_head(repo, "main") == (repo, None)


def test_head_la_sha_hoac_ref_la(repo):
    sha = subprocess.check_output(["git", "-C", repo, "rev-parse", "feat"], text=True).strip()
    repo_dir, wt = cli._materialize_head(repo, sha[:10])
    try:
        assert wt and "md5" in open(os.path.join(repo_dir, "a.py"), encoding="utf-8").read()
    finally:
        cli._drop_worktree(repo, wt)
    assert cli._materialize_head(repo, "khong-ton-tai") == (repo, None)     # để bước git diff phía sau báo lỗi như cũ
