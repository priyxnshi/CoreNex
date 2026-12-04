"""Materialize a forecast release from approved posting and coverage exports."""

import argparse
import hashlib
import json
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path

from corenex.ingestion.acquisition import write_json
from .backtest import run
from .demand import HORIZONS, aggregate
from .diagnostics import describe
from .models import ADVANCED, BASELINES
from .settings import DATA, POLICY

INPUTS = ("postings.jsonl", "mentions.jsonl", "coverage.jsonl", "skills.jsonl")
PROVENANCE = ("source_id", "source_version", "licence", "rights_ref", "taxonomy_version", "methodology_version")


def load_bundle(root):
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("genuine_postings") is not True or manifest.get("forecast_use_approved") is not True
            or any(not manifest.get(key) for key in PROVENANCE)):
        raise ValueError("Supply an approved genuine posting bundle with source, rights and taxonomy provenance")
    datasets = []
    for name in INPUTS:
        raw = (root / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["sha256"][name]:
            raise ValueError(f"bundle hash mismatch for {name}")
        datasets.append([json.loads(line) for line in raw.decode("utf-8-sig").splitlines() if line.strip()])
    postings, mentions, coverage, catalog = datasets
    for row in postings:
        row["posted_date"] = date.fromisoformat(row["posted_date"]) if row["posted_date"] else None
    for row in coverage:
        row["month"] = date.fromisoformat(row["month"])
        row["available_on"] = date.fromisoformat(row["available_on"]) if row["available_on"] else None
    if any(row["taxonomy_version"] != manifest["taxonomy_version"] for row in catalog + mentions):
        raise ValueError("bundle mixes incompatible taxonomy versions")
    return manifest, postings, mentions, coverage, [row["skill_id"] for row in catalog]


def historical(rows):
    return [{**asdict(item), "month": item.month.isoformat(),
             "available_on": item.available_on.isoformat() if item.available_on else None,
             "share": item.share} for item in rows]


def build(bundle, as_of, advanced):
    manifest, postings, mentions, coverage, skills = load_bundle(bundle)
    # Initial release represents a fixed snapshot. Explicit missing and partial
    # observations can be retained, but future releases must not enter this run.
    coverage = [row for row in coverage if row["month"] <= as_of.replace(day=1)
                and (row["available_on"] is None or row["available_on"] <= as_of)]
    future_postings = {row["posting_id"] for row in postings
                       if row["posted_date"] is not None and row["posted_date"] > as_of}
    postings = [row for row in postings if row["posting_id"] not in future_postings]
    mentions = [row for row in mentions if row["posting_id"] not in future_postings]
    group, checks = aggregate(postings, mentions, coverage, skills)
    candidates = [*BASELINES, *(candidate for candidate in ADVANCED if candidate.name in advanced)]
    analysis = []
    for key, rows in sorted(group.items()):
        outcomes = {str(horizon): run(rows, horizon, as_of, candidates) for horizon in HORIZONS}
        for horizon, outcome in outcomes.items():
            if outcome["status"] == "available":
                model_fingerprint = hashlib.sha256(json.dumps({
                    "key": asdict(key), "horizon": horizon, "as_of": as_of.isoformat(),
                    "source": manifest["sha256"], "pipeline": POLICY["pipeline_version"],
                    "model": outcome["model"], "explanation": outcome["explanation"],
                    "forecast": outcome["forecast"],
                }, sort_keys=True).encode()).hexdigest()
                outcome["model_version"] = model_fingerprint
        analysis.append({"key": asdict(key), "history": historical(rows),
                         "diagnostics": describe(rows), "horizons": outcomes})
    return {
        "pipeline_version": POLICY["pipeline_version"], "source": {field: manifest[field] for field in PROVENANCE},
        "input_hashes": manifest["sha256"], "generated_at": datetime.now(timezone.utc).isoformat(),
        "as_of": as_of.isoformat(), "target": "distinct_postings_mentioning_skill/eligible_postings",
        "checks": checks, "series": analysis,
    }


def track(result):
    import mlflow

    mlflow.set_experiment("CoreNex Phase 3 Forecast")
    with mlflow.start_run(run_name="monthly-skill-forecast") as active:
        mlflow.log_params({"as_of": result["as_of"], "pipeline_version": result["pipeline_version"],
                           **{key: result["source"][key] for key in ("source_id", "source_version", "taxonomy_version",
                                                                    "methodology_version")},
                           **result["input_hashes"]})
        outcomes = [outcome for series in result["series"] for outcome in series["horizons"].values()
                    if outcome["status"] == "available"]
        mlflow.log_metrics({"series": len(result["series"]), "eligible_series_horizons": len(outcomes)})
        for horizon in HORIZONS:
            measured = [item["metrics"]["smape_pct"] for item in outcomes if item["horizon"] == horizon]
            if measured:
                mlflow.log_metric(f"mean_series_smape_h{horizon}", sum(measured) / len(measured))
        return active.info.run_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--as-of", required=True, type=date.fromisoformat)
    parser.add_argument("--model", action="append", choices=[candidate.name for candidate in ADVANCED], default=[])
    parser.add_argument("--output", type=Path, default=DATA / "phase3-local" / "forecast-release.json")
    parser.add_argument("--charts", type=Path, help="Write an HTML exploration when the release has observed shares")
    parser.add_argument("--track", action="store_true")
    args = parser.parse_args()
    result = build(args.bundle, args.as_of, args.model)
    if args.track:
        import os

        if not os.environ.get("MLFLOW_TRACKING_URI"):
            parser.error("--track requires MLFLOW_TRACKING_URI")
        result["mlflow_run_id"] = track(result)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, result)
    if args.charts:
        from .charts import write_exploration

        args.charts.parent.mkdir(parents=True, exist_ok=True)
        if write_exploration(result["series"], args.charts):
            print(args.charts)
        else:
            print("No observed shares available to chart")
    print(args.output)


if __name__ == "__main__":
    main()
