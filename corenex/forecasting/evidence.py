"""Public descriptive evidence stays separate from the monthly forecast input."""

import argparse
import hashlib
import json
import os

import pandas as pd

from corenex.ingestion.acquisition import acquire_asset, http_session, snapshot, write_json
from corenex.ingestion.formats import read_table
from corenex.ingestion.jobspiq import ingest
from corenex.ingestion.pipeline import read_release
from .settings import CONFIG, DATA, POLICY, ROOT


def provider_asset(day):
    group = CONFIG["jobspiq"]
    version = group["revision"]
    return {
        "id": f"jobspiq_skills_{day.replace('-', '')}", "source": group["provider"],
        "origin": "https://jobspiq.in/data", "version": f"{day}@{version}",
        "url": f"https://raw.githubusercontent.com/jobspiq/jobspiq-public/{version}/data/{day}/skills-demand-india.csv",
        "format": "csv", "licence": group["licence"], "decision": "approved",
    }


def prepare():
    phase1, tables = read_release(DATA / "processed")
    rows = []
    manifests = {}
    quality = {}
    with http_session() as session:
        for day in CONFIG["jobspiq"]["dates"]:
            if day == tables["jobspiq_skills"]["as_of"].iloc[0]:
                data = tables["jobspiq_skills"].drop(columns=["source_asset", "source_version", "source_sha256"])
                source = phase1["datasets"]["jobspiq_skills"]["source"]
            else:
                asset = provider_asset(day)
                _, source = acquire_asset(session, asset, DATA / "raw" / "phase3-jobspiq")
                path, _ = snapshot(asset, DATA / "raw" / "phase3-jobspiq")
                data, profile = ingest(read_table(path, asset["format"]), dict(asset, id="jobspiq_skills"))
                quality[day] = {"missing_count": profile["missing_count"], "duplicate_rows": profile["duplicate_rows"]}
            rows.append(data.assign(source_sha256=source["sha256"], measurement="active_trailing_30_days"))
            manifests[day] = source
    descriptive = pd.concat(rows, ignore_index=True)
    if descriptive.duplicated(["as_of", "skill"]).any():
        raise ValueError("duplicate Jobspiq observation")
    lynceus = tables["lynceus_jobs"]
    valid_dates = lynceus["posted_date"].replace("", pd.NA).dropna()
    old = pd.read_csv(ROOT / "weekly_skill_demand.csv")
    esco = tables["esco_software_developer"]
    phase2_path = ROOT / "reports" / "phase2" / "skillspan-confidence-followup.json"
    metrics = json.loads(phase2_path.read_text(encoding="utf-8"))
    report = {
        "status": "insufficient_history", "model_runs": 0, "published_forecasts": 0,
        "phase1_release": hashlib.sha256((DATA / "processed" / "release.json").read_bytes()).hexdigest(),
        "pipeline_version": POLICY["pipeline_version"],
        "minimum_training_months": POLICY["min_training_months"],
        "horizons": POLICY["horizons"],
        "eligible_calendar_monthly_skill_series": 0,
        "jobspiq": {
            "snapshot_dates": sorted(manifests), "counts_by_date": descriptive.groupby("as_of").size().to_dict(),
            "source_manifests": manifests, "additional_snapshot_quality": quality,
            "reason": "rolling 30-day active posting snapshots, overlapping early dates, no cohort denominators",
        },
        "lynceus": {
            "rows": len(lynceus), "dates_present": len(valid_dates), "min_posted_date": min(valid_dates),
            "max_posted_date": max(valid_dates), "rows_with_skill_evidence": 0,
            "known_city_rows": int(lynceus["city"].notna().sum()),
            "reason": "single active inventory snapshot with no skill fields or descriptions",
        },
        "legacy_weekly": {"rows": len(old), "weeks": old["week"].nunique(), "min_week": min(old["week"]),
                          "max_week": max(old["week"]),
                          "reason": "mention counts lack a verified India posting cohort and denominators"},
        "phase2": {"linked_esco_skills": esco["skill_id"].nunique(),
                   "filtered_english_test_f1": metrics["test"]["filtered"]["f1"],
                   "india_heldout_result": None, "posting_level_extractions_for_forecast": 0},
    }
    return descriptive, report


def chart(frame, output):
    from plotly import graph_objects as go
    from plotly.subplots import make_subplots

    recent = frame[frame["as_of"] == frame["as_of"].max()].nsmallest(10, "rank")
    graph = make_subplots(rows=2, cols=1, subplot_titles=(
        "Latest snapshot: share of active postings", "Snapshot comparisons: top five in the latest release"))
    graph.add_trace(go.Bar(x=recent["skill"], y=recent["share_of_tech_jobs_pct"],
                           name="Share of active postings"), row=1, col=1)
    snapshot_dates = sorted(frame["as_of"].unique())
    for skill in recent["skill"].head(5):
        series = frame[frame["skill"] == skill].set_index("as_of").reindex(snapshot_dates)
        graph.add_trace(go.Scatter(x=series.index, y=series["share_of_tech_jobs_pct"],
                                   name=skill, mode="markers", connectgaps=False), row=2, col=1)
    graph.update_yaxes(title_text="Share (%)")
    graph.update_layout(title="Jobspiq India IT skills · trailing 30-day snapshots",
                        height=700, template="plotly_white",
                        margin=dict(b=90))
    graph.add_annotation(text="Source: Jobspiq (jobspiq.in/data), CC BY 4.0. Markers indicate reported snapshot values.",
                         xref="paper", yref="paper", x=0, y=-0.12, showarrow=False, xanchor="left")
    graph.write_html(output, include_plotlyjs=True, div_id="corenex-jobspiq-snapshots")


def track_readiness(report, path):
    import mlflow

    mlflow.set_experiment("CoreNex Phase 3 Readiness")
    with mlflow.start_run(run_name="india-skill-demand-source-audit") as run:
        mlflow.set_tags({"purpose": "data_readiness", "data_status": report["status"]})
        mlflow.log_params({"pipeline_version": report["pipeline_version"],
                           "phase1_release": report["phase1_release"],
                           "jobspiq_revision": CONFIG["jobspiq"]["revision"]})
        mlflow.log_metrics({"descriptive_snapshots": len(report["jobspiq"]["snapshot_dates"]),
                            "descriptive_skill_rows": sum(report["jobspiq"]["counts_by_date"].values()),
                            "eligible_monthly_skill_series": report["eligible_calendar_monthly_skill_series"],
                            "market_models_trained": report["model_runs"],
                            "published_forecasts": report["published_forecasts"]})
        mlflow.log_artifact(path)
        print(json.dumps({"experiment_id": run.info.experiment_id, "run_id": run.info.run_id}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-chart", action="store_true")
    parser.add_argument("--track", action="store_true")
    options = parser.parse_args()
    if options.track and not os.environ.get("MLFLOW_TRACKING_URI"):
        parser.error("--track requires MLFLOW_TRACKING_URI")
    rows, report = prepare()
    output = DATA / "phase3-public"
    output.mkdir(parents=True, exist_ok=True)
    rows.to_csv(output / "jobspiq-descriptive.csv", index=False)
    write_json(output / "readiness.json", report)
    if not options.without_chart:
        chart(rows, output / "jobspiq-snapshots.html")
    print(json.dumps({"status": report["status"], "snapshots": report["jobspiq"]["counts_by_date"]}))
    if options.track:
        track_readiness(report, output / "readiness.json")


if __name__ == "__main__":
    main()
