"""MLflow logging.

Logs one MLflow run per pipeline run: params (the experiment config), metrics
(resolve rate, cost, ...), and artifact references (config.json, metrics.json,
manifest.json). Designed to degrade gracefully -- if MLflow is unreachable or
not installed the pipeline still completes and writes the local run folder.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .config import RunConfig

DEFAULT_EXPERIMENT = "swe-bench-agent-eval"


def log_mlflow_run(
    cfg: RunConfig,
    metrics: dict[str, Any],
    run_dir: Path,
    artifact_uri: str | None = None,
) -> str | None:
    """Log params/metrics/artifacts to MLflow. Returns the MLflow run id or None."""
    try:
        import mlflow
    except Exception as exc:  # pragma: no cover - import guard
        print(f"[mlflow] mlflow not available ({exc}); skipping tracking", flush=True)
        return None

    # Prefer an explicit MLFLOW_TRACKING_URI (e.g. the compose MLflow server).
    # Fall back to a local sqlite backend, which recent MLflow requires instead
    # of the deprecated bare-file store.
    project_root = run_dir.resolve().parent.parent
    tracking_uri = os.environ.get("MLFLOW_TRACKING_URI") or f"sqlite:///{project_root / 'mlflow.db'}"
    experiment = os.environ.get("MLFLOW_EXPERIMENT_NAME", DEFAULT_EXPERIMENT)

    try:
        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment(experiment)

        with mlflow.start_run(run_name=cfg.run_id) as active:
            mlflow.set_tags(
                {
                    "run_id": cfg.run_id,
                    "git_sha": cfg.git_sha or "unknown",
                    "dataset_name": cfg.dataset_name,
                    "pipeline": "evaluate_agent",
                }
            )
            mlflow.log_params(
                {
                    "split": cfg.split,
                    "subset": cfg.subset,
                    "workers": cfg.workers,
                    "model": cfg.model,
                    "task_slice": cfg.task_slice,
                    "cost_limit": cfg.cost_limit,
                    "dataset_name": cfg.dataset_name,
                }
            )

            numeric = {
                k: v
                for k, v in metrics.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            }
            if numeric:
                mlflow.log_metrics(numeric)

            if artifact_uri:
                mlflow.set_tag("artifact_uri", artifact_uri)

            # Log the small, human-readable artifacts directly.
            for name in ("config.json", "metrics.json", "manifest.json"):
                p = run_dir / name
                if p.exists():
                    mlflow.log_artifact(str(p))

            mlflow_run_id = active.info.run_id
            print(
                f"[mlflow] logged run {mlflow_run_id} to {tracking_uri} "
                f"(experiment={experiment})",
                flush=True,
            )
            return mlflow_run_id
    except Exception as exc:
        print(f"[mlflow] logging failed ({exc}); continuing without MLflow", flush=True)
        return None
