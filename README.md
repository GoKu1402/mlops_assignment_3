# Coding-Agent Evaluation Pipeline

A reproducible experiment pipeline for running coding agents on SWE-bench,
evaluating their patches, tracking results in MLflow, and orchestrating the
workflow with Airflow.

The design turns an ad-hoc shell workflow into four durable stages:

```text
prepare_run → run_agent → run_eval → summarize_and_log
```

Each run produces a self-describing artifact directory containing resolved
configuration, predictions, trajectories, evaluation reports, metrics, logs,
and a manifest that links local and remote artifacts.

## Verified result

The pipeline ran end to end on a Nebius VM against three
SWE-bench Verified Astropy instances using Kimi-K2.6:

| Metric | Value |
|---|---:|
| Submitted/completed | 3 / 3 |
| Resolved | **2 / 3** |
| Resolve rate | **66.7%** |
| Total model API calls | 152 |
| Airflow stages completed | 4 / 4 |

This is a pipeline validation run, not a statistically meaningful claim about
model quality. Three tasks are enough to verify orchestration and artifact
lineage, not to compare coding agents.

![Airflow DAG graph](screenshots/airflow_dag-graphview.png)

## Architecture

```text
Airflow DAG
  │
  ├── prepare_run       resolve parameters and persist config.json
  ├── run_agent         mini-swe-agent → predictions + trajectories
  ├── run_eval          SWE-bench harness → reports + test logs
  └── summarize_and_log metrics.json + manifest.json
                              │
                              ├── MLflow parameters/metrics/artifacts
                              └── optional S3-compatible object storage
```

Airflow only orchestrates. The experiment logic lives in the importable
`pipeline/` package and is exposed through a CLI, so every stage can be tested
or run without the scheduler.

## Reproducible run layout

```text
runs/<run-id>/
  config.json
  metrics.json
  manifest.json
  run-agent/
    preds.json
    <instance>/<instance>.traj.json
  run-eval/
    <model>.<run-id>.json
    logs/run_evaluation/...
  logs/
```

The committed verified run preserves the exact model, split, subset, task
slice, worker count, Git revision, predictions, trajectories, and evaluator
outputs used to produce the reported metrics.

## Run without Airflow

```bash
git clone https://github.com/GoKu1402/coding-agent-evaluation-pipeline.git
cd coding-agent-evaluation-pipeline
cp .env.example .env
uv sync

uv run python -m pipeline all \
  --split test \
  --subset verified \
  --workers 2 \
  --task-slice 0:3
```

Individual pipeline stages are also CLI subcommands, which makes failed runs
resumable and existing predictions re-evaluable.

## Run with Airflow and MLflow

Standalone scheduler:

```bash
bash run-airflow-standalone.sh
```

Containerized deployment:

```bash
docker compose build
docker compose up -d
```

The Compose stack includes Airflow, MLflow, and PostgreSQL. The DockerOperator
path isolates each stage in its own container and shares artifacts through a
named volume.

## Configuration

Airflow params and CLI flags share one `RunConfig` schema. Important fields are
`split`, `subset`, `workers`, `model`, `task_slice`, `cost_limit`, and `run_id`.
Subset names are resolved to their concrete Hugging Face dataset IDs, and the
fully resolved configuration is written before model execution begins.

## Reliability choices

- deterministic run IDs and artifact locations;
- parameter validation before expensive work;
- MLflow/S3 failures do not discard a completed agent evaluation;
- optional S3-compatible upload for durable storage;
- a manifest cross-links configuration, predictions, reports, metrics, and
  tracking IDs;
- pipeline logic is runnable independently of Airflow.

## Tests

The CPU-safe tests cover configuration normalization, subset validation,
run-config round trips, SWE-bench metric parsing, trajectory-cost aggregation,
and manifest creation.

```bash
python -m unittest discover -s tests -v
```

## Evidence and limitations

- [REPORT.md](REPORT.md) contains the detailed implementation and run record.
- `screenshots/` contains Airflow and MLflow evidence.
- `runs/20260627-115659__nebius__moonshotai__Kimi-K2.6__verified/` is the
  committed live run.

The sample is intentionally tiny; cost, resolve rate, and orchestration behavior
must be re-measured on a larger task set before comparing models or configurations.

## Provenance

This repository is a portfolio adaptation of a Nebius Academy MLOps exercise.
It includes supplied task/sample material alongside the author's pipeline,
deployment, live runs, and analysis. See [NOTICE.md](NOTICE.md).

