"""Expose bounded, public evidence and control approved model loading."""

import csv
import hashlib
import json
import os
from pathlib import Path

from .settings import DATA, ROOT


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def approved_assets(mode):
    requested = {
        "forecast": os.getenv("CORENEX_FORECAST_RELEASE"),
        "gap": os.getenv("CORENEX_GAP_RELEASE"),
        "curriculum": os.getenv("CORENEX_CURRICULUM_CATALOG"),
    }
    if os.getenv("CORENEX_ENABLE_NLP") == "1":
        if mode == "production" and not os.getenv("CORENEX_SENTENCE_MODEL"):
            raise ValueError(
                "Production NLP needs an approved local embedding snapshot"
            )
        index = Path(os.getenv("CORENEX_TAXONOMY", str(DATA / "phase2-taxonomy")))
        requested["taxonomy"] = index
        if os.getenv("CORENEX_SENTENCE_MODEL"):
            requested["embedding"] = os.environ["CORENEX_SENTENCE_MODEL"]
        if os.getenv("CORENEX_EXTRACTOR", "bert") == "bert":
            requested["nlp"] = os.getenv(
                "CORENEX_BERT_PATH", str(DATA / "phase2-local" / "bert")
            )
    if mode != "production":
        return {}
    active = {key: Path(path) for key, path in requested.items() if path}
    if not active:
        return {}
    manifest = read_json(Path(os.environ["CORENEX_APPROVAL_MANIFEST"]))
    for key, path in active.items():
        entry = manifest.get(key, {})
        if (
            entry.get("stage") != "approved"
            or not entry.get("review_ref")
            or entry.get("sha256") != artifact_hash(path)
        ):
            raise ValueError(f"Approval or artifact hash missing for {key}")
    return {
        key: {"stage": "approved", "review_ref": manifest[key]["review_ref"]}
        for key in active
    }


def artifact_hash(path):
    if path.is_file():
        with path.open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").hexdigest()
    if not path.is_dir():
        raise ValueError("Approved artifact is missing")
    files = sorted(item for item in path.rglob("*") if item.is_file())
    if not files:
        raise ValueError("Approved artifact directory is empty")
    payload = {item.relative_to(path).as_posix(): artifact_hash(item) for item in files}
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def benchmark():
    evaluation = read_json(
        ROOT / "reports" / "phase2" / "skillspan-confidence-followup.json"
    )
    filtered = evaluation.get("test", {}).get("filtered", {})
    return {
        "source": "Held-out English SkillSpan; confidence thresholds chosen on validation",
        "scope": "English job-description skill span extraction",
        "metrics": {
            key: filtered[key]
            for key in ("precision", "recall", "f1")
            if key in filtered
        },
        "checkpoint_sha256": evaluation.get("checkpoint_sha256"),
    }


def warehouse_quality():
    records = read_json(DATA / "processed" / "quality.json")
    return [
        {
            "asset": name,
            "rows": item.get("rows"),
            "duplicate_rows": item.get("duplicate_rows"),
            "missing_fields": {
                field: count
                for field, count in item.get("missing_count", {}).items()
                if count
            },
        }
        for name, item in sorted(records.items())
        if isinstance(item, dict) and "rows" in item
    ]


def snapshots():
    path = DATA / "phase3-public" / "jobspiq-descriptive.csv"
    rows = []
    if path.is_file():
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                if int(row["rank"]) <= 10:
                    rows.append(
                        {
                            "date": row["as_of"],
                            "skill": row["skill"],
                            "share_pct": float(row["share_of_tech_jobs_pct"]),
                        }
                    )
    return {
        "source": "Jobspiq, CC BY 4.0",
        "unit": "Percent of active postings in a trailing 30-day snapshot",
        "evidence": "https://jobspiq.in/data",
        "items": rows,
    }


def read_readiness():
    demand = read_json(DATA / "phase3-public" / "readiness.json")
    supply = read_json(DATA / "phase4-public" / "readiness.json")
    return {
        "forecast_status": demand.get("status", "audit_missing"),
        "eligible_series_in_audit": demand.get(
            "eligible_calendar_monthly_skill_series"
        ),
        "supply_status": supply.get("status", "audit_missing"),
        "audit_as_of": supply.get("as_of"),
        "curriculum": supply.get("curriculum", {}),
        "source_quality": {
            "jobspiq_counts": demand.get("jobspiq", {}).get("counts_by_date", {}),
            "lynceus_counts": {
                key: value
                for key, value in demand.get("lynceus", {}).items()
                if key in {"rows", "dates_present", "known_city_rows"}
            },
        },
    }
