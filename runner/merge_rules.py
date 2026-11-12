"""Gộp mỗi thư mục ngôn ngữ của semgrep-rules thành MỘT file YAML (/opt/semgrep-merged/<lang>.yml).

Vì sao: semgrep nạp ~600 file rule lẻ của python+generic mất ~120 s mỗi lần chạy (phần lớn thời gian của
sandbox), cùng bộ rule trong một file chỉ mất ~33 s; đo 2026-11-12, kết quả finding giống hệt (31/31 trên app/).
Id rule được gắn tiền tố đường dẫn (python.lang.security.audit.<id>) vì 38 rule trùng id trần giữa các
thư mục con — gộp mà không đổi id thì semgrep chỉ giữ một bản. collect() chỉ dùng đoạn cuối của check_id
nên tên luật trong report không đổi.
"""
import glob
import os
import sys

import yaml

SRC = sys.argv[1] if len(sys.argv) > 1 else "/opt/semgrep-rules"
DST = sys.argv[2] if len(sys.argv) > 2 else "/opt/semgrep-merged"
os.makedirs(DST, exist_ok=True)

for lang in sorted(os.listdir(SRC)):
    d = os.path.join(SRC, lang)
    if not os.path.isdir(d) or lang.startswith("."):
        continue
    rules, bad = [], 0
    for p in sorted(glob.glob(os.path.join(d, "**", "*.y*ml"), recursive=True)):
        try:
            with open(p, encoding="utf-8") as fh:
                doc = yaml.safe_load(fh)
        except Exception as e:  # file không phải rule / YAML hỏng: bỏ qua, KÊU TO
            print(f"[merge_rules] bỏ qua {p}: {e}", file=sys.stderr)
            bad += 1
            continue
        if not isinstance(doc, dict) or not isinstance(doc.get("rules"), list):
            bad += 1
            continue
        prefix = os.path.splitext(os.path.relpath(p, SRC))[0].replace(os.sep, ".").replace("/", ".")
        for r in doc["rules"]:
            if not isinstance(r, dict) or "id" not in r:   # rule hỏng/không chuẩn: bỏ qua rule đó, giữ phần còn lại
                bad += 1
                continue
            r["id"] = f"{prefix}.{r['id']}"
            rules.append(r)
    if not rules:
        continue
    out = os.path.join(DST, f"{lang}.yml")
    try:
        with open(out, "w", encoding="utf-8") as fh:
            yaml.safe_dump({"rules": rules}, fh, sort_keys=False, allow_unicode=True)
    except Exception as e:  # không ghi được bản gộp của ngôn ngữ này: run_static.sh sẽ rơi về thư mục rule lẻ
        print(f"[merge_rules] KHÔNG gộp được {lang}: {e}", file=sys.stderr)
        try:
            os.remove(out)
        except OSError:
            pass
        continue
    print(f"[merge_rules] {lang}: {len(rules)} rule -> {out}" + (f" ({bad} file bỏ qua)" if bad else ""))

if not os.path.exists(os.path.join(DST, "python.yml")) or not os.path.exists(os.path.join(DST, "generic.yml")):
    print("[merge_rules] thiếu python.yml hoặc generic.yml", file=sys.stderr)
    sys.exit(1)
