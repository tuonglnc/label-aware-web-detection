"""Baseline có huấn luyện: hồi quy logistic trên embedding MiniLM, huấn luyện bằng 3.000 ví dụ của pool.

    python -m src.analysis.supervised_baseline --output src/artifacts/reports/supervised_baseline

Cấu hình, lưới tham số và tiêu chí đã khóa trước khi chạy ở
reports/experiments/cau_hinh_khoa_baseline_co_huan_luyen.md. Không gọi LLM, không gọi API.
Tham số `C` chỉ được chọn trên tập validation; các tập test chỉ dùng để đánh giá.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

from src.experiments.data_io import (LABELS, ROOT, file_sha256, load_jsonl, load_split, sha256_of, split_path,
                                     write_json, write_jsonl)
from src.retrieval.embedding import DEFAULT_MODEL, SentenceTransformerEncoder, encode_requests
from src.retrieval.knn import knn_vote

from .label_noise import suspicious_rules
from .metrics import classification_metrics, macro_f1, mcnemar, paired_bootstrap

RETRIEVAL = ROOT / "src/artifacts/retrieval/minilm"
C_GRID = (0.01, 0.1, 1.0, 10.0, 100.0)
# (tên, split, offset, số yêu cầu, thư mục run của B, thư mục run của A0 nếu có)
EVAL_SETS = (
    ("test 1-300", "test", 0, 300, "src/artifacts/runs/test", "src/artifacts/runs/test"),
    ("test 301-600", "test", 300, 300, "src/artifacts/runs/test_301_600", None),
    ("test moi", "test_fresh", 0, 300, "src/artifacts/runs/test_fresh", "src/artifacts/runs/test_fresh"),
)


def _predictions(root, name):
    path = Path(ROOT) / root / name / "predictions.jsonl"
    return {r["request_id"]: r["predicted_label"] for r in load_jsonl(path) if r["status"] == "ok"}


def _vectors(encoder, split, cache_dir):
    """Vector embedding của một split (lưu cache để không mã hóa lại)."""
    # Tên cache chứa mã băm của file dữ liệu và của cấu hình encoder, nên dữ liệu hay encoder đổi là mã hóa lại.
    key = sha256_of([file_sha256(split_path(split)), encoder.describe()])[:12]
    cache = cache_dir / f"vectors_{split}_{key}.npy"
    rows = load_split(split)
    if cache.exists():
        return rows, np.load(cache)
    vectors = encode_requests(encoder, rows)
    cache_dir.mkdir(parents=True, exist_ok=True)
    np.save(cache, vectors)
    return rows, vectors


def _knn_predictions(split):
    """Dự đoán của kNN (5 láng giềng, có trọng số) từ các ứng viên đã truy xuất, theo request_id."""
    rows = load_jsonl(RETRIEVAL / f"neighbors_{split}.jsonl")
    return {r["request_id"]: knn_vote(r["candidates"], 5)[0] for r in rows}


def _compare(y, pred, ref):
    return {"macro_f1": macro_f1(y, pred, LABELS), "ref_macro_f1": macro_f1(y, ref, LABELS),
            "bootstrap": paired_bootstrap(y, pred, ref, LABELS), "mcnemar": mcnemar(y, pred, ref)}


def analyze(output):
    output = Path(output)
    pool_meta = load_jsonl(RETRIEVAL / "pool_meta.jsonl")
    pool_rows = load_split("pool")
    if [r["request_id"] for r in pool_meta] != [r["request_id"] for r in pool_rows]:
        raise ValueError("pool_meta.jsonl does not match pool_subset.jsonl order")
    x_pool = np.load(RETRIEVAL / "pool_vectors.npy")
    y_pool = [r["label"] for r in pool_meta]

    encoder = SentenceTransformerEncoder(DEFAULT_MODEL, 256)
    cache_dir = output / "vectors"

    # 1. Chọn C trên validation (chỉ bước này dùng validation; chưa nhìn tập test).
    val_rows, x_val = _vectors(encoder, "validation", cache_dir)
    y_val = [r["label"] for r in val_rows]
    grid, models = {}, {}
    for c in C_GRID:
        model = LogisticRegression(C=c, max_iter=2000, random_state=42).fit(x_pool, y_pool)
        models[c] = model
        grid[str(c)] = macro_f1(y_val, list(model.predict(x_val)), LABELS)
    best_c = max(C_GRID, key=lambda c: (round(grid[str(c)], 12), -c))  # hòa thì chọn C nhỏ hơn
    model = models[best_c]

    # 2. Đánh giá trên các tập test.
    result = {"c_grid_validation_macro_f1": grid, "chosen_c": best_c, "sets": {}}
    pooled = {"y": [], "sup": [], "b": [], "knn": []}
    test_rows, x_test = _vectors(encoder, "test", cache_dir)
    fresh_rows, x_fresh = _vectors(encoder, "test_fresh", cache_dir)
    sources = {"test": (test_rows, x_test), "test_fresh": (fresh_rows, x_fresh)}
    for name, split, offset, limit, run_root, a0_root in EVAL_SETS:
        rows, x = sources[split]
        rows, x = rows[offset:offset + limit], x[offset:offset + limit]
        ids = [r["request_id"] for r in rows]
        y = [r["label"] for r in rows]
        sup = list(model.predict(x))
        b = _predictions(run_root, "B_k4")
        if set(b) != set(ids):
            raise ValueError(f"{name}: B run does not cover exactly these requests")
        b_pred = [b[i] for i in ids]
        knn = _knn_predictions(split)
        knn_pred = [knn[i] for i in ids]
        keep = [i for i, r in enumerate(rows) if not (r["label"] == "NORMAL" and suspicious_rules(r["request_text"]))]
        pick = lambda xs: [xs[i] for i in keep]
        entry = {"n": len(ids),
                 "supervised": classification_metrics(y, sup, LABELS),
                 "vs_B": _compare(y, sup, b_pred),
                 "vs_knn5": _compare(y, sup, knn_pred),
                 "knn5_macro_f1": macro_f1(y, knn_pred, LABELS),
                 "without_suspicious_normal": {"n": len(keep), "supervised": macro_f1(pick(y), pick(sup), LABELS),
                                               "B": macro_f1(pick(y), pick(b_pred), LABELS)}}
        if a0_root:
            a0 = _predictions(a0_root, "A0")
            entry["A0_macro_f1"] = macro_f1(y, [a0[i] for i in ids], LABELS)
        result["sets"][name] = entry
        write_jsonl(output / f"predictions_{name.replace(' ', '_')}.jsonl",
                    [{"request_id": i, "predicted_label": p} for i, p in zip(ids, sup)])
        pooled["y"] += y
        pooled["sup"] += sup
        pooled["b"] += b_pred
        pooled["knn"] += knn_pred
    y = pooled["y"]
    result["pooled"] = {"n": len(y), "supervised": classification_metrics(y, pooled["sup"], LABELS),
                        "vs_B": _compare(y, pooled["sup"], pooled["b"]),
                        "vs_knn5": _compare(y, pooled["sup"], pooled["knn"]),
                        "knn5_macro_f1": macro_f1(y, pooled["knn"], LABELS)}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = analyze(args.output)
    write_json(Path(args.output) / "supervised_baseline.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "sets"}, ensure_ascii=False, indent=1)[:3000])


if __name__ == "__main__":
    main()
