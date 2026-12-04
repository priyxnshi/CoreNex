"""Build a versioned gap release from rights-reviewed aggregate inputs."""

import argparse
import hashlib
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import Field, HttpUrl

from corenex.forecasting.demand import HORIZONS
from corenex.ingestion.acquisition import write_json
from .estimate import Calibration, Code, Contract, SupplyInput, compare, estimate_demand, estimate_supply
from .settings import LOCAL, POLICY

TARGET = "distinct_postings_mentioning_skill/eligible_postings"
AGGREGATES = {"supply.jsonl": SupplyInput, "calibration.jsonl": Calibration}


class Manifest(Contract):
    release_version: Code
    scope: Literal["india_it_aggregate_evidence"]
    aggregate_only: Literal[True]
    analysis_approved: Literal[True]
    rights_ref: str = Field(min_length=1, max_length=500)
    hashes: dict[str, str]


class Resource(Contract):
    title: str = Field(min_length=1, max_length=200)
    url: HttpUrl
    verified_on: date


class Guidance(Contract):
    label: str = Field(min_length=1, max_length=200)
    why_it_matters: str = Field(min_length=1, max_length=500)
    prerequisites: list[Code] = Field(default_factory=list, max_length=10)
    resources: list[Resource] = Field(default_factory=list, max_length=10)
    evidence: list[str] = Field(min_length=1)


def verified_content(path, checksum):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError(f"checksum mismatch for {path.name}")
    return raw.decode("utf-8-sig")


def load_inputs(root):
    manifest = Manifest.model_validate_json((root / "manifest.json").read_bytes())
    data = {}
    optional = {"forecast.json", "guidance.json"}
    if not set(AGGREGATES) <= manifest.hashes.keys() or manifest.hashes.keys() - (set(AGGREGATES) | optional):
        raise ValueError("provide the named aggregate evidence files and hashes")
    for filename, model in AGGREGATES.items():
        raw = verified_content(root / filename, manifest.hashes[filename])
        rows = {}
        for line in raw.splitlines():
            if line.strip():
                item = model.model_validate_json(line)
                key = (*item.identity(), item.skill_id)
                if key in rows:
                    raise ValueError(f"duplicate cohort-skill row in {filename}")
                rows[key] = item
        data[filename] = rows
    for name in manifest.hashes.keys() & optional:
        data[name] = json.loads(verified_content(root / name, manifest.hashes[name]))
    return manifest, data


def build(root, as_of, horizon):
    if horizon not in HORIZONS:
        raise ValueError("horizon must be 3, 6 or 12 months")
    manifest, data = load_inputs(root)
    forecast = data.get("forecast.json")
    if forecast is not None and (forecast.get("target") != TARGET or
                                 not forecast.get("pipeline_version", "").startswith("phase3-monthly-")):
        raise ValueError("expected a CoreNex Phase 3 monthly forecast release")
    indexed = {}
    for row in forecast["series"] if forecast else ():
        key = row["key"]
        identity = key["geography"], key["occupation"], key["skill_id"]
        if identity in indexed:
            raise ValueError("duplicate series in forecast release")
        indexed[identity] = row
    supply_rows = data["supply.jsonl"]
    calibration_rows = data["calibration.jsonl"]
    rows = []
    for key in sorted(supply_rows.keys() | calibration_rows.keys()):
        geography, occupation, month, taxonomy, population, crosswalk, skill = key
        supply = (estimate_supply(supply_rows[key], as_of) if key in supply_rows else
                  {"status": "insufficient_evidence", "reason": "No reviewed assessed entrant flow"})
        demand = estimate_demand(calibration_rows.get(key), forecast, indexed.get((geography, occupation, skill)),
                                 horizon, as_of, key[:-1])
        rows.append({"skill_id": skill, "geography": geography, "occupation": occupation, "month": month.isoformat(),
                     "taxonomy_version": taxonomy, "population": population, "crosswalk_version": crosswalk,
                     "horizon": horizon, "supply": supply, "demand": demand, "gap": compare(demand, supply)})
    catalog = {}
    for taxonomy, entries in data.get("guidance.json", {}).items():
        for skill, raw in entries.items():
            entry = Guidance.model_validate(raw)
            if skill in entry.prerequisites or len(set(entry.prerequisites)) != len(entry.prerequisites):
                raise ValueError("prerequisites must be distinct and exclude the recommended skill")
            entry.resources = [item for item in entry.resources if item.verified_on <= as_of and item.url.scheme == "https"]
            catalog.setdefault(taxonomy, {})[skill] = entry.model_dump(mode="json")
    return {"pipeline_version": POLICY["version"], "release_version": manifest.release_version,
            "as_of": as_of.isoformat(), "horizon": horizon, "generated_at": datetime.now(timezone.utc).isoformat(),
            "input_hashes": manifest.hashes, "rights_ref": manifest.rights_ref,
            "policy": POLICY, "rows": rows, "catalog": catalog}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--horizon", type=int, choices=HORIZONS, required=True)
    args = parser.parse_args()
    result = build(args.bundle, args.as_of, args.horizon)
    LOCAL.mkdir(parents=True, exist_ok=True)
    output = LOCAL / "gap-release.json"
    write_json(output, result)
    print(output)


if __name__ == "__main__":
    main()
