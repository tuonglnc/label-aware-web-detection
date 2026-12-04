"""Lấy mẫu 300 yêu cầu mỗi bộ (seed 42). Chạy từ thư mục gốc repo:

    python src/artifacts/runs_external/code/ext_sample.py csic   # hoặc ecml

Cần dữ liệu thô ở src/data/raw/csic_2010/ và src/data/raw/ecml_pkdd_2007/ (xem ket_qua_csic2010.md, ket_qua_ecml_pkdd.md).
"""
import json
import random
import sys
from pathlib import Path

MAIN = Path.cwd()
sys.path.insert(0, str(MAIN))
which = sys.argv[1]
out = MAIN / "src/artifacts/runs_external" / which / "data"
out.mkdir(parents=True, exist_ok=True)
rng = random.Random(42)

if which == "csic":
    from src.analysis.csic_2010_eval import load_csic
    rows = load_csic(sample_fraction=1.0)
    picked = []
    for truth in ("normal", "attack"):
        group = [r for r in rows if r["truth"] == truth]
        picked += rng.sample(group, 150)
    # Nhãn 6 lớp không có trong CSIC: ghi NORMAL cho normal, một nhãn tấn công giữ chỗ cho attack.
    records = [{"request_id": f"csic-{r['source_file'][:4]}-{r['source_index']}", "request_text": r["request_text"],
                "label": "NORMAL" if r["truth"] == "normal" else "SQL_INJECTION", "truth": r["truth"]} for r in picked]
else:
    from src.analysis.ecml_pkdd_eval import build_rows
    rows, _ = build_rows(MAIN / "src/data/raw/ecml_pkdd_2007/learning_dataset.xml")
    picked = []
    for label in ("NORMAL", "SQL_INJECTION", "PATH_TRAVERSAL", "OS_COMMAND_INJECTION"):
        group = [r for r in rows if r["label"] == label]
        picked += rng.sample(group, 75)
    records = [{"request_id": r["request_id"], "request_text": r["request_text"], "label": r["label"], "truth": r["label"]}
               for r in picked]

rng.shuffle(records)
assert len(records) == 300 and len({r["request_id"] for r in records}) == 300
with (out / "development.jsonl").open("w", encoding="utf-8") as f:
    for r in records:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
long = sum(len(r["request_text"]) > 32768 for r in records)
print(which, len(records), "too long:", long, "mean chars:", sum(len(r["request_text"]) for r in records) // 300)
