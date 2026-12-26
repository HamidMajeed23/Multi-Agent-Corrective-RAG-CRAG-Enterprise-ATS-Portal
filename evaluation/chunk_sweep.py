"""
Simple chunk-size/overlap sweep runner.
For each (chunk_size, chunk_overlap) config, it runs the evaluation harness and saves summary metrics.

Usage:
    python evaluation/chunk_sweep.py

Results are written to `evaluation/experiments/chunk_sweep_results.json`.
"""
import os
import json
import subprocess
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(__file__))
EXPERIMENTS_DIR = os.path.join(ROOT, "evaluation", "experiments")
os.makedirs(EXPERIMENTS_DIR, exist_ok=True)

# Grid to test (small sample grid to keep runtime reasonable)
CHUNK_SIZES = [300, 600, 900]
CHUNK_OVERLAPS = [60, 120, 180]

results = []

for cs in CHUNK_SIZES:
    for co in CHUNK_OVERLAPS:
        env = os.environ.copy()
        env["CHUNK_SIZE"] = str(cs)
        env["CHUNK_OVERLAP"] = str(co)
        run_name = f"chunk_{cs}_overlap_{co}_{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}"
        print(f"Running experiment: {run_name} (CHUNK_SIZE={cs}, CHUNK_OVERLAP={co})")

        # Clear local vector store to avoid mixing vectors across runs
        storage_path = os.path.join(ROOT, "qdrant_storage")
        try:
            if os.path.exists(storage_path):
                # safe deletion of folder contents
                import shutil
                shutil.rmtree(storage_path)
        except Exception as e:
            print("Warning: could not clear qdrant_storage:", e)

        # Run evaluation harness as subprocess; it will read env vars when importing settings
        cmd = ["python", os.path.join(ROOT, "evaluation", "evaluate_ragas.py")]
        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=900)
            out = proc.stdout
            err = proc.stderr
            print(out)
            if proc.returncode != 0:
                print(f"Experiment {run_name} failed: returncode={proc.returncode}")
                print(err)
                results.append({"name": run_name, "chunk_size": cs, "chunk_overlap": co, "status": "failed", "stderr": err})
                continue

            # Try to read evaluation results file
            eval_path = os.path.join(ROOT, "evaluation", "evaluation_results.json")
            if os.path.exists(eval_path):
                with open(eval_path, "r", encoding="utf-8") as f:
                    eval_data = json.load(f)

                # evaluation script may emit either a dict with 'summary' or a list of results.
                if isinstance(eval_data, dict):
                    metrics = eval_data.get("summary", eval_data)
                elif isinstance(eval_data, list):
                    # build a small summary when a list of case results is returned
                    metrics = {
                        "num_cases": len(eval_data),
                    }
                else:
                    metrics = {}

                summary = {
                    "name": run_name,
                    "chunk_size": cs,
                    "chunk_overlap": co,
                    "status": "completed",
                    "metrics_summary": metrics,
                }
            else:
                summary = {"name": run_name, "chunk_size": cs, "chunk_overlap": co, "status": "no_results_file"}

            results.append(summary)

        except subprocess.TimeoutExpired:
            print(f"Experiment {run_name} timed out")
            results.append({"name": run_name, "chunk_size": cs, "chunk_overlap": co, "status": "timeout"})

# Write aggregated results
out_file = os.path.join(EXPERIMENTS_DIR, "chunk_sweep_results.json")
with open(out_file, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print(f"Chunk sweep finished. Results written to {out_file}")
