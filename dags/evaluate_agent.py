"""Configurable Airflow DAG: run mini-swe-agent, evaluate with SWE-bench, log.

Workflow:  prepare_run -> run_agent -> run_eval -> summarize_and_log

Each task shells out to the project's pipeline CLI via ``uv run`` (cwd =
PROJECT_ROOT), mirroring the starter DAG. This keeps Airflow's environment free
of the heavy agent/eval/mlflow deps -- they live in the project venv.

All experiment values come from Airflow params (no hard-coding). Trigger from
the Airflow UI with "Trigger DAG w/ config" to override any of them.
"""

from __future__ import annotations

import os
import subprocess
from datetime import datetime
from pathlib import Path

from airflow.decorators import dag, task
from airflow.models.param import Param

PROJECT_ROOT = Path(__file__).resolve().parents[1]

PARAMS = {
    # Required
    "split": Param("test", type="string", description="SWE-bench split (test/dev)"),
    "subset": Param(
        "verified",
        type="string",
        enum=["verified", "lite", "full"],
        description="SWE-bench subset",
    ),
    "workers": Param(2, type="integer", minimum=1, description="Parallel workers"),
    # Optional but useful
    "model": Param(
        "nebius/moonshotai/Kimi-K2.6", type="string", description="Model id"
    ),
    "task_slice": Param(
        "0:3", type=["null", "string"], description="Instance slice, e.g. 0:3"
    ),
    "run_id": Param(
        None, type=["null", "string"], description="Run id (auto if empty)"
    ),
    "cost_limit": Param(
        None, type=["null", "number"], description="Per-instance cost limit (USD)"
    ),
    "agent_config": Param(
        None,
        type=["null", "string"],
        description="Path to mini-swe-agent benchmark config (optional)",
    ),
}


def _run_pipeline(step_args: list[str]) -> str:
    """Run ``uv run python -m pipeline <step_args>`` and return captured stdout."""
    cmd = ["uv", "run", "python", "-m", "pipeline", *step_args]
    print(f"[dag] $ {' '.join(cmd)}", flush=True)
    proc = subprocess.run(
        cmd,
        cwd=PROJECT_ROOT,
        env={**os.environ},
        text=True,
        capture_output=True,
    )
    print(proc.stdout)
    if proc.returncode != 0:
        print(proc.stderr)
        raise RuntimeError(f"pipeline step failed ({proc.returncode}): {' '.join(step_args)}")
    return proc.stdout


def _parse_run_dir(stdout: str) -> str:
    for line in reversed(stdout.splitlines()):
        if line.startswith("RUN_DIR="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("prepare step did not emit RUN_DIR=")


@dag(
    dag_id="evaluate_agent",
    description="Run mini-swe-agent on SWE-bench and evaluate the patches",
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
    params=PARAMS,
    default_args={"retries": 1},
    tags=["mlops", "swe-bench", "evaluation"],
)
def evaluate_agent():
    @task
    def prepare_run(**context) -> str:
        p = context["params"]
        args = [
            "prepare",
            "--split", str(p["split"]),
            "--subset", str(p["subset"]),
            "--workers", str(p["workers"]),
            "--model", str(p["model"]),
        ]
        if p.get("task_slice"):
            args += ["--task-slice", str(p["task_slice"])]
        if p.get("run_id"):
            args += ["--run-id", str(p["run_id"])]
        if p.get("cost_limit") is not None:
            args += ["--cost-limit", str(p["cost_limit"])]
        if p.get("agent_config"):
            args += ["--agent-config", str(p["agent_config"])]
        return _parse_run_dir(_run_pipeline(args))

    @task(execution_timeout=None)
    def run_agent(run_dir: str) -> str:
        _run_pipeline(["run-agent", "--run-dir", run_dir])
        return run_dir

    @task(execution_timeout=None)
    def run_eval(run_dir: str) -> str:
        _run_pipeline(["run-eval", "--run-dir", run_dir])
        return run_dir

    @task
    def summarize_and_log(run_dir: str) -> str:
        _run_pipeline(["summarize", "--run-dir", run_dir])
        return run_dir

    run_dir = prepare_run()
    agent_done = run_agent(run_dir)
    eval_done = run_eval(agent_done)
    summarize_and_log(eval_done)


evaluate_agent()
