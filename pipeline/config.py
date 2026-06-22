"""Run configuration: parameters in, a fully-resolved ``RunConfig`` out.

The DAG (or a human) supplies loose params; ``build_run_config`` turns them into
a normalized, serializable config that every later step reads back from
``runs/<run-id>/config.json``. No experiment values are hard-coded into the
pipeline logic -- defaults live here and can be overridden by params.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# A SWE-bench "subset" (used by mini-swe-agent) maps to a concrete HuggingFace
# dataset name (used by the SWE-bench evaluation harness).
SUBSET_TO_DATASET: dict[str, str] = {
    "verified": "princeton-nlp/SWE-bench_Verified",
    "lite": "princeton-nlp/SWE-bench_Lite",
    "full": "princeton-nlp/SWE-bench",
}

DEFAULT_MODEL = "nebius/moonshotai/Kimi-K2.6"
DEFAULT_AGENT_CONFIG = "mini-swe-agent/src/minisweagent/config/benchmarks/swebench.yaml"
CONFIG_FILENAME = "config.json"


def dataset_name_for_subset(subset: str) -> str:
    """Resolve a SWE-bench subset name to its HuggingFace dataset id."""
    key = subset.strip().lower()
    if key not in SUBSET_TO_DATASET:
        raise ValueError(
            f"Unknown subset {subset!r}; expected one of {sorted(SUBSET_TO_DATASET)}"
        )
    return SUBSET_TO_DATASET[key]


def sanitize_model(model: str) -> str:
    """Mirror SWE-bench's model-name sanitization (used in output filenames)."""
    return model.replace("/", "__")


def _git_sha(project_root: Path) -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=project_root,
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip()
    except Exception:
        return None


def _default_run_id(model: str, subset: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{stamp}__{sanitize_model(model)}__{subset}"


@dataclass
class RunConfig:
    """Fully-resolved configuration for one agent+eval run."""

    run_id: str
    split: str
    subset: str
    workers: int
    model: str
    dataset_name: str
    runs_root: str
    created_at: str
    task_slice: str | None = None
    cost_limit: float | None = None
    agent_config: str | None = None
    git_sha: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def run_dir(self) -> Path:
        return Path(self.runs_root) / self.run_id

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def write(self, run_dir: Path | None = None) -> Path:
        run_dir = Path(run_dir) if run_dir else self.run_dir
        run_dir.mkdir(parents=True, exist_ok=True)
        path = run_dir / CONFIG_FILENAME
        path.write_text(json.dumps(self.to_dict(), indent=2, sort_keys=True))
        return path

    @classmethod
    def read(cls, run_dir: Path) -> "RunConfig":
        data = json.loads((Path(run_dir) / CONFIG_FILENAME).read_text())
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        extra = {k: v for k, v in data.items() if k not in known}
        base = {k: v for k, v in data.items() if k in known}
        base.setdefault("extra", {})
        base["extra"].update(extra)
        return cls(**base)


def build_run_config(params: dict[str, Any], project_root: Path | None = None) -> RunConfig:
    """Turn loose Airflow/CLI params into a normalized :class:`RunConfig`.

    Required: ``split``, ``subset``, ``workers``.
    Optional: ``model``, ``task_slice``, ``run_id``, ``cost_limit``, ``agent_config``,
    ``runs_root``.
    """
    project_root = Path(project_root) if project_root else Path.cwd()

    split = str(params.get("split") or "test").strip()
    subset = str(params.get("subset") or "verified").strip().lower()
    workers = int(params.get("workers") or 1)
    model = str(params.get("model") or DEFAULT_MODEL).strip()

    task_slice = params.get("task_slice")
    task_slice = str(task_slice).strip() if task_slice not in (None, "") else None

    cost_limit = params.get("cost_limit")
    cost_limit = float(cost_limit) if cost_limit not in (None, "") else None

    agent_config = params.get("agent_config")
    agent_config = (
        str(agent_config).strip()
        if agent_config not in (None, "")
        else DEFAULT_AGENT_CONFIG
    )

    runs_root = params.get("runs_root") or str(project_root / "runs")

    run_id = params.get("run_id")
    run_id = str(run_id).strip() if run_id not in (None, "") else _default_run_id(model, subset)

    return RunConfig(
        run_id=run_id,
        split=split,
        subset=subset,
        workers=workers,
        model=model,
        dataset_name=dataset_name_for_subset(subset),
        runs_root=str(runs_root),
        created_at=datetime.now(timezone.utc).isoformat(),
        task_slice=task_slice,
        cost_limit=cost_limit,
        agent_config=agent_config,
        git_sha=_git_sha(project_root),
    )
