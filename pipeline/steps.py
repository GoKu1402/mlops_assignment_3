"""The four pipeline steps as plain functions.

These mirror the helper signatures suggested in the README:

    prepare_run_dir(run_config)              -> Path
    run_agent_batch(run_config, run_dir)     -> Path  (preds.json)
    run_swebench_eval(run_config, preds, dir)-> Path  (run-eval dir)
    collect_metrics(run_config, run_dir)     -> dict
    write_manifest(run_config, run_dir, ...) -> Path

The agent and evaluation steps shell out to the parameterized scripts in
``scripts/`` so there is a single source of truth for the actual commands.
"""

from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from .config import CONFIG_FILENAME, RunConfig, sanitize_model

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

AGENT_SUBDIR = "run-agent"
EVAL_SUBDIR = "run-eval"
PREDS_FILENAME = "preds.json"
METRICS_FILENAME = "metrics.json"
MANIFEST_FILENAME = "manifest.json"


def _run(cmd: list[str], *, cwd: Path, env: dict[str, str], log_path: Path) -> None:
    """Run a subprocess, tee-ing combined output to a log file and stdout."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"[steps] $ (cwd={cwd})\n[steps]   {' '.join(cmd)}", flush=True)
    with log_path.open("w") as log:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            log.write(line)
        ret = proc.wait()
    if ret != 0:
        raise subprocess.CalledProcessError(ret, cmd)


# --------------------------------------------------------------------------- #
# Step 1: prepare
# --------------------------------------------------------------------------- #
def prepare_run_dir(cfg: RunConfig) -> Path:
    """Create the run directory skeleton and persist ``config.json``."""
    run_dir = cfg.run_dir
    (run_dir / AGENT_SUBDIR).mkdir(parents=True, exist_ok=True)
    (run_dir / EVAL_SUBDIR).mkdir(parents=True, exist_ok=True)
    cfg.write(run_dir)
    print(f"[steps] prepared run dir: {run_dir}", flush=True)
    return run_dir


# --------------------------------------------------------------------------- #
# Step 2: run the agent
# --------------------------------------------------------------------------- #
def run_agent_batch(cfg: RunConfig, run_dir: Path) -> Path:
    """Run mini-swe-agent over the selected SWE-bench subset/slice.

    Writes trajectories and ``preds.json`` into ``run-agent/`` and returns the
    predictions path.
    """
    agent_dir = run_dir / AGENT_SUBDIR
    agent_dir.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env.update(
        {
            "SUBSET": cfg.subset,
            "SPLIT": cfg.split,
            "MODEL": cfg.model,
            "WORKERS": str(cfg.workers),
            "OUTPUT_DIR": str(agent_dir),
            "MSWEA_COST_TRACKING": env.get("MSWEA_COST_TRACKING", "ignore_errors"),
        }
    )
    if cfg.task_slice:
        env["TASK_SLICE"] = cfg.task_slice
    if cfg.cost_limit is not None:
        env["COST_LIMIT"] = str(cfg.cost_limit)
    # Only pass the agent config if the (cloned upstream) file actually exists.
    if cfg.agent_config:
        cfg_path = Path(cfg.agent_config)
        if not cfg_path.is_absolute():
            cfg_path = PROJECT_ROOT / cfg_path
        if cfg_path.is_file():
            env["AGENT_CONFIG"] = str(cfg_path)

    _run(
        ["bash", str(SCRIPTS_DIR / "mini-swe-bench-batch.sh")],
        cwd=PROJECT_ROOT,
        env=env,
        log_path=run_dir / "logs" / "run-agent.log",
    )

    preds = agent_dir / PREDS_FILENAME
    if not preds.exists():
        raise FileNotFoundError(f"Agent did not produce predictions at {preds}")
    print(f"[steps] predictions: {preds}", flush=True)
    return preds


# --------------------------------------------------------------------------- #
# Step 3: evaluate with SWE-bench
# --------------------------------------------------------------------------- #
def run_swebench_eval(cfg: RunConfig, preds_path: Path, run_dir: Path) -> Path:
    """Evaluate ``preds.json`` with the SWE-bench harness into ``run-eval/``."""
    eval_dir = run_dir / EVAL_SUBDIR
    eval_dir.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env.update(
        {
            "DATASET_NAME": cfg.dataset_name,
            "PREDICTIONS_PATH": str(Path(preds_path).resolve()),
            "MAX_WORKERS": str(cfg.workers),
            "RUN_ID": cfg.run_id,
        }
    )

    # Run with cwd=eval_dir so SWE-bench writes its ``logs/`` tree and the
    # ``<model>.<run_id>.json`` summary report inside run-eval/.
    _run(
        ["bash", str(SCRIPTS_DIR / "swe-bench-eval.sh")],
        cwd=eval_dir,
        env=env,
        log_path=run_dir / "logs" / "run-eval.log",
    )
    print(f"[steps] eval outputs: {eval_dir}", flush=True)
    return eval_dir


def find_eval_summary(cfg: RunConfig, run_dir: Path) -> Path | None:
    """Locate the SWE-bench summary report ``<model>.<run_id>.json``."""
    eval_dir = run_dir / EVAL_SUBDIR
    expected = eval_dir / f"{sanitize_model(cfg.model)}.{cfg.run_id}.json"
    if expected.exists():
        return expected
    candidates = sorted(eval_dir.glob(f"*.{cfg.run_id}.json"))
    return candidates[0] if candidates else None


# --------------------------------------------------------------------------- #
# Step 4a: collect metrics
# --------------------------------------------------------------------------- #
def _aggregate_trajectory_costs(run_dir: Path) -> dict[str, Any]:
    """Sum cost/api-call stats across per-instance trajectory files."""
    total_cost = 0.0
    total_api_calls = 0
    n = 0
    for traj in glob.glob(str(run_dir / AGENT_SUBDIR / "**" / "*.traj.json"), recursive=True):
        try:
            stats = json.loads(Path(traj).read_text()).get("info", {}).get("model_stats", {})
        except Exception:
            continue
        total_cost += float(stats.get("instance_cost", 0) or 0)
        total_api_calls += int(stats.get("api_calls", 0) or 0)
        n += 1
    return {
        "trajectories_found": n,
        "total_cost_usd": round(total_cost, 6),
        "total_api_calls": total_api_calls,
    }


def collect_metrics(cfg: RunConfig, run_dir: Path) -> dict[str, Any]:
    """Parse the SWE-bench summary report into a flat metrics dict."""
    summary_path = find_eval_summary(cfg, run_dir)
    metrics: dict[str, Any] = {"run_id": cfg.run_id, "model": cfg.model}

    if summary_path is None:
        metrics["eval_summary_found"] = False
    else:
        summary = json.loads(summary_path.read_text())
        metrics["eval_summary_found"] = True
        metrics["eval_summary_path"] = str(summary_path.relative_to(run_dir))
        for key in (
            "total_instances",
            "submitted_instances",
            "completed_instances",
            "resolved_instances",
            "unresolved_instances",
            "empty_patch_instances",
            "error_instances",
        ):
            if key in summary:
                metrics[key] = summary[key]
        submitted = summary.get("submitted_instances") or 0
        total = summary.get("total_instances") or 0
        resolved = summary.get("resolved_instances") or 0
        metrics["resolve_rate_submitted"] = round(resolved / submitted, 4) if submitted else 0.0
        metrics["resolve_rate_total"] = round(resolved / total, 4) if total else 0.0
        metrics["resolved_ids"] = summary.get("resolved_ids", [])

    metrics.update(_aggregate_trajectory_costs(run_dir))

    metrics_path = run_dir / METRICS_FILENAME
    metrics_path.write_text(json.dumps(metrics, indent=2, sort_keys=True))
    print(f"[steps] metrics: {metrics_path}", flush=True)
    return metrics


# --------------------------------------------------------------------------- #
# Step 4b: manifest
# --------------------------------------------------------------------------- #
def _rel_if_exists(run_dir: Path, *parts: str) -> str | None:
    p = run_dir.joinpath(*parts)
    return str(p.relative_to(run_dir)) if p.exists() else None


def write_manifest(
    cfg: RunConfig,
    run_dir: Path,
    metrics: dict[str, Any],
    artifact_uri: str | None = None,
    mlflow_run_id: str | None = None,
) -> Path:
    """Write ``manifest.json`` pointing at every important file in the run."""
    eval_dir = run_dir / EVAL_SUBDIR
    summary_rel = metrics.get("eval_summary_path")

    n_traj = len(list((run_dir / AGENT_SUBDIR).glob("*/*.traj.json")))

    manifest = {
        "run_id": cfg.run_id,
        "created_at": cfg.created_at,
        "git_sha": cfg.git_sha,
        "config": cfg.to_dict(),
        "artifacts": {
            "config": CONFIG_FILENAME,
            "metrics": _rel_if_exists(run_dir, METRICS_FILENAME),
            "predictions": _rel_if_exists(run_dir, AGENT_SUBDIR, PREDS_FILENAME),
            "trajectories_dir": AGENT_SUBDIR,
            "eval_dir": EVAL_SUBDIR,
            "eval_summary": summary_rel,
            "eval_logs_dir": _rel_if_exists(run_dir, EVAL_SUBDIR, "logs"),
            "agent_log": _rel_if_exists(run_dir, "logs", "run-agent.log"),
            "eval_log": _rel_if_exists(run_dir, "logs", "run-eval.log"),
        },
        "counts": {
            "trajectories": n_traj,
            "submitted_instances": metrics.get("submitted_instances"),
            "resolved_instances": metrics.get("resolved_instances"),
        },
        "metrics": {
            k: metrics.get(k)
            for k in ("resolved_instances", "resolve_rate_submitted", "total_cost_usd")
            if k in metrics
        },
        "remote_storage": {"artifact_uri": artifact_uri},
        "mlflow": {"run_id": mlflow_run_id},
    }
    path = run_dir / MANIFEST_FILENAME
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    print(f"[steps] manifest: {path}", flush=True)
    return path
