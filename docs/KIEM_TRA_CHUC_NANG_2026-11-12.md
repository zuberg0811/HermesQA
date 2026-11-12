# Kiểm tra lại toàn bộ chức năng HermesQA — 2026-11-12

Môi trường: Windows 11, Python 3.13 (venv), Docker 29.8 (stack `docker compose` api/worker/postgres/redis chạy từ 02/11),
claude-server port 3100 (claude-opus-5-5), Gemini 3.1 flash-lite là LLM mặc định của container. Mọi lệnh chạy trên host,
trừ demo API và trang web gọi vào container `hermesqa-api-1:8000`.

## 1. Đã OK

| # | Chức năng | Cách kiểm | Kết quả |
|---|---|---|---|
| 1 | Bộ test tự động | `pytest -q` | 188/188 pass, 0 skip (nhóm sandbox chạy container thật), 3 phút 8 giây |
| 2 | CI GitHub Actions | Checks API cho commit `b96aeaf` | job `pytest` success |
| 3 | CLI review bằng LLM (Claude Code headless) | `case/sqli-fstring`, `--skip-static --profile claudecode` | 1 finding critical đúng `app/db.py:17`, ghim bằng code, 2 vai, 63 s, 17,9k token |
| 4 | Fact-check và ghim code | `--meta` của lần chạy trên | anchor_code 2/2, removed_by_factcheck 0, failed_roles rỗng |
| 5 | Bộ quét stale (khoá hết hạn, code lỗi thời) | diff tự tạo 3 file, gọi `stale.scan` trực tiếp | 7/7 mẫu: EOL-IMAGE, EOL-RUNNER, CI-ACTION-V12, KEY-DATE, PY-SLEEP-ASYNC, PY-BLOCKING-ASYNC, PY-SORTED-FIRST |
| 6 | Sandbox static Docker (semgrep, bandit, gitleaks, hadolint, ruff) | `case/md5-password` sau khi checkout nhánh, `--roles ""` | runner exit 0, 5 tool đều chạy, bandit B324 đúng dòng 8, không tool nào `failed` |
| 7 | Webhook HMAC | POST ping với chữ ký sai / thiếu / đúng | 401 / 401 / 200 `pong` |
| 8 | GitHub App auth | JWT từ `secrets/github-app.pem` → `/app`, installation token | 200 slug `hermesqabot`, quyền checks/PR write, 2 event đúng, token 201, 1 installation |
| 9 | Trang web `/` và `/dashboard` | curl container | 200 trang + 4 asset `/static/*`, `/dashboard/agents`, `/dashboard/runs`, `/dashboard/api/runs` (50 run) |
| 10 | Demo API dán code | POST `/demo/review` source=code | done sau 9 s, 2 critical đúng (SQLi f-string, `shell=True`) |
| 11 | Demo API link GitHub | commit SHA đầy đủ, nhánh `c8/feedback-test` | commit: 1 finding 63 s; nhánh: 11 finding 217 s |
| 12 | Repo memory trên Postgres | psql | `repo_memory` 8 ghi chú (5 reject, 1 accept, 2 agent), `feedback` 6, `review_runs` 4 từ PR thật 02/11 |
| 13 | Memory từ file + agent tự ghi chú (lớp 1–3) qua CLI | `--memory-file` + `--reflect-out`, claudecode | nạp 1 ghi chú, finding print bị ẩn đúng theo ghi chú, bước reflect chạy (0 ghi chú mới) |
| 14 | Chấm điểm eval | `score.py` trên bản sao `out-claudecode-v2`, `out-multi-claudecode-v2` | tái lập đúng: static F1 76,2 / llm 79,1 / both 86,4; multi both 85,7 |
| 15 | claude-server | `/v1/models`, chat completion | 200, trả đúng "OK" |
| 16 | Công cụ phụ | `tools/md2pdf.py`, `tools/learn_rules.py show` | PDF 26 KB tạo được; overlay `learned/` trống (đúng vì gate đã từ chối ứng viên) |
| 17 | Worker + Redis | `docker ps`, `redis-cli` | worker sống, hàng đợi `reviews` = 0 (không có job mới để kiểm) |

## 2. Chưa OK

| # | Vấn đề | Bằng chứng | Ảnh hưởng | Hướng sửa |
|---|---|---|---|---|
| 1 | **CLI `--head X` khi working tree không ở X**: sandbox, `file_context` và `stale._read_lines` đọc file trên đĩa, chỉ diff lấy từ git | `md5-password`: bandit 0 khi tree ở `main`, B324 khi checkout nhánh. Diff thử có `FROM python:3.7` nhưng Dockerfile trên đĩa là 3.12 nên EOL-IMAGE mất | Lệnh mẫu trong README cho kết quả static/stale sai âm thầm; nút "ví dụ có sẵn" của demo cũng đi đường này | **Đã sửa 12/11**: `cli._materialize_head` tạo `git worktree` tạm khi head khác commit đang checkout, dùng làm `repo_dir` cho static/context/stale, xoá trong `finally`; cùng commit thì dùng thẳng working tree. Kiểm: tree ở `main`, `--head case/secret-aws` ra 2 finding, `git worktree list` sạch; 3 test mới `tests/test_cli_worktree.py` |
| 2 | Demo link GitHub với SHA rút gọn thất bại | `couldn't find remote ref 9374c17`; SHA 40 ký tự thì chạy được | Người dùng dán link commit ngắn nhận "Không tìm thấy nhánh/PR" | Resolve qua GitHub API `/commits/{sha}` hoặc `git ls-remote` trước khi fetch |
| 3 | Bản chạy bằng `docker compose` không có `eval/` và repo DEMO_REPOS | Container: `/dashboard/api/eval` = `[]`, `/demo/repos` = `[]`; Dockerfile chỉ COPY `app`, `tools`. Chạy uvicorn trên host thì có 20 thư mục eval, 36 nhánh ví dụ | Thẻ điểm eval và nút "Thử với ví dụ có sẵn" trống khi deploy | Mount `./eval:/app/eval:ro` trong compose, hoặc COPY `data/eval_published` và đọc bảng đã publish |
| 4 | Run log và demo job trong container không bền; image cũ hơn code | api không có volume `/app/data` (3 run trong container, 404 trên host). Image build 02/11, code có 3 commit sau (memory-file, gate `--cases`) | Mất lịch sử khi rebuild; container chạy bản thiếu tính năng mới | Thêm volume `./data:/app/data`; `docker compose up --build` |

## 3. Có thể cải thiện

| # | Điểm | Bằng chứng | Gợi ý |
|---|---|---|---|
| 1 | Dedupe gộp hai luật stale khác nhau nằm cách nhau ≤ `DEDUPE_LINE_TOL` dòng | CI-ACTION-V12 (high) bị gộp vào EOL-RUNNER; PY-BLOCKING-ASYNC vào PY-SLEEP-ASYNC → CLI còn 4/7 | **Đã sửa 12/11**: static-static chỉ gộp khi đúng cùng dòng (`postprocess._is_duplicate`) |
| 2 | Sandbox chậm: ~2 phút cho 1 file Python | 2m08 và 2m12, phần lớn là semgrep nạp ~600 file rule | **Đã sửa 12/11**: `runner/merge_rules.py` gộp rule mỗi ngôn ngữ thành một YAML lúc build (id gắn tiền tố đường dẫn vì 38 id trùng); semgrep 123 s → 35 s, cả PR static 128 s → 41 s, finding giống hệt (31/31 trên `app/`) |
| 3 | gitleaks bỏ qua khoá AWS mẫu `AKIAIOSFODNN7EXAMPLE` | `secret-aws` 0 finding static (eval cũ cũng miss); gitleaks allowlist chuỗi EXAMPLE | **Đã sửa 12/11**: fixture đổi sang `AKIAQ3F7Z2H6XK4LM5PT`, dataset sinh lại; static nay bắt 2/2 (gitleaks + semgrep). Điểm `static` cũ ở case này không so thẳng được |
| 4 | `datetime.utcnow` trong `app/memory.py` (4 chỗ) | 78 DeprecationWarning khi test; chính `stale.py` có luật PY-UTCNOW bắt mẫu này | **Đã sửa 12/11**: `_utcnow()` dùng `datetime.now(timezone.utc)` (naive để khớp cột `timestamp`); pytest còn 1 warning |
| 5 | Lớp 4 (tự bổ sung checklist) chưa sinh luật nào | `learned/` trống; propose không đề xuất, gate từ chối ứng viên viết tay | Đúng thiết kế; cần thêm 👎 từ PR thật để có bằng chứng |
| 6 | Cấu hình LLM container khác host | Container `LLM_PROFILE=claudecode` qua `host.docker.internal:3100`; `.env` host trỏ `localhost:3100` | **Đã sửa 12/11**: `docker-compose.yml` đè `LLM_CLAUDECODE_BASE_URL` sang `host.docker.internal` cho api/worker, `.env` host giữ `localhost`; ghi chú trong `.env.example` |
| 7 | Chưa tái kiểm hôm nay | Luồng PR thật (post review, Checks API, 👎/reply → `ingest_feedback`), backend `hermes_cli` (không có binary), backend `anthropic` (không có key), `run_eval.py` đầy đủ (~5 giờ) | Lần kiểm PR thật cuối: 02/11 (docs/THU_NGHIEM_PHAN_HOI_2026-11-02.md). Firebase đã gỡ khỏi dự án 12/11 (mục 5) |

## 5. Đã làm chiều 12/11 (theo yêu cầu: làm mục 3 và gỡ Firebase)

| Việc | File | Kiểm chứng |
|---|---|---|
| Dedupe static chỉ gộp cùng dòng | `app/review/postprocess.py` | pytest 178/178 + 9 sandbox |
| Gộp rule semgrep lúc build image | `runner/merge_rules.py`, `runner/Dockerfile`, `runner/run_static.sh` | parity 31/31 trên `app/`; `secret-aws`, `md5-password` 41 s/PR |
| Fixture AWS không chứa EXAMPLE | `eval/make_dataset.py`, `eval/ground_truth.json`, dataset sinh lại | gitleaks + semgrep bắt 2/2 |
| Bỏ `datetime.utcnow` | `app/memory.py` | warning 78 → 1 |
| Override URL claude-server trong compose | `docker-compose.yml`, `.env.example` | container api/worker build lại, `/health` OK |
| **Gỡ Firebase** | xoá `firebase.json`, `firestore.rules`, `firestore.indexes.json`, `web/`, `docs/FIREBASE_DEMO.md`; bỏ `firebase-admin` khỏi `requirements.txt`; `app/config.py` (RUNLOG_BACKEND còn auto/local/off), `app/runlog.py` (bỏ FirestoreStore), `app/demo.py` (bỏ đăng nhập Firebase và Firestore job store, nhận diện theo IP), `tools/publish_eval.py` (chỉ ghi `data/eval_published/`), README, `.env.example`, `docs/WEB_DEMO.md`, tests | grep không còn tham chiếu trong app/tests/tools; pytest xanh |

| Sửa CLI `--head` khác working tree (mục 2.1) | `app/cli.py`, `tests/test_cli_worktree.py`, README | static trên nhánh chưa checkout ra đúng finding; worktree dọn sạch |

Chưa đụng: mục 2.2 (SHA rút gọn), 2.3 (mount `eval/` vào container), 2.4 (volume `data/`).

## 4. Checklist tiến độ lộ trình

| Bước | Trạng thái | Ghi chú |
|---|---|---|
| C9–C11 lớp 4 chạy thật, A/B memory | Xong 10/11 | mục 7.4, 7.5 EVAL_CLAUDECODE_2026-10-15.md |
| D12–D15 eval PR thật, giám khảo chéo | Xong 02/11 | |
| E CI GitHub Actions | Xong 02/11, vẫn xanh ở `b96aeaf` | |
| E deploy compose | Đang: thiếu volume data/eval, image cũ hơn code | mục 2.3, 2.4 báo cáo này |
| Mục cải thiện 1–4, 6 + gỡ Firebase | Xong 12/11 | phần 5 |
| Sửa CLI `--head` worktree | Xong 12/11 | mục 2.1 |
| F báo cáo tổng kết | Đang | thêm bảng kiểm tra chức năng này |
