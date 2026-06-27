# Screenshots — evidence from the live Nebius VM run

Captured from the `evaluate_agent` run
(`run_id = 20260627-115659__nebius__moonshotai__Kimi-K2.6__verified`, resolved 2/3):

- `airflow_dag-graphview.png` — Airflow Graph view, all four tasks green.
- `airflow_dag-gridview.png` — Airflow Grid / task-instances, all `Success`.
- `mlflow_run-overview.png` — MLflow run overview (run id, tags, source).
- `mlflow_run-metrics.png` — logged metrics (resolved_instances, resolve_rate_submitted, …).
- `mlflow_run-artifacts1.png` / `mlflow_run-artifacts2.png` — logged artifacts
  (`config.json`, `metrics.json`, `manifest.json`).

Compose / DockerOperator path (`evaluate_agent_docker`, run `20260627T132951__verified`):

- `airflow_docker_dag.png` — Graph view, the four DockerOperator steps + make_run_id green.
- `airflow_docker_run-details.png` — run details / config on the Compose Airflow (v2.10.4).
- `mlflow_docker_run.png` — the run logged to the containerized MLflow server.

`object_storage_artifacts.png` — only if the optional S3 / Object Storage upload
(`ARTIFACTS_S3_BUCKET`) is exercised.
