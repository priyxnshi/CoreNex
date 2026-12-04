"""Record source and transformation lineage in the configured MLflow server."""

import hashlib
import os
import subprocess
from pathlib import Path

import mlflow

from .pipeline import read_release


def record(processed):
    if not os.getenv("MLFLOW_TRACKING_URI"):
        raise RuntimeError("set MLFLOW_TRACKING_URI before starting an MLflow run")
    manifest, _ = read_release(processed)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    lock = Path("dvc.lock")
    if not lock.is_file():
        raise RuntimeError("run dvc repro before recording Phase 1 lineage")
    mlflow.set_experiment("CoreNex data foundation")
    with mlflow.start_run(run_name="phase1-validation") as run:
        mlflow.set_tags({"git_commit": revision, "pipeline_version": manifest["pipeline_version"],
                         "dvc_lock_sha256": hashlib.sha256(lock.read_bytes()).hexdigest()})
        for key, item in manifest["datasets"].items():
            mlflow.log_param(f"{key}.revision", item["source"]["version"])
            mlflow.log_param(f"{key}.sha256", item["source"]["sha256"])
            mlflow.log_metric(f"{key}.rows", item["rows"])
        return run.info.run_id
