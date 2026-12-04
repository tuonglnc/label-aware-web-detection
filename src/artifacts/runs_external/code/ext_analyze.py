"""Phân tích theo tiêu chí đã khóa. Chạy từ gốc repo chính (không gọi API)."""
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

from src.analysis.metrics import classification_metrics, macro_f1, mcnemar, paired_bootstrap  # noqa: E402
from src.experiments.data_io import LABELS, load_jsonl, write_json  # noqa: E402
from src.retrieval.knn import knn_vote  # noqa: E402

RET = ROOT / "src/artifacts/retrieval/minilm"
x_pool = np.load(RET / "pool_vectors.npy")
y_pool = [r["label"] for r in load_jsonl(RET / "pool_meta.jsonl")]
logreg = LogisticRegression(C=100.0, max_iter=2000, random_state=42).fit(x_pool, y_pool)
mode = "runs_mock" if "--mock" in sys.argv else "runs"
ECML_LABELS = ("NORMAL", "SQL_INJECTION", "PATH_TRAVERSAL", "OS_COMMAND_INJECTION")
binary = lambda p: None if p is None else ("NORMAL" if p == "NORMAL" else "ATTACK")
result = {}
for which in ("csic", "ecml"):
    base = ROOT / "src/artifacts/runs_external" / which
    rows = load_jsonl(base / "data/development.jsonl")
    ids = [r["request_id"] for r in rows]
    preds = {}
    for name in ("A0", "B_k4", "C_knn_k4", "C_llm_k4"):
        recs = {r["request_id"]: r for r in load_jsonl(base / mode / name / "predictions.jsonl")}
        assert set(recs) == set(ids), (which, name, len(recs))
        preds[name] = [recs[i]["predicted_label"] if recs[i]["status"] == "ok" else None for i in ids]
    vectors = np.load(base / "query_vectors.npy")
    preds["LR"] = list(logreg.predict(vectors))
    neigh = {r["request_id"]: r["candidates"] for r in load_jsonl(base / "retrieval/neighbors_development.jsonl")}
    preds["kNN5"] = [knn_vote(neigh[i], 5)[0] for i in ids]
    if which == "csic":
        y = ["NORMAL" if r["truth"] == "normal" else "ATTACK" for r in rows]
        labels = ("NORMAL", "ATTACK")
        mapped = {k: [binary(p) for p in v] for k, v in preds.items()}
        score_labels = ("ATTACK",)
    else:
        y = [r["truth"] for r in rows]
        labels = ECML_LABELS
        mapped = preds
        score_labels = ECML_LABELS
    out = {"n": len(rows), "systems": {}, "comparisons": {}}
    for name, p in mapped.items():
        m = classification_metrics(y, p, labels)
        entry = {"macro_f1": m["macro_f1"], "accuracy": m["accuracy"], "coverage": m["coverage"],
                 "normal_fpr": m["normal_false_positive_rate"],
                 "per_class_f1": {k: v["f1"] for k, v in m["per_class"].items()}}
        if which == "csic":
            a = m["per_class"]["ATTACK"]
            entry.update(attack_precision=a["precision"], attack_recall=a["recall"], attack_f1=a["f1"])
        other = sum(p_ is not None and p_ not in labels for p_ in p)
        entry["predicted_outside_labels"] = other
        entry["raw_predictions"] = {k: preds[name].count(k) for k in LABELS if preds[name].count(k)}
        out["systems"][name] = entry
    for a, b in (("B_k4", "A0"), ("C_knn_k4", "B_k4"), ("C_llm_k4", "B_k4"), ("A0", "LR")):
        key = f"{a}_vs_{b}"
        if which == "csic":
            # chỉ số chính của CSIC là F1 lớp tấn công; bootstrap trên macro-F1 hai lớp.
            pass
        out["comparisons"][key] = {"bootstrap": paired_bootstrap(y, mapped[a], mapped[b], labels, 2000),
                                   "mcnemar": mcnemar(y, mapped[a], mapped[b])}
    runs = {}
    for name in ("A0", "B_k4", "C_knn_k4", "C_llm_k4"):
        met = json.loads((base / mode / name / "metrics.json").read_text(encoding="utf-8"))
        runs[name] = {"status_counts": met["status_counts"], "mean_total_tokens": met["cost"]["mean_total_tokens"]}
    out["runs"] = runs
    result[which] = out

write_json(ROOT / "src/artifacts/runs_external" / ("analysis_mock.json" if mode == "runs_mock" else "analysis.json"), result)
for which, out in result.items():
    print("=====", which)
    for name, e in out["systems"].items():
        extra = f" attF1={e['attack_f1']:.3f} P={e['attack_precision']:.3f} R={e['attack_recall']:.3f}" if which == "csic" else ""
        print(f"{name:9s} mF1={e['macro_f1']:.3f} acc={e['accuracy']:.3f} FPR={e['normal_fpr']:.3f}{extra} cov={e['coverage']:.3f} outside={e['predicted_outside_labels']}"
              + ("" if which == "csic" else " " + str({k[:4]: round(v, 3) for k, v in e["per_class_f1"].items()})))
    for k, c in out["comparisons"].items():
        b = c["bootstrap"]
        print(f"  {k:16s} d={b['observed_diff']:+.3f} CI[{b['ci95'][0]:+.3f},{b['ci95'][1]:+.3f}] mcn {c['mcnemar']['a_only_correct']}/{c['mcnemar']['b_only_correct']} p={c['mcnemar']['p_value']:.4f}")
    print("  runs", out["runs"])
