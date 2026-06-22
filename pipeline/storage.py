"""Optional long-term storage: upload the run folder to S3 / Object Storage.

Enabled by setting ``ARTIFACTS_S3_BUCKET`` (and optionally ``ARTIFACTS_S3_PREFIX``
and ``AWS_ENDPOINT_URL`` for S3-compatible Object Storage such as Nebius). If no
bucket is configured this is a no-op and the run still lives fully under
``runs/<run-id>/`` locally.
"""

from __future__ import annotations

import os
from pathlib import Path

from .config import RunConfig


def maybe_upload_to_s3(cfg: RunConfig, run_dir: Path) -> str | None:
    """Upload ``run_dir`` recursively to S3 if configured. Returns the s3:// URI."""
    bucket = os.environ.get("ARTIFACTS_S3_BUCKET")
    if not bucket:
        print("[storage] ARTIFACTS_S3_BUCKET not set; skipping remote upload", flush=True)
        return None

    try:
        import boto3
    except Exception as exc:  # pragma: no cover - import guard
        print(f"[storage] boto3 not available ({exc}); skipping upload", flush=True)
        return None

    prefix = os.environ.get("ARTIFACTS_S3_PREFIX", "runs").strip("/")
    endpoint = os.environ.get("AWS_ENDPOINT_URL")  # for S3-compatible Object Storage
    key_prefix = f"{prefix}/{cfg.run_id}" if prefix else cfg.run_id

    try:
        s3 = boto3.client("s3", endpoint_url=endpoint) if endpoint else boto3.client("s3")
        run_dir = Path(run_dir)
        uploaded = 0
        for path in run_dir.rglob("*"):
            if path.is_file():
                key = f"{key_prefix}/{path.relative_to(run_dir).as_posix()}"
                s3.upload_file(str(path), bucket, key)
                uploaded += 1
        uri = f"s3://{bucket}/{key_prefix}/"
        print(f"[storage] uploaded {uploaded} files to {uri}", flush=True)
        return uri
    except Exception as exc:
        print(f"[storage] upload failed ({exc}); continuing with local artifacts", flush=True)
        return None
