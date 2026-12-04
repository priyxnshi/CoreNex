"""Publish an allowlisted Phase 2 metrics summary using the configured MLflow account."""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

import mlflow

from .settings import LOCAL


def publish(path: Path):
    report = json.loads(path.read_text(encoding="utf-8"))
    local_run = report["mlflow_run_id"]
    if not re.fullmatch(r"[0-9a-f]{32}", local_run):
        raise ValueError("expected a valid local MLflow run ID")
    if not os.environ.get("MLFLOW_TRACKING_URI"):
        raise ValueError("MLFLOW_TRACKING_URI must point at the authorized tracking server")
    group = mlflow.set_experiment("CoreNex Phase 2 SkillSpan")
    client = mlflow.MlflowClient()
    complete = client.search_runs([group.experiment_id],
                                  filter_string=f"tags.local_run_id = '{local_run}' AND attributes.status = 'FINISHED'")
    if complete:
        return complete[0].info.run_id
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with mlflow.start_run(run_name=report["checkpoint_version"], tags={
        "local_run_id": local_run, "corenex_git": revision, "checkpoint_distribution": "local_only",
        "india_corpus_status": report["india_test"]["status"],
    }) as run:
        mlflow.log_params({**report["training"], "skillspan_revision": report["dataset"]["revision"],
                           "checkpoint_sha256": report["checkpoint_sha256"], "device": report["device"],
                           "checkpoint_local_path": "data/phase2-local/bert",
                           **{f"{name}_sha256": sha for name, sha in report["dataset"]["sha256"].items()},
                           **{f"{name}_rows": detail["used"] for name, detail in report["dataset"]["splits"].items()}})
        for entry in report["history"]:
            mlflow.log_metrics({"train_loss": entry["loss"], "validation_f1": entry["validation"]["f1"]},
                               step=entry["epoch"])
        outcomes = {"duration_seconds": report["training_seconds"], "selected_epoch": report["best_epoch"]}
        for model in ("dictionary_test", "bert_test"):
            for layer, measurements in (("micro", report[model]["micro"]), *report[model]["classes"].items()):
                for field in ("precision", "recall", "f1"):
                    outcomes[f"{model}_{layer}_{field}"] = measurements[field]
        mlflow.log_metrics(outcomes)
        return run.info.run_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=LOCAL / "reports" / "skillspan-evaluation.json")
    args = parser.parse_args()
    print(publish(args.report))
