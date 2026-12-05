"""Project approved public release fields into portal view models."""

import csv
from collections import Counter
from datetime import date
from functools import lru_cache

from pyarrow import parquet

from corenex.platform.evidence import benchmark, read_json, read_readiness
from corenex.platform.settings import DATA

REGION_NAMES = {
    "IN-DL": "Delhi",
    "IN-GJ": "Gujarat",
    "IN-HR": "Haryana",
    "IN-KA": "Karnataka",
    "IN-KL": "Kerala",
    "IN-MH": "Maharashtra",
    "IN-TN": "Tamil Nadu",
    "IN-TS": "Telangana",
    "IN-UP": "Uttar Pradesh",
    "IN-WB": "West Bengal",
}


def date_label(value):
    if not value:
        return "Unavailable"
    try:
        day = date.fromisoformat(value[:10])
    except (TypeError, ValueError):
        return "Unavailable"
    return f"{day.day} {day:%b %Y}"


def number(value):
    return f"{value:,}" if value is not None else "Unavailable"


@lru_cache(maxsize=4)
def slices(_revision):
    root = DATA / "processed"
    posting_path = root / "lynceus_jobs.parquet"
    esco_path = root / "esco_software_developer.parquet"
    regions, occupations = [], []
    if posting_path.is_file():
        codes = parquet.read_table(posting_path, columns=["region_code"])[
            "region_code"
        ].to_pylist()
        regions = [
            {
                "region": REGION_NAMES.get(code, code or "Unresolved"),
                "code": code,
                "count": count,
                "resolved": bool(code),
            }
            for code, count in Counter(codes).most_common()
        ]
    if esco_path.is_file():
        table = parquet.read_table(
            esco_path, columns=["occupation_id", "occupation_label", "skill_id"]
        )
        counts = {}
        for row in table.to_pylist():
            counts.setdefault(
                (row["occupation_id"], row["occupation_label"]), set()
            ).add(row["skill_id"])
        occupations = [
            {"label": key[1], "skills": len(ids)} for key, ids in sorted(counts.items())
        ]
    return regions, occupations


@lru_cache(maxsize=4)
def snapshot_rows(_revision):
    path = DATA / "phase3-public" / "jobspiq-descriptive.csv"
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [
            {
                "skill": row["skill"],
                "rank": int(row["rank"]),
                "share": float(row["share_of_tech_jobs_pct"]),
                "active": int(row["active_jobs"]),
                "date": row["as_of"],
            }
            for row in csv.DictReader(stream)
        ]


def stamp(path):
    return path.stat().st_mtime_ns if path.is_file() else None


def summary():
    release = read_json(DATA / "processed" / "release.json")
    audit = read_json(DATA / "phase3-public" / "readiness.json")
    snapshots = snapshot_rows(stamp(DATA / "phase3-public" / "jobspiq-descriptive.csv"))
    dates = sorted({row["date"] for row in snapshots}, reverse=True)
    regions, occupations = slices(
        tuple(
            stamp(DATA / "processed" / name)
            for name in ("lynceus_jobs.parquet", "esco_software_developer.parquet")
        )
    )
    latest = sorted(
        (row for row in snapshots if dates and row["date"] == dates[0]),
        key=lambda row: row["rank"],
    )
    observed_listing_stats = audit.get("lynceus", {})
    listings = {
        key: observed_listing_stats.get(key)
        for key in ("rows", "min_posted_date", "max_posted_date")
    }
    assets = release.get("datasets", {})
    approved = [
        {
            "name": item["source"]["source"],
            "asset": name.replace("_", " "),
            "rows": item["rows"],
            "version": item["source"]["version"],
            "licence": item["source"]["licence"],
        }
        for name, item in assets.items()
    ]
    return {
        "dates": dates,
        "latest": latest,
        "snapshots": snapshots,
        "regions": regions,
        "occupations": occupations,
        "listings": listings,
        "linked_skills": audit.get("phase2", {}).get("linked_esco_skills"),
        "readiness": read_readiness(),
        "benchmark": benchmark(),
        "assets": approved,
        "pipeline_version": release.get("pipeline_version"),
    }
