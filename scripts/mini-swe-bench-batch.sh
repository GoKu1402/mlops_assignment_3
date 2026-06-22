#!/usr/bin/env bash
# Run mini-swe-agent over a SWE-bench subset/slice.
#
# Parameterized via environment variables so it is usable both standalone and
# from the Airflow DAG (which sets these from DAG params). Defaults reproduce
# the original ad-hoc command.
set -euo pipefail

SUBSET="${SUBSET:-verified}"
SPLIT="${SPLIT:-test}"
MODEL="${MODEL:-nebius/moonshotai/Kimi-K2.6}"
WORKERS="${WORKERS:-5}"
TASK_SLICE="${TASK_SLICE:-0:3}"
OUTPUT_DIR="${OUTPUT_DIR:-trajectories}"
AGENT_CONFIG="${AGENT_CONFIG:-}"

extra_args=()
if [[ -n "${TASK_SLICE}" ]]; then
  extra_args+=(--slice "${TASK_SLICE}")
fi
if [[ -n "${AGENT_CONFIG}" && -f "${AGENT_CONFIG}" ]]; then
  extra_args+=(--config "${AGENT_CONFIG}")
fi
# cost-limit is opt-in: only passed when COST_LIMIT is set.
if [[ -n "${COST_LIMIT:-}" ]]; then
  extra_args+=(--cost-limit "${COST_LIMIT}")
fi

set -x
MSWEA_COST_TRACKING="${MSWEA_COST_TRACKING:-ignore_errors}" mini-extra swebench \
    --subset "${SUBSET}" \
    --split "${SPLIT}" \
    --model "${MODEL}" \
    --workers "${WORKERS}" \
    "${extra_args[@]}" \
    -o "${OUTPUT_DIR}"
