"""Đánh giá độc lập trên ECML/PKDD 2007 (chuyển miền): huấn luyện trên pool SR-BH, chỉ đo trên ECML.

    python -m src.analysis.ecml_pkdd_eval \
        --xml src/data/raw/ecml_pkdd_2007/learning_dataset.xml \
        --output src/artifacts/reports/ecml_pkdd_eval

Không gọi LLM, không gọi API; chạy hoàn toàn cục bộ. Không mẫu nào của ECML/PKDD được dùng để
huấn luyện hay chọn tham số: hồi quy logistic học trên pool SR-BH (3.000 vector MiniLM) với `C`
chọn trên validation SR-BH, y hệt `supervised_baseline.py`; kNN (k=5, có trọng số) truy xuất trong
cùng pool đó.

Ánh xạ nhãn, CHỈ các lớp trùng với taxonomy của dự án:
    Valid -> NORMAL, SqlInjection -> SQL_INJECTION,
    PathTransversal -> PATH_TRAVERSAL, OsCommanding -> OS_COMMAND_INJECTION.
Bỏ các mẫu XSS, LdapInjection, XPathInjection, SSI (không có lớp tương ứng) và các mẫu mang
từ 2 nhãn trở lên (giống giao thức đơn nhãn của SR-BH).

`request_text` được dựng đúng dạng JSON canonical như `src.preprocessing.prepare.build_request`:
method, uri (= đường dẫn + "?" + query nếu có, như cột request_http_request của SR-BH), protocol,
11 header mà SR-BH giữ lại (thiếu thì để chuỗi rỗng) và body.
"""

import argparse
import json
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

from src.experiments.data_io import LABELS, ROOT, file_sha256, load_jsonl, load_split, write_json, write_jsonl
from src.retrieval.embedding import DEFAULT_MODEL
from src.retrieval.knn import knn_vote
from src.retrieval.views import embedding_view

from .metrics import classification_metrics, macro_f1, mcnemar, paired_bootstrap

NS = "{http://www.example.org/ECMLPKDD}"
RETRIEVAL = ROOT / "src/artifacts/retrieval/minilm"
C_GRID = (0.01, 0.1, 1.0, 10.0, 100.0)  # cùng lưới với supervised_baseline.py
K = 5
LABEL_MAP = {
    "Valid": "NORMAL",
    "SqlInjection": "SQL_INJECTION",
    "PathTransversal": "PATH_TRAVERSAL",
    "OsCommanding": "OS_COMMAND_INJECTION",
}
SHARED = tuple(label for label in LABELS if label in LABEL_MAP.values())
# 11 header SR-BH giữ lại (src/configs/data.json), theo tên HTTP.
SRBH_HEADERS = tuple(json.loads((ROOT / "src/configs/data.json").read_text(encoding="utf-8"))["headers"].values())


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _text(element, tag):
    child = element.find(NS + tag)
    return "" if child is None or child.text is None else child.text


def iter_samples(xml_path):
    """Đọc từng <sample> của file XML (iterparse, không nạp cả file vào bộ nhớ)."""
    for _, el in ET.iterparse(xml_path):
        if el.tag != NS + "sample":
            continue
        cls, req = el.find(NS + "class"), el.find(NS + "request")
        yield {
            "sample_id": el.get("id"),
            "types": [t.text for t in cls.findall(NS + "type")],
            "in_context": _text(cls, "inContext"),
            "attack_intervals": [a.text for a in cls.findall(NS + "attackIntervall")],
            "method": _text(req, "method"),
            "protocol": _text(req, "protocol"),
            "uri": _text(req, "uri"),
            "query": _text(req, "query"),
            "headers": _text(req, "headers"),
            "body": _text(req, "body"),
        }
        el.clear()


def parse_headers(raw):
    """Trả về list (tên, giá trị) theo thứ tự xuất hiện."""
    pairs = []
    for line in raw.splitlines():
        if ":" in line:
            name, value = line.split(":", 1)
            pairs.append((name.strip(), value.strip()))
    return pairs


def request_text(sample):
    """JSON canonical giống build_request của SR-BH. Header lặp tên thì nối bằng ", "."""
    wanted = {name.lower(): name for name in SRBH_HEADERS}
    headers = {name: "" for name in SRBH_HEADERS}
    for name, value in parse_headers(sample["headers"]):
        key = wanted.get(name.lower())
        if key:
            headers[key] = f"{headers[key]}, {value}" if headers[key] else value
    uri = sample["uri"] + ("?" + sample["query"] if sample["query"] else "")
    return canonical({"method": sample["method"], "uri": uri, "protocol": sample["protocol"],
                      "headers": headers, "body": sample["body"]})


def build_rows(xml_path):
    """Lọc mẫu đơn nhãn thuộc 4 lớp chung; trả về (rows, thống kê loại trừ)."""
    rows, stats = [], {"total": 0, "multi_label": Counter(), "excluded_single": Counter(), "kept": Counter(),
                       "kept_attack_in_context": Counter()}
    for s in iter_samples(xml_path):
        stats["total"] += 1
        if len(s["types"]) != 1:
            stats["multi_label"]["+".join(s["types"])] += 1
            continue
        source = s["types"][0]
        if source not in LABEL_MAP:
            stats["excluded_single"][source] += 1
            continue
        label = LABEL_MAP[source]
        stats["kept"][label] += 1
        if label != "NORMAL":
            stats["kept_attack_in_context"][f"{label}:{s['in_context']}"] += 1
        rows.append({"request_id": f"ecml2007-{s['sample_id']}", "label": label, "source_type": source,
                     "in_context": s["in_context"], "attack_intervals": s["attack_intervals"],
                     "request_text": request_text(s)})
    stats = {k: (dict(sorted(v.items())) if isinstance(v, Counter) else v) for k, v in stats.items()}
    stats["multi_label_total"] = sum(stats["multi_label"].values())
    stats["kept_total"] = len(rows)
    stats["distinct_request_text"] = len({r["request_text"] for r in rows})
    return rows, stats


def _encode(rows, cache):
    """Vector MiniLM (cache .npy, chỉ dùng lại khi đúng số dòng)."""
    if cache.exists():
        vectors = np.load(cache)
        if len(vectors) == len(rows):
            return vectors
    from src.retrieval.embedding import SentenceTransformerEncoder, encode_requests
    encoder = SentenceTransformerEncoder(DEFAULT_MODEL, 256)
    vectors = encode_requests(encoder, rows)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, vectors)
    return vectors


def knn_predict(x, x_pool, y_pool, allowed=None, k=K, chunk=2048):
    """kNN vote (k láng giềng, trọng số = cosine). `allowed`: chỉ truy xuất trong các nhãn này."""
    y_pool = np.asarray(y_pool)
    keep = np.arange(len(y_pool)) if allowed is None else np.flatnonzero(np.isin(y_pool, list(allowed)))
    pool, labels = x_pool[keep], y_pool[keep]
    k = min(k, len(pool))
    preds = []
    for start in range(0, len(x), chunk):
        sims = x[start:start + chunk] @ pool.T
        top = np.argpartition(-sims, k - 1, axis=1)[:, :k]
        for row, idx in zip(sims, top):
            idx = idx[np.argsort(-row[idx], kind="stable")]
            preds.append(knn_vote([{"label": labels[i], "similarity": float(row[i])} for i in idx], k)[0])
    return preds


def payload_offset(row):
    """Vị trí ký tự (trong embedding_view) nơi payload tấn công sớm nhất bắt đầu, theo <attackIntervall>.

    None nếu không xác định được. Chỉ dùng để chẩn đoán việc MiniLM cắt ở 256 token.
    """
    request = json.loads(row["request_text"])
    view = embedding_view(row["request_text"])
    path, _, _ = request["uri"].partition("?")
    starts = []
    for interval in row["attack_intervals"]:
        field, _, rest = interval.partition(":")
        first = int(rest.rsplit(":", 1)[-1].split("-")[0]) if rest else 0
        if field == "uri":
            starts.append(len(request["method"]) + 1)
        elif field == "query":
            starts.append(len(request["method"]) + 1 + len(path) + 1 + first)
        elif field == "body" and request["body"]:
            starts.append(view.index("\nBODY: ") + 7 + first)
        elif field == "headers":
            name = rest.split(":", 1)[0]
            line = view.find(f"\n{name}: ")
            if line >= 0:
                starts.append(line + len(name) + 3 + first)
    return min(starts) if starts else None


def truncation_check(rows, max_tokens=254):
    """Với mỗi mẫu tấn công: payload có nằm trong 254 token đầu (256 trừ [CLS], [SEP]) mà MiniLM đọc không."""
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(DEFAULT_MODEL)
    visible = {}
    for row in rows:
        if row["label"] == "NORMAL":
            continue
        offset = payload_offset(row)
        if offset is not None:
            prefix = embedding_view(row["request_text"])[:offset]
            visible[row["request_id"]] = len(tokenizer(prefix, add_special_tokens=False)["input_ids"]) < max_tokens
    return visible


def _metrics(y, pred):
    return classification_metrics(y, pred, SHARED)


def _binary(y, pred):
    """Chỉ hỏi "có phải tấn công không", bỏ qua đúng/sai loại tấn công."""
    attack = [t != "NORMAL" for t in y]
    flagged = [p != "NORMAL" for p in pred]
    tp = sum(a and f for a, f in zip(attack, flagged))
    fp = sum(f and not a for a, f in zip(attack, flagged))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / sum(attack)
    return {"attack_precision": precision, "attack_recall": recall,
            "attack_f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            "normal_flagged_rate": fp / (len(y) - sum(attack))}


def analyze(xml_path, output, cache_dir, limit=None):
    output, cache_dir = Path(output), Path(cache_dir)
    t0 = time.time()
    rows, stats = build_rows(xml_path)
    if limit:
        rows = rows[:limit]
    write_jsonl(cache_dir / ("requests.jsonl" if not limit else f"requests_limit{limit}.jsonl"), rows)

    # Pool SR-BH (giống supervised_baseline.py).
    pool_meta = load_jsonl(RETRIEVAL / "pool_meta.jsonl")
    pool_rows = load_split("pool")
    if [r["request_id"] for r in pool_meta] != [r["request_id"] for r in pool_rows]:
        raise ValueError("pool_meta.jsonl does not match pool_subset.jsonl order")
    x_pool = np.load(RETRIEVAL / "pool_vectors.npy")
    y_pool = [r["label"] for r in pool_meta]

    # Chọn C chỉ trên validation SR-BH (không nhìn ECML).
    val_rows = load_split("validation")
    x_val = _encode(val_rows, cache_dir / "vectors_srbh_validation.npy")
    y_val = [r["label"] for r in val_rows]
    grid, models = {}, {}
    for c in C_GRID:
        models[c] = LogisticRegression(C=c, max_iter=2000, random_state=42).fit(x_pool, y_pool)
        grid[str(c)] = macro_f1(y_val, list(models[c].predict(x_val)), LABELS)
    best_c = max(C_GRID, key=lambda c: (round(grid[str(c)], 12), -c))
    model = models[best_c]

    t1 = time.time()
    x = _encode(rows, cache_dir / ("vectors.npy" if not limit else f"vectors_limit{limit}.npy"))
    encode_seconds = round(time.time() - t1, 1)
    y = [r["label"] for r in rows]

    # LR: (a) 6 lớp như khi huấn luyện, dự đoán ngoài 4 lớp chung tính là sai;
    #     (b) giới hạn argmax xác suất trong 4 lớp chung.
    lr6 = [str(p) for p in model.predict(x)]
    proba = model.predict_proba(x)
    shared_idx = [list(model.classes_).index(label) for label in SHARED]
    lr4 = [SHARED[i] for i in proba[:, shared_idx].argmax(axis=1)]
    knn6 = knn_predict(x, x_pool, y_pool)
    knn4 = knn_predict(x, x_pool, y_pool, allowed=SHARED)

    systems = {"logreg_4": lr4, "logreg_6": lr6, "knn5_4": knn4, "knn5_6": knn6}
    result = {
        "source": {"xml": str(Path(xml_path).name), "xml_sha256": file_sha256(xml_path)},
        "label_map": LABEL_MAP, "shared_labels": list(SHARED), "headers_kept": list(SRBH_HEADERS),
        "data": stats, "n_evaluated": len(rows), "limit": limit,
        "c_grid_validation_macro_f1": grid, "chosen_c": best_c,
        "metrics": {name: _metrics(y, pred) for name, pred in systems.items()},
        "out_of_space_predictions": {name: dict(Counter(p for p in pred if p not in SHARED))
                                     for name, pred in systems.items()},
        # Mốc tham chiếu: đoán toàn NORMAL; đoán ngẫu nhiên theo tỉ lệ lớp có kỳ vọng F1 mỗi lớp = tỉ lệ lớp đó,
        # nên kỳ vọng macro-F1 = 1/4.
        "reference_baselines": {"all_normal_macro_f1": macro_f1(y, ["NORMAL"] * len(y), SHARED),
                                "stratified_random_expected_macro_f1": 1 / len(SHARED)},
        "binary_attack_vs_normal": {name: _binary(y, pred) for name, pred in systems.items()},
        "logreg_4_vs_knn5_4": {"bootstrap": paired_bootstrap(y, lr4, knn4, SHARED, n_resamples=1000),
                               "mcnemar": mcnemar(y, lr4, knn4)},
    }
    # Tách theo inContext (chỉ có nghĩa với mẫu tấn công; Normal tính chung ở cả hai).
    by_context = {}
    for flag in ("TRUE", "FALSE"):
        keep = [i for i, r in enumerate(rows) if r["label"] == "NORMAL" or r["in_context"] == flag]
        by_context[f"attacks_inContext_{flag}"] = {
            name: {"n": len(keep), "macro_f1": macro_f1([y[i] for i in keep], [pred[i] for i in keep], SHARED)}
            for name, pred in systems.items()}
    result["by_in_context"] = by_context

    # Payload có bị cắt khỏi cửa sổ 256 token của MiniLM không; recall nhị phân (đoán khác NORMAL) theo nhóm.
    visible = truncation_check(rows)
    trunc = {"attacks_located": len(visible), "attacks_payload_beyond_window": sum(not v for v in visible.values())}
    for flag, group in (("visible", True), ("beyond_window", False)):
        idx = [i for i, r in enumerate(rows) if visible.get(r["request_id"]) is group]
        trunc[f"attack_recall_{flag}"] = {name: (sum(pred[i] != "NORMAL" for i in idx) / len(idx) if idx else None)
                                          for name, pred in systems.items()}
    result["payload_truncation"] = trunc
    result["timings_seconds"] = {"encode_ecml": encode_seconds, "total": round(time.time() - t0, 1)}
    write_jsonl(cache_dir / ("predictions.jsonl" if not limit else f"predictions_limit{limit}.jsonl"),
                [{"request_id": r["request_id"], "label": r["label"], **{n: p[i] for n, p in systems.items()}}
                 for i, r in enumerate(rows)])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--xml", default=str(ROOT / "src/data/raw/ecml_pkdd_2007/learning_dataset.xml"))
    parser.add_argument("--output", default=str(ROOT / "src/artifacts/reports/ecml_pkdd_eval"))
    parser.add_argument("--cache-dir", default=str(ROOT / "src/data/processed/ecml_pkdd_2007"),
                        help="nơi lưu request đã dựng, vector và dự đoán (gitignore)")
    parser.add_argument("--limit", type=int, help="chỉ chạy N mẫu đầu (thử nhanh)")
    args = parser.parse_args()
    result = analyze(args.xml, args.output, args.cache_dir, args.limit)
    name = "ecml_pkdd_eval.json" if not args.limit else f"ecml_pkdd_eval_limit{args.limit}.json"
    write_json(Path(args.output) / name, result)
    print(json.dumps({k: result[k] for k in ("data", "chosen_c", "timings_seconds")}, ensure_ascii=False, indent=1))
    for system, m in result["metrics"].items():
        print(system, "macro_f1=%.4f acc=%.4f" % (m["macro_f1"], m["accuracy"]),
              {label: round(v["f1"], 3) for label, v in m["per_class"].items()})


if __name__ == "__main__":
    main()
