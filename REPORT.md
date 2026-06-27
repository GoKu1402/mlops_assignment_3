# REPORT — Evaluation pipeline for coding-agent experiments

Turns the ad-hoc `scripts/` into a configurable, reproducible Airflow pipeline
that runs **mini-swe-agent** on a SWE-bench subset, evaluates the patches with
the **SWE-bench** harness, writes a structured `runs/<run-id>/` folder, and logs
parameters / metrics / artifacts to **MLflow**.

```
prepare_run -> run_agent -> run_eval -> summarize_and_log
```

## Architecture

The actual experiment logic lives in a small, importable Python package
(`pipeline/`) exposed as a CLI. Airflow only **orchestrates** — every task shells
out to `uv run python -m pipeline <step>` (the same pattern as the starter DAG).
This keeps Airflow's environment free of the heavy `mini-swe-agent` / `swebench`
/ `mlflow` dependencies, which all live in the project venv.

| Component | File | Role |
|---|---|---|
| Run config | [pipeline/config.py](pipeline/config.py) | `build_run_config(params)` → normalized `RunConfig`; subset→dataset mapping; persisted as `config.json`. No experiment values hard-coded in pipeline logic. |
| Steps | [pipeline/steps.py](pipeline/steps.py) | `prepare_run_dir`, `run_agent_batch`, `run_swebench_eval`, `collect_metrics`, `write_manifest`. |
| MLflow | [pipeline/mlflow_utils.py](pipeline/mlflow_utils.py) | `log_mlflow_run` — params, metrics, artifact files; degrades gracefully if MLflow is down. |
| Object Storage | [pipeline/storage.py](pipeline/storage.py) | `maybe_upload_to_s3` — optional S3 / Nebius Object Storage upload. |
| CLI | [pipeline/\_\_main\_\_.py](pipeline/__main__.py) | `prepare` / `run-agent` / `run-eval` / `summarize` / `all`. |
| Scripts | [scripts/mini-swe-bench-batch.sh](scripts/mini-swe-bench-batch.sh), [scripts/swe-bench-eval.sh](scripts/swe-bench-eval.sh) | Parameterized via env vars — single source of truth for the actual commands. |
| DAG (standalone) | [dags/evaluate_agent.py](dags/evaluate_agent.py) | Subprocess tasks via `uv run`. For `run-airflow-standalone.sh`. |
| DAG (production) | [dags/evaluate_agent_docker.py](dags/evaluate_agent_docker.py) | Same workflow via `DockerOperator`. For the Compose deployment. |
| Deployment | [docker-compose.yaml](docker-compose.yaml) | Airflow + MLflow + Postgres. |

Why scripts *and* Python: the DAG sets env vars (`SUBSET`, `MODEL`, `OUTPUT_DIR`,
`DATASET_NAME`, `RUN_ID`, …) and invokes the shell scripts, so the exact agent /
eval commands stay in one place and remain runnable standalone.

## Configuration (Airflow params)

Required: `split`, `subset`, `workers`. Optional: `model`, `task_slice`,
`run_id`, `cost_limit`, `agent_config`. Trigger from the Airflow UI with
**Trigger DAG w/ config** to override any value; nothing is hard-coded.

`subset` → dataset: `verified → princeton-nlp/SWE-bench_Verified`,
`lite → SWE-bench_Lite`, `full → SWE-bench`.

## Artifact layout

Every run produces one self-describing folder; hand someone `runs/<run-id>/` and
they can reconstruct the whole experiment.

```
runs/<run-id>/
  config.json            # resolved RunConfig (params, dataset, git sha, created_at)
  run-agent/
    preds.json           # SWE-bench predictions
    <instance>/<instance>.traj.json   # mini-swe-agent trajectories
    exit_statuses_*.yaml
  run-eval/
    <model>.<run-id>.json             # SWE-bench summary report
    logs/run_evaluation/<run-id>/<model>/<instance>/{report.json,patch.diff,...}
  logs/
    run-agent.log
    run-eval.log
  metrics.json           # parsed metrics (resolve rate, cost, api calls, ...)
  manifest.json          # pointers to every artifact + MLflow run id + remote URI
```

A committed example built from `sample/` lives at
[runs/sample-verified-astropy3/](runs/sample-verified-astropy3/) (1/3 resolved,
`resolve_rate_submitted = 0.3333`). It was produced by
[scripts/build_sample_run.py](scripts/build_sample_run.py), which lays out the
exact structure from the provided sample data and runs the **real**
`collect_metrics` / `write_manifest` helpers over it.

## MLflow tracking

`summarize_and_log` logs one MLflow run per pipeline run: params (`split`,
`subset`, `workers`, `model`, `task_slice`, `cost_limit`, `dataset_name`),
metrics (`resolved_instances`, `resolve_rate_submitted`, `total_cost_usd`,
`total_api_calls`, …), tags (`run_id`, `git_sha`), and the `config.json` /
`metrics.json` / `manifest.json` artifacts. The MLflow run id is written back
into `manifest.json` so the local folder and the tracking server cross-link.

The demonstration run was logged locally and is reproducible with:

```bash
MLFLOW_TRACKING_URI="sqlite:///$(pwd)/mlflow.db" \
  uv run python -m pipeline summarize --run-dir runs/sample-verified-astropy3 --no-upload
mlflow ui --backend-store-uri "sqlite:///$(pwd)/mlflow.db"   # http://localhost:5000
```

Evidence in [screenshots/](screenshots/): `airflow_dag-graphview.png` /
`airflow_dag-gridview.png` (the four tasks green) and `mlflow_run-overview.png` /
`mlflow_run-metrics.png` / `mlflow_run-artifacts1.png` / `mlflow_run-artifacts2.png`.

## Results — live run on Nebius VM

Executed end-to-end on a Nebius VM (Ubuntu 24.04, 16 vCPU / 196 GB) via the
`evaluate_agent` Airflow DAG, params `subset=verified, split=test, workers=2,
task_slice=0:3`:

| Field | Value |
|---|---|
| run_id | `20260627-115659__nebius__moonshotai__Kimi-K2.6__verified` |
| model | `nebius/moonshotai/Kimi-K2.6` |
| submitted / completed | 3 / 3 |
| **resolved** | **2** (`astropy__astropy-12907`, `astropy__astropy-13236`) |
| resolve_rate_submitted | **0.6667** |
| total_api_calls | 152 |
| MLflow run id | `a74f1e893f2a4ba8b91807863eb49b00` |
| git_sha | `1dc8a82` |

The committed run folder
[runs/20260627-115659__nebius__moonshotai__Kimi-K2.6__verified/](runs/20260627-115659__nebius__moonshotai__Kimi-K2.6__verified/)
contains the full config / predictions / trajectories / eval logs+reports /
metrics / manifest for this run. (The earlier
`runs/sample-verified-astropy3/` remains as a structure reference.)

### Compose / DockerOperator run

The same workflow was also run via `evaluate_agent_docker` on the
`docker-compose.yaml` stack (Airflow + MLflow + Postgres). All five tasks
(`make_run_id` + four `DockerOperator` steps) succeeded, each in its own
container, logging to the containerized MLflow server:

| Field | Value |
|---|---|
| run_id | `20260627T132951__verified` (`task_slice=0:2`) |
| submitted / resolved | 2 / **1** (`resolve_rate_submitted 0.5`) |
| MLflow | logged to the compose `mlflow` service (`http://mlflow:5000`) |
| `git_sha` tag | `unknown` — the project image ships code without the `.git` dir |

Evidence: `screenshots/airflow_docker_dag.png`,
`screenshots/airflow_docker_run-details.png`, `screenshots/mlflow_docker_run.png`.

## How to run

### Standalone (easy mode)

```bash
cp .env.example .env          # add NEBIUS_API_KEY
uv sync
bash run-airflow-standalone.sh   # http://localhost:8080  (admin/admin)
# Trigger the "evaluate_agent" DAG (optionally with config).
```

Run the whole pipeline without Airflow (handy for testing):

```bash
uv run python -m pipeline all --split test --subset verified --workers 2 --task-slice 0:3
```

### Production-style (Docker Compose)

```bash
cp .env.example .env          # add NEBIUS_API_KEY
docker compose build          # build mlops-assignment:latest (agent + eval env)
docker compose up -d          # postgres + mlflow(:5000) + airflow(:8080)
# Trigger the "evaluate_agent_docker" DAG.
```

Each step runs in a fresh container from the project image; artifacts are shared
via the `mlops_runs` named volume, and MLflow is reachable at `http://mlflow:5000`.

## Reproduce a run by run-id

`runs/<run-id>/config.json` records everything needed. To re-evaluate existing
predictions, re-run `run-eval` + `summarize` for that run dir; to reproduce from
scratch, feed the same params (from `config.json`) to a fresh trigger or to
`python -m pipeline all`.

## Long-term storage

Set `ARTIFACTS_S3_BUCKET` (plus `AWS_*` / `AWS_ENDPOINT_URL` for S3-compatible
Object Storage like Nebius). `summarize_and_log` then uploads the full
`runs/<run-id>/` tree and records the `s3://…` URI in `manifest.json` and as an
MLflow tag. If unset, the run still lives completely under `runs/<run-id>/`
locally and the upload step is a documented no-op.

## Reliability

- `retries=1` DAG default; MLflow and S3 steps never fail the run (they log a
  warning and continue) so a tracking-server hiccup can't lose a completed eval.
- Agent/eval tasks have no execution timeout (long benchmark runs); add one per
  environment if needed.

## Status / caveats

- **Verified live on a Nebius VM**: the `evaluate_agent` Airflow DAG ran the real
  mini-swe-agent + SWE-bench evaluation end-to-end (all four tasks green),
  produced the structured run folder above, and logged the run to MLflow
  (see the Results section and `screenshots/`).
- **Compose path also verified live**: `evaluate_agent_docker` ran end-to-end on
  the `docker-compose.yaml` stack (Airflow + MLflow + Postgres), all five tasks
  green, each step isolated in its own container via `DockerOperator` and the
  mounted Docker socket (see the Compose run above).
- Compose note: the Airflow container mounts `/var/run/docker.sock` to launch
  DockerOperator containers; on some hosts the docker socket gid must be granted
  to the Airflow user.
