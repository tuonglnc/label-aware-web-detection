"""Kiểm tra tính tổng quát: mô hình học trên SR-BH 2020, đánh giá trên CSIC 2010.

    python -m src.analysis.csic_2010_eval

Ý tưởng (phép kiểm tra chuyển miền, "train on A, test on B"):
- Mô hình CHỈ học trên pool SR-BH 2020 (3.000 request, 6 lớp). Không dùng một
  request CSIC nào để huấn luyện hay chọn tham số.
- CSIC 2010 chỉ có nhãn gốc NORMAL / ANOMALOUS, không có nhãn loại tấn công.
  Vì vậy dự đoán 6 lớp được gộp về 2 lớp: NORMAL -> normal, 5 lớp tấn công còn
  lại -> attack, rồi so với nhãn CSIC (ANOMALOUS = attack).
- Hai bộ phân loại, cùng embedding MiniLM (all-MiniLM-L6-v2) với pipeline chính:
  1. Hồi quy logistic (như src/analysis/supervised_baseline.py): tham số C chọn
     trên tập validation SR-BH (200 request) bằng macro-F1, lưới C giống hệt.
  2. kNN: 5 láng giềng gần nhất trong pool SR-BH, bỏ phiếu có trọng số
     (`src.retrieval.knn.knn_vote`, cùng k=5 như supervised_baseline).
- Tập đánh giá = 2 file test gốc của CSIC: normalTrafficTest (36.000 normal) và
  anomalousTrafficTest (25.065 anomalous). File normalTrafficTraining không dùng
  (mô hình không học gì từ CSIC nên không cần tập train của CSIC).
- Mã hóa MiniLM trên CPU chỉ khoảng 6 request/giây (61.065 request ~ 3 giờ), nên
  mặc định lấy MẪU NGẪU NHIÊN PHÂN TẦNG 10% của mỗi file (seed 42, giữ nguyên tỷ lệ
  normal/anomalous ~59/41). Khoảng tin cậy 95% (bootstrap) cho biết sai số do lấy
  mẫu. Chạy toàn bộ: `--sample-fraction 1`.

Cách biểu diễn request (để giống hệt dạng mô hình đã học):
`src.preprocessing.prepare.build_request` của SR-BH tạo JSON gồm method, uri,
protocol, body và `headers` là DICT với đúng 11 tên header cố định trong
src/configs/data.json (thiếu thì để ""). CSIC được đưa về CÙNG khuôn đó:
- headers CSIC (dạng list [tên, giá trị]) được tra theo 11 tên này, không phân
  biệt hoa thường; header không có trong CSIC (Referer, Origin, DNT) để "".
- Header CSIC nằm ngoài 11 tên (Pragma, Cache-control, Accept-Charset,
  Content-Length) bị bỏ, giống như SR-BH vốn không có các cột đó.
- uri và body giữ NGUYÊN VĂN (không decode, không bỏ "http://localhost:8080").
Sau đó `embedding_view` (như pipeline chính) đưa method/uri/body lên đầu rồi mới
đến các header khác rỗng.

Không gọi LLM, không gọi API; chạy hoàn toàn cục bộ trên CPU. Vector CSIC được
lưu cache ở src/data/processed/csic_2010_vectors/ (đã gitignore) để chạy lại nhanh.
"""

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from src.experiments.data_io import LABELS, ROOT, load_jsonl, load_split, write_json
from src.preprocessing.csic_2010 import FILES, MIRROR_COMMIT, parse_bytes
from src.preprocessing.prepare import canonical
from src.retrieval.embedding import DEFAULT_MODEL, SentenceTransformerEncoder, encode_requests
from src.retrieval.knn import knn_vote

from .metrics import macro_f1

RETRIEVAL = ROOT / "src/artifacts/retrieval/minilm"
CSIC_RAW = ROOT / "src/data/raw/csic_2010"
CACHE_DIR = ROOT / "src/data/processed/csic_2010_vectors"
C_GRID = (0.01, 0.1, 1.0, 10.0, 100.0)  # giống supervised_baseline.py
K = 5  # số láng giềng của kNN, giống supervised_baseline.py
EVAL_FILES = ("normalTrafficTest.txt", "anomalousTrafficTest.txt")
SR_BH_HEADERS = tuple(json.loads((ROOT / "src/configs/data.json").read_text(encoding="utf-8"))["headers"].values())


def to_request_text(request):
    """Chuyển một request CSIC (headers dạng list) về đúng khuôn `request_text` của SR-BH."""
    lookup = {}
    for name, value in request["headers"]:
        lookup.setdefault(name.lower(), value)  # nếu trùng tên, lấy lần xuất hiện đầu
    return canonical({
        "method": request["method"],
        "uri": request["uri"],
        "protocol": request["protocol"],
        "headers": {name: lookup.get(name.lower(), "") for name in SR_BH_HEADERS},
        "body": request["body"],
    })


def load_csic(sample_fraction=1.0, seed=42, raw_dir=CSIC_RAW):
    """Đọc 2 file test của CSIC (lấy mẫu `sample_fraction` mỗi file, cố định theo seed).

    Trả về list dict: file, index, nhãn nhị phân, request_text.
    """
    rows = []
    for filename in EVAL_FILES:
        label, split = FILES[filename]
        records = parse_bytes((Path(raw_dir) / filename).read_bytes(), filename, label, split)
        if sample_fraction < 1.0:
            picked = random.Random(f"{seed}:{filename}").sample(range(len(records)), round(len(records) * sample_fraction))
            records = [records[i] for i in sorted(picked)]
        for r in records:
            rows.append({"source_file": filename, "source_index": r["source_index"],
                         "truth": "attack" if label == "ANOMALOUS" else "normal",
                         "request_text": to_request_text(r["request"])})
    return rows


def encode_cached(encoder, texts, name):
    """Mã hóa danh sách text (đã khử trùng), lưu cache theo hash nội dung."""
    key = hashlib.sha256("\n".join(texts).encode("utf-8")).hexdigest()[:16]
    cache = CACHE_DIR / f"{name}_{key}.npy"
    if cache.exists():
        return np.load(cache)
    vectors = encode_requests(encoder, [{"request_text": t} for t in texts])
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    np.save(cache, vectors)
    return vectors


def to_binary(label):
    return "normal" if label == "NORMAL" else "attack"


def detection_metrics(truth, pred, attack_score=None):
    """Precision/recall/F1 cho lớp ATTACK, accuracy, ma trận nhầm lẫn 2x2 (và ROC-AUC nếu có điểm)."""
    pairs = Counter(zip(truth, pred))
    tp, fn = pairs[("attack", "attack")], pairs[("attack", "normal")]
    fp, tn = pairs[("normal", "attack")], pairs[("normal", "normal")]
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    result = {"n": len(truth), "attack_precision": precision, "attack_recall": recall, "attack_f1": f1,
              "accuracy": (tp + tn) / len(truth), "false_positive_rate": fp / (fp + tn) if fp + tn else 0.0,
              "confusion": {"rows_truth_cols_pred": ["normal", "attack"], "normal": [tn, fp], "attack": [fn, tp]},
              "tp": tp, "fp": fp, "tn": tn, "fn": fn}
    if attack_score is not None:
        result["roc_auc_attack_score"] = float(roc_auc_score([t == "attack" for t in truth], attack_score))
    return result


def bootstrap_ci(truth, pred, n_resamples=1000, seed=42):
    """Khoảng tin cậy 95% (bootstrap theo bản ghi) cho attack-F1 và accuracy."""
    rng = np.random.default_rng(seed)
    t = np.array([x == "attack" for x in truth])
    p = np.array([x == "attack" for x in pred])
    f1s, accs = [], []
    for _ in range(n_resamples):
        i = rng.integers(0, len(t), len(t))
        tp = np.sum(t[i] & p[i])
        fp = np.sum(~t[i] & p[i])
        fn = np.sum(t[i] & ~p[i])
        f1s.append(2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 0.0)
        accs.append(np.mean(t[i] == p[i]))
    q = lambda xs: [float(np.percentile(xs, 2.5)), float(np.percentile(xs, 97.5))]
    return {"attack_f1_95ci": q(f1s), "accuracy_95ci": q(accs), "n_resamples": n_resamples}


def six_class_breakdown(truth, pred6):
    """Với mỗi nhãn CSIC, mô hình gán những lớp SR-BH nào (chỉ để mô tả, không phải ground truth)."""
    return {t: dict(Counter(p for tt, p in zip(truth, pred6) if tt == t).most_common()) for t in ("normal", "attack")}


def knn_predict(x_query, x_pool, pool_labels, k=K, chunk=2048):
    """kNN trên cosine similarity (vector đã chuẩn hóa nên = tích vô hướng)."""
    preds, attack_share = [], []
    for start in range(0, len(x_query), chunk):
        sims = x_query[start:start + chunk] @ x_pool.T
        top = np.argsort(-sims, axis=1)[:, :k]
        for row, idx in zip(sims, top):
            candidates = [{"label": pool_labels[j], "similarity": float(row[j])} for j in idx]
            label, scores = knn_vote(candidates, k)
            total = sum(scores.values())
            preds.append(label)
            attack_share.append((total - scores.get("NORMAL", 0.0)) / total if total > 0 else 0.0)
    return preds, attack_share


def evaluate(sample_fraction=0.1, seed=42):
    pool_meta = load_jsonl(RETRIEVAL / "pool_meta.jsonl")
    pool_rows = load_split("pool")
    if [r["request_id"] for r in pool_meta] != [r["request_id"] for r in pool_rows]:
        raise ValueError("pool_meta.jsonl does not match pool_subset.jsonl order")
    x_pool = np.load(RETRIEVAL / "pool_vectors.npy")
    if len(x_pool) != len(pool_meta):
        raise ValueError("pool_vectors.npy does not match pool_meta.jsonl")
    y_pool = [r["label"] for r in pool_meta]
    encoder = SentenceTransformerEncoder(DEFAULT_MODEL, 256)

    # 1. Chọn C trên validation SR-BH (không nhìn CSIC).
    val_rows = load_split("validation")
    x_val = encode_cached(encoder, [r["request_text"] for r in val_rows], "sr_bh_validation")
    y_val = [r["label"] for r in val_rows]
    grid, models = {}, {}
    for c in C_GRID:
        models[c] = LogisticRegression(C=c, max_iter=2000, random_state=42).fit(x_pool, y_pool)
        grid[str(c)] = macro_f1(y_val, list(models[c].predict(x_val)), LABELS)
    best_c = max(C_GRID, key=lambda c: (round(grid[str(c)], 12), -c))  # hòa thì chọn C nhỏ hơn
    model = models[best_c]

    # 2. CSIC: khử trùng request_text để chỉ mã hóa mỗi text một lần.
    rows = load_csic(sample_fraction, seed)
    unique = sorted({r["request_text"] for r in rows})
    position = {t: i for i, t in enumerate(unique)}
    x_unique = encode_cached(encoder, unique, "csic_test")
    labels_by_text = {}
    for r in rows:
        labels_by_text.setdefault(r["request_text"], set()).add(r["truth"])

    # 3. Dự đoán trên các text duy nhất rồi trải ra từng bản ghi.
    proba = model.predict_proba(x_unique)
    normal_col = list(model.classes_).index("NORMAL")
    lr_pred6 = list(model.classes_[proba.argmax(axis=1)])
    lr_score = 1.0 - proba[:, normal_col]  # xác suất "là một loại tấn công nào đó"
    knn_pred6, knn_score = knn_predict(x_unique, x_pool, y_pool)

    truth = [r["truth"] for r in rows]
    idx = [position[r["request_text"]] for r in rows]
    result = {
        "setup": {"train": "SR-BH 2020 pool_subset (3.000 request, 6 lớp, 500/lớp)",
                  "eval": "CSIC 2010 normalTrafficTest + anomalousTrafficTest", "eval_files": list(EVAL_FILES),
                  "mirror_commit": MIRROR_COMMIT, "encoder": encoder.describe(),
                  "mapping": "NORMAL -> normal; SQL_INJECTION, PATH_TRAVERSAL, CODE_INJECTION, "
                             "HTTP_RESPONSE_SPLITTING, OS_COMMAND_INJECTION -> attack; CSIC ANOMALOUS = attack",
                  "sample_fraction_per_file": sample_fraction, "sample_seed": seed,
                  "header_schema": list(SR_BH_HEADERS), "csic_used_for_training_or_tuning": False,
                  "lr_c_grid_validation_macro_f1_sr_bh": grid, "lr_chosen_c": best_c, "knn_k": K, "knn_weighted": True},
        "data": {"records": len(rows), "by_truth": dict(Counter(truth)), "unique_request_texts": len(unique),
                 "texts_with_both_labels": sum(len(v) > 1 for v in labels_by_text.values())},
        "logistic_regression": {"all_records": detection_metrics(truth, [to_binary(lr_pred6[i]) for i in idx],
                                                                 [float(lr_score[i]) for i in idx]),
                                "predicted_sr_bh_class_by_csic_label": six_class_breakdown(truth, [lr_pred6[i] for i in idx])},
        "knn5": {"all_records": detection_metrics(truth, [to_binary(knn_pred6[i]) for i in idx],
                                                  [knn_score[i] for i in idx]),
                 "predicted_sr_bh_class_by_csic_label": six_class_breakdown(truth, [knn_pred6[i] for i in idx])},
    }
    # Kiểm tra độ vững: tính lại trên các text duy nhất (bỏ text mang cả 2 nhãn).
    clean = [t for t in unique if len(labels_by_text[t]) == 1]
    u_truth = [next(iter(labels_by_text[t])) for t in clean]
    u_idx = [position[t] for t in clean]
    result["logistic_regression"]["unique_texts"] = detection_metrics(
        u_truth, [to_binary(lr_pred6[i]) for i in u_idx], [float(lr_score[i]) for i in u_idx])
    result["knn5"]["unique_texts"] = detection_metrics(
        u_truth, [to_binary(knn_pred6[i]) for i in u_idx], [knn_score[i] for i in u_idx])
    for name, pred6 in (("logistic_regression", lr_pred6), ("knn5", knn_pred6)):
        result[name]["all_records"]["bootstrap"] = bootstrap_ci(truth, [to_binary(pred6[i]) for i in idx])
    result["baseline_always_attack"] = detection_metrics(truth, ["attack"] * len(truth))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", default="src/artifacts/reports/csic_2010_eval")
    parser.add_argument("--sample-fraction", type=float, default=0.1, help="tỷ lệ lấy mẫu mỗi file test CSIC (1 = toàn bộ)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    result = evaluate(args.sample_fraction, args.seed)
    write_json(Path(args.output) / "csic_2010_eval.json", result)
    short = {name: {k: round(v, 4) if isinstance(v, float) else v for k, v in result[name]["all_records"].items()
                    if k not in ("confusion", "bootstrap")} for name in ("logistic_regression", "knn5")}
    print(json.dumps({"setup_c": result["setup"]["lr_chosen_c"], "data": result["data"], **short}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
