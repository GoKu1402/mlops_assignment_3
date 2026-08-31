"""Production-style DAG: same workflow, isolated via DockerOperator.

prepare_run -> run_agent -> run_eval -> summarize_and_log, where each step runs
in a fresh container from the project image (built from ./Dockerfile). Use this
DAG with the docker-compose deployment.

Run artifacts are shared between the per-step containers through a named Docker
volume (``RUNS_VOLUME``) mounted at /mlops-assignment/runs. A deterministic
run_id is computed up front so every container resolves the same run directory
without relying on in-container state.
"""

from __future__ import annotations

import os
from datetime import datetime

from airflow.decorators import dag, task
from airflow.models.param import Param
from airflow.providers.docker.operators.docker import DockerOperator
from docker.types import Mount

IMAGE = os.environ.get("PIPELINE_IMAGE", "coding-agent-evaluation-pipeline:latest")
RUNS_VOLUME = os.environ.get("RUNS_VOLUME", "mlops_runs")
NETWORK = os.environ.get("DOCKER_NETWORK", "mlops-net")
RUNS_ROOT = "/mlops-assignment/runs"

# Environment forwarded into each task container.
TASK_ENV = {
    "NEBIUS_API_KEY": os.environ.get("NEBIUS_API_KEY", ""),
    "MLFLOW_TRACKING_URI": os.environ.get("MLFLOW_TRACKING_URI", "http://mlflow:5000"),
    "MLFLOW_EXPERIMENT_NAME": os.environ.get("MLFLOW_EXPERIMENT_NAME", "swe-bench-agent-eval"),
    "MSWEA_COST_TRACKING": "ignore_errors",
    "ARTIFACTS_S3_BUCKET": os.environ.get("ARTIFACTS_S3_BUCKET", ""),
    "ARTIFACTS_S3_PREFIX": os.environ.get("ARTIFACTS_S3_PREFIX", "runs"),
    "AWS_ENDPOINT_URL": os.environ.get("AWS_ENDPOINT_URL", ""),
    "AWS_ACCESS_KEY_ID": os.environ.get("AWS_ACCESS_KEY_ID", ""),
    "AWS_SECRET_ACCESS_KEY": os.environ.get("AWS_SECRET_ACCESS_KEY", ""),
}

PARAMS = {
    "split": Param("test", type="string"),
    "subset": Param("verified", type="string", enum=["verified", "lite", "full"]),
    "workers": Param(2, type="integer", minimum=1),
    "model": Param("nebius/moonshotai/Kimi-K2.6", type="string"),
    "task_slice": Param("0:3", type=["null", "string"]),
    "run_id": Param(None, type=["null", "string"]),
    "cost_limit": Param(None, type=["null", "number"]),
}


def _docker_task(task_id: str, command: str) -> DockerOperator:
    return DockerOperator(
        task_id=task_id,
        image=IMAGE,
        command=command,
        environment=TASK_ENV,
        mounts=[
            # Shared run artifacts across the prepare/agent/eval/summarize steps.
            Mount(source=RUNS_VOLUME, target=RUNS_ROOT, type="volume"),
            # The agent and eval steps run Docker themselves (SWE-bench task
            # containers), so each task needs the host Docker socket.
            Mount(source="/var/run/docker.sock", target="/var/run/docker.sock", type="bind"),
        ],
        network_mode=NETWORK,
        auto_remove="success",
        mount_tmp_dir=False,
        docker_url="unix://var/run/docker.sock",
        retrieve_output=False,
    )


@dag(
    dag_id="evaluate_agent_docker",
    description="DockerOperator version of the agent evaluation pipeline",
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
    params=PARAMS,
    default_args={"retries": 1},
    tags=["mlops", "swe-bench", "evaluation", "docker"],
)
def evaluate_agent_docker():
    @task
    def make_run_id(**context) -> str:
        p = context["params"]
        if p.get("run_id"):
            return str(p["run_id"])
        stamp = context["ts_nodash"]
        return f"{stamp}__{str(p['subset'])}"

    run_id = make_run_id()

    # Build option strings from params once; reused across tasks.
    common = (
        "--run-id {{ ti.xcom_pull(task_ids='make_run_id') }} "
        f"--runs-root {RUNS_ROOT}"
    )
    prepare = _docker_task(
        "prepare_run",
        "prepare "
        "--split {{ params.split }} --subset {{ params.subset }} "
        "--workers {{ params.workers }} --model {{ params.model }} "
        "--task-slice {{ params.task_slice or '0:3' }} " + common,
    )
    run_dir_tmpl = f"{RUNS_ROOT}/{{{{ ti.xcom_pull(task_ids='make_run_id') }}}}"
    agent = _docker_task("run_agent", f"run-agent --run-dir {run_dir_tmpl}")
    evaluate = _docker_task("run_eval", f"run-eval --run-dir {run_dir_tmpl}")
    summarize = _docker_task("summarize_and_log", f"summarize --run-dir {run_dir_tmpl}")

    run_id >> prepare >> agent >> evaluate >> summarize


evaluate_agent_docker()
