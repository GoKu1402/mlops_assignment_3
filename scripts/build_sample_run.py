#!/usr/bin/env python3
"""Assemble a demonstration ``runs/<run-id>/`` folder from ``sample/`` data.

This does NOT call the model or the SWE-bench harness (those run on the VM with
NEBIUS_API_KEY). Instead it lays out the *exact* directory structure the
pipeline produces using the provided sample trajectories and evaluation logs,
then runs the real ``collect_metrics`` / ``write_manifest`` helpers over it.

The result is a committed, inspectable example of a reproducible run folder.

Usage:  python scripts/build_sample_run.py
"""

from __future__ import annotations

import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.config import RunConfig, dataset_name_for_subset, sanitize_model  # noqa: E402
from pipeline.steps import collect_metrics, prepare_run_dir, write_manifest  # noqa: E402

SAMPLE = PROJECT_ROOT / "sample"
RUN_ID = "sample-verified-astropy3"
MODEL = "nebius/moonshotai/Kimi-K2.6"
# In the sample, SWE-bench was run with run_id="test".
SAMPLE_EVAL_RUN_ID = "test"


def main() -> int:
    cfg = RunConfig(
        run_id=RUN_ID,
        split="test",
        subset="verified",
        workers=5,
        model=MODEL,
        dataset_name=dataset_name_for_subset("verified"),
        runs_root=str(PROJECT_ROOT / "runs"),
        created_at=datetime.now(timezone.utc).isoformat(),
        task_slice="0:3",
        cost_limit=None,
        agent_config="mini-swe-agent/src/minisweagent/config/benchmarks/swebench.yaml",
        git_sha=None,
        extra={"note": "Assembled from sample/ by scripts/build_sample_run.py"},
    )

    run_dir = prepare_run_dir(cfg)

    # --- run-agent/: trajectories + preds.json (copied from sample/) ---------
    agent_dir = run_dir / "run-agent"
    if agent_dir.exists():
        shutil.rmtree(agent_dir)
    shutil.copytree(SAMPLE / "trajectories", agent_dir)

    # --- run-eval/: SWE-bench logs tree + summary report ---------------------
    eval_dir = run_dir / "run-eval"
    eval_logs = eval_dir / "logs" / "run_evaluation" / RUN_ID
    if eval_logs.exists():
        shutil.rmtree(eval_logs)
    eval_logs.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        SAMPLE / "logs" / "run_evaluation" / SAMPLE_EVAL_RUN_ID,
        eval_logs,
    )
    # Summary report, renamed to <sanitized_model>.<run_id>.json.
    shutil.copyfile(
        SAMPLE / f"{sanitize_model(MODEL)}.{SAMPLE_EVAL_RUN_ID}.json",
        eval_dir / f"{sanitize_model(MODEL)}.{RUN_ID}.json",
    )

    # --- metrics.json + manifest.json via the real helpers -------------------
    metrics = collect_metrics(cfg, run_dir)
    write_manifest(cfg, run_dir, metrics, artifact_uri=None, mlflow_run_id=None)

    print(f"\nBuilt demonstration run at: {run_dir}")
    print(f"resolved={metrics.get('resolved_instances')} "
          f"submitted={metrics.get('submitted_instances')} "
          f"resolve_rate_submitted={metrics.get('resolve_rate_submitted')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
