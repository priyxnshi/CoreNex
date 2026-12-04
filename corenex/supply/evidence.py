"""Build the approved curriculum pilot and source-readiness release."""

import argparse
import hashlib
import json
import os
from datetime import date

from corenex.ingestion.acquisition import write_json
from .curriculum import coverage
from .settings import LOCAL, POLICY, PUBLIC, ROOT


def build(audit_date):
    prior = ROOT / "data" / "phase3-public" / "readiness.json"
    phase3 = json.loads(prior.read_text(encoding="utf-8"))
    draft = json.loads((LOCAL / "curriculum.json").read_text(encoding="utf-8"))
    if draft["model_version"] != "corenex-dictionary-v1" or draft["taxonomy_version"] != "v1.2.0":
        raise ValueError("reproduce the pilot with the pinned dictionary and taxonomy")
    pinned = json.loads((ROOT / "config" / "phase4-curriculum-pilot.json").read_text(encoding="utf-8"))
    documents = []
    for asset in pinned:
        if not asset["publish_summary"]:
            continue
        candidate = next((row for row in draft["documents"] if row["document_id"] == asset["document_id"]), None)
        metadata = {key: value for key, value in asset.items() if key not in {"filename", "analysis_approved"}}
        if (not candidate or any(candidate.get(key) != value for key, value in metadata.items()) or
                candidate.get("status") != "analyzed"):
            raise ValueError("pilot input does not match the approved source and analysis")
        documents.append(candidate)
    curriculum = {"method_version": POLICY["version"], "taxonomy_version": draft["taxonomy_version"],
                  "model_version": draft["model_version"], "documents": documents}
    table = [{**row, "reviewed_complete_curriculum": False, "academic_evidence_date": audit_date.isoformat()}
             for row in coverage(curriculum)]
    report = {
        "as_of": audit_date.isoformat(), "status": "insufficient_evidence", "pipeline_version": POLICY["version"],
        "phase3": {"eligible_monthly_skill_series": phase3["eligible_calendar_monthly_skill_series"],
                   "published_forecasts": phase3["published_forecasts"],
                   "readiness_manifest_sha256": hashlib.sha256(prior.read_bytes()).hexdigest(),
                   "reason": "No validated Phase 3 market forecast release for an aligned entrant cohort"},
        "supply": {"eligible_assessed_entrant_series": 0, "approved_learner_batches": 0,
                   "reason": "No approved representative entrant assessments, available-entrant flow or calibrated seats"},
        "curriculum": {"documents": len(documents), "mapped_skills": len({skill["skill_id"] for row in table for skill in row["skills"]}),
                       "evidence_kind": "archived_curriculum_exposure", "taxonomy_version": draft["taxonomy_version"],
                       "model_version": draft["model_version"]},
        "outcomes": {"market_sgi_values": 0, "market_recommendations": 0, "expert_judgements": 0, "user_trials": 0},
    }
    PUBLIC.mkdir(parents=True, exist_ok=True)
    write_json(PUBLIC / "readiness.json", report)
    write_json(PUBLIC / "curriculum-pilot.json", curriculum)
    write_json(PUBLIC / "curriculum-coverage.json", table)
    return report


def track(report):
    import mlflow

    mlflow.set_experiment("CoreNex Phase 4 Readiness")
    with mlflow.start_run(run_name="curriculum-and-comparability-audit") as run:
        mlflow.set_tags({"purpose": "source_readiness", "data_status": report["status"]})
        mlflow.log_params({"pipeline_version": report["pipeline_version"], "as_of": report["as_of"],
                           "taxonomy_version": report["curriculum"]["taxonomy_version"],
                           "extractor": report["curriculum"]["model_version"]})
        mlflow.log_metrics({"curriculum_documents": report["curriculum"]["documents"],
                            "curriculum_mapped_skills": report["curriculum"]["mapped_skills"], **report["outcomes"]})
        mlflow.log_artifact(PUBLIC / "readiness.json")
        print(json.dumps({"experiment_id": run.info.experiment_id, "run_id": run.info.run_id}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--track", action="store_true")
    args = parser.parse_args()
    if args.track and not os.environ.get("MLFLOW_TRACKING_URI"):
        parser.error("--track requires MLFLOW_TRACKING_URI")
    report = build(args.as_of)
    if args.track:
        track(report)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
