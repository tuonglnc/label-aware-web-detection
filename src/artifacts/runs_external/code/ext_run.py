"""Dựng truy xuất và chạy A0, B, C-kNN, C-LLM trên mẫu ngoài. Chạy từ thư mục gốc repo:

    python src/artifacts/runs_external/code/ext_run.py prepare csic        # mã hóa query, dựng neighbors (không gọi API)
    python src/artifacts/runs_external/code/ext_run.py run csic [--mock]   # chạy 4 phương án (gọi API, qua chốt ngân sách)
"""
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

from src.common.budget import SpendLedger  # noqa: E402
from src.experiments.data_io import file_sha256, load_jsonl, write_json, write_jsonl  # noqa: E402
from src.experiments.run_llm import load_env_file, load_experiment, load_llm, run_experiment  # noqa: E402

MAIN_RETRIEVAL = ROOT / "src/artifacts/retrieval/minilm"
action, which = sys.argv[1], sys.argv[2]
mock = "--mock" in sys.argv
base = ROOT / "src/artifacts/runs_external" / which
data_dir, rdir = base / "data", base / "retrieval"

if action == "prepare":
    import numpy as np
    from src.retrieval.embedding import DEFAULT_MODEL, SentenceTransformerEncoder, encode_requests
    from src.retrieval.index import VectorIndex

    shutil.copy(ROOT / "src/data/processed/sr_bh_v1/pool_subset.jsonl", data_dir / "pool_subset.jsonl")
    queries = load_jsonl(data_dir / "development.jsonl")
    encoder = SentenceTransformerEncoder(DEFAULT_MODEL, 256)
    main_manifest = json.loads((MAIN_RETRIEVAL / "manifest.json").read_text(encoding="utf-8"))
    assert main_manifest["encoder"] == encoder.describe()
    assert main_manifest["inputs_sha256"]["pool"] == file_sha256(data_dir / "pool_subset.jsonl")
    index = VectorIndex.load(MAIN_RETRIEVAL)
    vectors = encode_requests(encoder, queries)
    neighbors = index.search(vectors, main_manifest["n_candidates"])
    rdir.mkdir(parents=True, exist_ok=True)
    np.save(base / "query_vectors.npy", vectors)
    write_jsonl(rdir / "neighbors_development.jsonl",
                [{"request_id": q["request_id"], "candidates": c} for q, c in zip(queries, neighbors)])
    write_json(rdir / "manifest.json", {"encoder": main_manifest["encoder"], "n_candidates": main_manifest["n_candidates"],
                                        "inputs_sha256": {"pool": main_manifest["inputs_sha256"]["pool"]}})
    print("prepared", which, len(queries))
    sys.exit(0)

lock = ROOT / "reports/experiments/cau_hinh_khoa_llm_chuyen_mien.md"
stamp = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "lock_sha256": hashlib.sha256(lock.read_bytes()).hexdigest(),
         "queries_sha256": file_sha256(data_dir / "development.jsonl"), "mock": mock}
with (base / ("run_log_mock.jsonl" if mock else "run_log.jsonl")).open("a", encoding="utf-8") as f:
    f.write(json.dumps(stamp) + "\n")

if not mock:
    load_env_file(ROOT / ".env")
llm = load_llm(ROOT / ("src/configs/llm/mock.json" if mock else "src/configs/llm/groq.json"))
budget = None if mock else SpendLedger.from_config(str(ROOT / "src/configs/llm/budget.json"), ROOT)
runs = base / ("runs_mock" if mock else "runs")
for name, config in (("A0", "A0.json"), ("B_k4", "B_k4.json"), ("C_knn_k4", "C_knn_k4.json"), ("C_llm_k4", "C_llm_k4.json")):
    experiment = load_experiment(ROOT / "src/configs/experiments" / config)
    if "retrieval_dir" in experiment:
        experiment["retrieval_dir"] = str(rdir)
    if experiment.get("prior_source") == "llm":
        experiment["prior_run"] = str(runs / "A0")
    result = run_experiment(experiment, llm, "development", runs / name, data_dir=data_dir, budget=budget)
    print(name, json.dumps({k: result[k] for k in result if k != "status_counts"}, ensure_ascii=False),
          result.get("status_counts"), flush=True)
    if result.get("stopped"):
        break
