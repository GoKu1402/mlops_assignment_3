#!/usr/bin/env bash
# Evaluate mini-swe-agent predictions with the SWE-bench harness.
#
# Parameterized via environment variables. Run this with the working directory
# set to where you want the SWE-bench logs/ tree and the <model>.<run_id>.json
# summary report to be written (the DAG sets cwd=runs/<run-id>/run-eval/).
set -euo pipefail

DATASET_NAME="${DATASET_NAME:-princeton-nlp/SWE-bench_Verified}"
PREDICTIONS_PATH="${PREDICTIONS_PATH:-trajectories/preds.json}"
MAX_WORKERS="${MAX_WORKERS:-5}"
RUN_ID="${RUN_ID:-test}"

set -x
python -m swebench.harness.run_evaluation \
    --dataset_name "${DATASET_NAME}" \
    --predictions_path "${PREDICTIONS_PATH}" \
    --max_workers "${MAX_WORKERS}" \
    --run_id "${RUN_ID}"
