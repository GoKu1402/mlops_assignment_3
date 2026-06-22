"""CLI for the evaluation pipeline.

The Airflow DAG shells out to these subcommands via ``uv run python -m pipeline
<step>`` so that Airflow's own environment stays clean -- all heavy deps
(mini-swe-agent, swebench, mlflow) live in the project venv. Humans can run the
exact same steps standalone, which is what makes a run reproducible.

Steps:
    prepare    create runs/<run-id>/ + config.json   (prints RUN_DIR=<path>)
    run-agent  run mini-swe-agent -> preds.json + trajectories
    run-eval   run SWE-bench harness -> logs/reports
    summarize  metrics.json + manifest.json + MLflow + optional S3 upload
    all        prepare -> run-agent -> run-eval -> summarize
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import RunConfig, build_run_config
from .mlflow_utils import log_mlflow_run
from .steps import (
    collect_metrics,
    prepare_run_dir,
    run_agent_batch,
    run_swebench_eval,
    write_manifest,
)
from .storage import maybe_upload_to_s3

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _add_param_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--split", default="test")
    p.add_argument("--subset", default="verified")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--model", default=None)
    p.add_argument("--task-slice", dest="task_slice", default=None)
    p.add_argument("--run-id", dest="run_id", default=None)
    p.add_argument("--cost-limit", dest="cost_limit", default=None)
    p.add_argument("--agent-config", dest="agent_config", default=None)
    p.add_argument("--runs-root", dest="runs_root", default=None)


def _cfg_from_args(args: argparse.Namespace) -> RunConfig:
    params = {
        "split": args.split,
        "subset": args.subset,
        "workers": args.workers,
        "model": args.model,
        "task_slice": args.task_slice,
        "run_id": args.run_id,
        "cost_limit": args.cost_limit,
        "agent_config": args.agent_config,
        "runs_root": args.runs_root,
    }
    return build_run_config(params, project_root=PROJECT_ROOT)


def _emit_run_dir(run_dir: Path) -> None:
    # Last line is machine-readable so Airflow can capture it via XCom.
    print(f"RUN_DIR={run_dir}", flush=True)


def cmd_prepare(args: argparse.Namespace) -> int:
    cfg = _cfg_from_args(args)
    run_dir = prepare_run_dir(cfg)
    _emit_run_dir(run_dir)
    return 0


def cmd_run_agent(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    cfg = RunConfig.read(run_dir)
    run_agent_batch(cfg, run_dir)
    return 0


def cmd_run_eval(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    cfg = RunConfig.read(run_dir)
    preds = run_dir / "run-agent" / "preds.json"
    run_swebench_eval(cfg, preds, run_dir)
    return 0


def cmd_summarize(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    cfg = RunConfig.read(run_dir)
    metrics = collect_metrics(cfg, run_dir)
    artifact_uri = None if args.no_upload else maybe_upload_to_s3(cfg, run_dir)
    mlflow_run_id = None if args.no_mlflow else log_mlflow_run(cfg, metrics, run_dir, artifact_uri)
    write_manifest(cfg, run_dir, metrics, artifact_uri=artifact_uri, mlflow_run_id=mlflow_run_id)
    return 0


def cmd_all(args: argparse.Namespace) -> int:
    cfg = _cfg_from_args(args)
    run_dir = prepare_run_dir(cfg)
    preds = run_agent_batch(cfg, run_dir)
    run_swebench_eval(cfg, preds, run_dir)
    metrics = collect_metrics(cfg, run_dir)
    artifact_uri = None if args.no_upload else maybe_upload_to_s3(cfg, run_dir)
    mlflow_run_id = None if args.no_mlflow else log_mlflow_run(cfg, metrics, run_dir, artifact_uri)
    write_manifest(cfg, run_dir, metrics, artifact_uri=artifact_uri, mlflow_run_id=mlflow_run_id)
    _emit_run_dir(run_dir)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    p_prepare = sub.add_parser("prepare", help="create run dir + config.json")
    _add_param_args(p_prepare)
    p_prepare.set_defaults(func=cmd_prepare)

    for name, func in (("run-agent", cmd_run_agent), ("run-eval", cmd_run_eval)):
        sp = sub.add_parser(name)
        sp.add_argument("--run-dir", dest="run_dir", required=True)
        sp.set_defaults(func=func)

    p_sum = sub.add_parser("summarize", help="metrics + manifest + mlflow + s3")
    p_sum.add_argument("--run-dir", dest="run_dir", required=True)
    p_sum.add_argument("--no-mlflow", action="store_true")
    p_sum.add_argument("--no-upload", action="store_true")
    p_sum.set_defaults(func=cmd_summarize)

    p_all = sub.add_parser("all", help="run the whole pipeline end-to-end")
    _add_param_args(p_all)
    p_all.add_argument("--no-mlflow", action="store_true")
    p_all.add_argument("--no-upload", action="store_true")
    p_all.set_defaults(func=cmd_all)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
