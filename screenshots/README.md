# Screenshots — evidence from the live Nebius VM run

Captured from the `evaluate_agent` run
(`run_id = 20260627-115659__nebius__moonshotai__Kimi-K2.6__verified`, resolved 2/3):

- `airflow_dag-graphview.png` — Airflow Graph view, all four tasks green.
- `airflow_dag-gridview.png` — Airflow Grid / task-instances, all `Success`.
- `mlflow_run-overview.png` — MLflow run overview (run id, tags, source).
- `mlflow_run-metrics.png` — logged metrics (resolved_instances, resolve_rate_submitted, …).
- `mlflow_run-artifacts1.png` / `mlflow_run-artifacts2.png` — logged artifacts
  (`config.json`, `metrics.json`, `manifest.json`).

`object_storage_artifacts.png` — only if the optional S3 / Object Storage upload
(`ARTIFACTS_S3_BUCKET`) is exercised.
