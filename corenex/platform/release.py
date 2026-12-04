"""Version the public evidence manifest and optionally record a release audit."""

import argparse
import json
import os
import subprocess
from pathlib import Path

from corenex.ingestion.acquisition import write_json

from .evidence import artifact_hash, benchmark, read_json, read_readiness
from .settings import DATA, ROOT

POINTERS = (
    "dvc.lock",
    "data/raw/approved.dvc",
    "data/phase2-esco.dvc",
    "data/phase2-taxonomy.dvc",
    "data/phase3-public.dvc",
    "data/raw/phase3-jobspiq.dvc",
    "data/phase4-public.dvc",
)


def build(version):
    readiness = read_readiness()
    taxonomy = read_json(DATA / "phase2-taxonomy" / "source.json")
    index = read_json(DATA / "phase2-taxonomy" / "index-version.json")
    warehouse = read_json(DATA / "processed" / "release.json")
    return {
        "release": version,
        "source_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "dvc_sha256": {name: artifact_hash(ROOT / name) for name in POINTERS},
        "warehouse_pipeline_version": warehouse.get("pipeline_version"),
        "assessment": readiness,
        "phase2_benchmark": benchmark(),
        "taxonomy_version": taxonomy.get("version"),
        "taxonomy_embedding_revision": index.get("revision"),
        "models_promoted": 0,
        "record_type": "integration_release_readiness",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--track", action="store_true")
    args = parser.parse_args()
    if args.track and not os.getenv("MLFLOW_TRACKING_URI"):
        parser.error("--track requires MLFLOW_TRACKING_URI")
    report = build(args.version)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    if args.track:
        import mlflow

        mlflow.set_experiment("CoreNex Phase 5 Integration")
        with mlflow.start_run(run_name="integration-release-audit") as run:
            mlflow.log_params(
                {
                    key: report[key]
                    for key in ("release", "source_commit", "taxonomy_version")
                }
            )
            mlflow.log_metric("models_promoted", report["models_promoted"])
            mlflow.log_artifact(args.output)
            print(
                json.dumps(
                    {"experiment_id": run.info.experiment_id, "run_id": run.info.run_id}
                )
            )


if __name__ == "__main__":
    main()
