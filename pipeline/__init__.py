"""Evaluation pipeline for coding-agent experiments.

This package turns the ad-hoc ``scripts/`` into reusable, importable helpers
that build a structured, reproducible ``runs/<run-id>/`` directory and log to
MLflow. It is callable as a library, as a CLI (``python -m pipeline ...``), and
is orchestrated by the Airflow DAG in ``dags/evaluate_agent.py``.
"""

from .config import RunConfig, build_run_config, dataset_name_for_subset, sanitize_model

__all__ = [
    "RunConfig",
    "build_run_config",
    "dataset_name_for_subset",
    "sanitize_model",
]
