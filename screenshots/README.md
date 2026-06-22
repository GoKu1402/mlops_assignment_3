# Screenshots

Capture these from the VM deployment as evidence (referenced in `REPORT.md`):

- `airflow_dag.png` — the `evaluate_agent` (or `evaluate_agent_docker`) DAG graph
  with all four tasks green after a completed run.
- `mlflow_runs.png` — the MLflow UI showing logged runs and metrics
  (`resolve_rate_submitted`, `total_cost_usd`, …) so runs can be compared.
- `object_storage_artifacts.png` — Object Storage UI / CLI output showing the
  uploaded `runs/<run-id>/` artifacts (only if `ARTIFACTS_S3_BUCKET` is used).
