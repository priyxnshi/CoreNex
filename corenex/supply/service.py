"""Read-only Phase 4 aggregate endpoints. Learner and review files stay offline."""

import json
import os
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import Field, HttpUrl, TypeAdapter, model_validator
from corenex.api_policy import NATIVE_TELEMETRY

from .estimate import Code, Contract
from .recommend import emerging, ranked, recommendation
from .settings import POLICY, PUBLIC

Selector = Annotated[str, Query(min_length=1, max_length=300, pattern=r"^\S+$")]
Limit = Annotated[int, Query(ge=1, le=100)]
Horizon = Literal["3", "6", "12"]


class ReviewedSkill(Contract):
    skill_id: Code
    label: str = Field(min_length=1, max_length=200)


class ReviewedCurriculum(Contract):
    institution: str = Field(min_length=1, max_length=200)
    academic_year: str = Field(pattern=r"^\d{4}-\d{2}$")
    curriculum_version: Code
    taxonomy_version: Code
    reviewed_complete_curriculum: Literal[True]
    geography: Code
    occupation: Code
    valid_from: date
    valid_through: date
    skills: list[ReviewedSkill]
    evidence: list[HttpUrl] = Field(min_length=1)

    @model_validator(mode="after")
    def periods(self):
        if self.valid_from > self.valid_through:
            raise ValueError("invalid curriculum review period")
        return self


def read(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def create_app(release=None, readiness=None, curriculum=None):
    if release is None and os.environ.get("CORENEX_GAP_RELEASE"):
        release = json.loads(Path(os.environ["CORENEX_GAP_RELEASE"]).read_text(encoding="utf-8"))
        if release.get("pipeline_version") != POLICY["version"]:
            raise ValueError("incompatible aggregate gap release")
    release = release or {}
    readiness = read(PUBLIC / "readiness.json", {}) if readiness is None else readiness
    curriculum = read(PUBLIC / "curriculum-coverage.json", []) if curriculum is None else curriculum
    curricula = {(row["institution"], row["academic_year"]): row for row in curriculum}
    if os.environ.get("CORENEX_CURRICULUM_CATALOG"):
        catalog = Path(os.environ["CORENEX_CURRICULUM_CATALOG"])
        reviewed = TypeAdapter(list[ReviewedCurriculum]).validate_json(catalog.read_bytes())
        keys = [(row.institution, row.academic_year) for row in reviewed]
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate reviewed institution and year")
        curricula.update({key: row.model_dump(mode="json") for key, row in zip(keys, reviewed, strict=True)})
    app = FastAPI(title="CoreNex skill supply and gaps", version="4.0.0", telemetry=NATIVE_TELEMETRY)

    def selection(geo, occ, month, horizon, taxonomy, crosswalk):
        if month.day != 1:
            raise HTTPException(422, "month must be the first day of a calendar month")
        return [row for row in release.get("rows", [])
                if (row["geography"], row["occupation"], row["month"], row["horizon"], row["taxonomy_version"],
                    row["crosswalk_version"]) == (geo, occ, month.isoformat(), int(horizon), taxonomy, crosswalk)]

    def response(items, *, single=False, empty="No eligible evidence for this cohort and period"):
        return {"status": (items[0].get("status", "available") if single and items else
                           "available" if items else "insufficient_evidence"),
                "reason": (items[0].get("reason") if single and items else None) if items else empty,
                "pipeline_version": POLICY["version"], "as_of": release.get("as_of"),
                "generated_at": release.get("generated_at"), "release_version": release.get("release_version"),
                "items": items}

    @app.get("/v1/supply/readiness")
    def current_readiness():
        rows = release.get("rows", [])
        return {**readiness, "pipeline_version": POLICY["version"], "release_version": release.get("release_version"),
                "loaded_supply_estimates": sum(row["supply"]["status"] == "available" for row in rows),
                "loaded_skill_gaps": sum(row["gap"]["status"] == "available" for row in rows)}

    @app.get("/v1/supply/estimates")
    def supply(skill_id: Selector, geography: Selector, occupation: Selector, month: date, horizon: Horizon,
               taxonomy: Selector, crosswalk: Selector):
        rows = selection(geography, occupation, month, horizon, taxonomy, crosswalk)
        return response([{**row["supply"], "skill_id": row["skill_id"], "geography": row["geography"],
                          "occupation": row["occupation"], "month": row["month"], "taxonomy_version": row["taxonomy_version"]}
                         for row in rows if row["skill_id"] == skill_id], single=True)

    @app.get("/v1/gaps")
    def gap(skill_id: Selector, geography: Selector, occupation: Selector, month: date, horizon: Horizon,
            taxonomy: Selector, crosswalk: Selector):
        rows = selection(geography, occupation, month, horizon, taxonomy, crosswalk)
        return response([{**row, "status": row["gap"]["status"], "reason": row["gap"].get("reason")}
                         for row in rows if row["skill_id"] == skill_id], single=True)

    @app.get("/v1/gaps/rankings/{direction}")
    def rankings(direction: Literal["shortage", "surplus", "balanced"], geography: Selector, occupation: Selector,
                 month: date, horizon: Horizon, taxonomy: Selector, crosswalk: Selector, limit: Limit = 25):
        return response(ranked(selection(geography, occupation, month, horizon, taxonomy, crosswalk), direction)[:limit])

    @app.get("/v1/gaps/emerging")
    def emerging_skills(geography: Selector, occupation: Selector, month: date, horizon: Horizon,
                        taxonomy: Selector, crosswalk: Selector, limit: Limit = 25):
        return response(emerging(selection(geography, occupation, month, horizon, taxonomy, crosswalk))[:limit])

    @app.get("/v1/gaps/signals/{signal}")
    def signals(signal: Literal["highest_demand", "growing", "declining", "uncertain", "insufficient"],
                geography: Selector, occupation: Selector, month: date, horizon: Horizon,
                taxonomy: Selector, crosswalk: Selector, limit: Limit = 25):
        rows = selection(geography, occupation, month, horizon, taxonomy, crosswalk)
        if signal == "uncertain":
            items = [row for row in rows if row["gap"].get("classification") == "uncertain"]
        elif signal == "insufficient":
            items = [row for row in rows if row["gap"]["status"] != "available"]
        else:
            demand = [row for row in rows if row["demand"]["status"] == "available"]
            if signal == "highest_demand":
                items = sorted(demand, key=lambda row: (-row["demand"]["point"], row["skill_id"]))
            else:
                sign = 1 if signal == "growing" else -1
                items = sorted((row for row in demand if row["demand"]["growth_share_points"] * sign > 0),
                               key=lambda row: (-sign * row["demand"]["growth_share_points"], row["skill_id"]))
        return response(items[:limit])

    def recommendations(audience, cohort_rows, taxonomy, limit, programme=None):
        catalog = release.get("catalog", {}).get(taxonomy, {})
        candidates = ranked(cohort_rows, "shortage")
        cards = [card for row in candidates if (card := recommendation(row, audience, catalog, programme)) is not None]
        return response(cards[:limit])

    @app.get("/v1/recommendations/students")
    def students(geography: Selector, occupation: Selector, month: date, horizon: Horizon,
                 taxonomy: Selector, crosswalk: Selector, limit: Limit = 25):
        return recommendations("student", selection(geography, occupation, month, horizon, taxonomy, crosswalk), taxonomy, limit)

    @app.get("/v1/curricula/institutions")
    def institutions(institution: Annotated[str, Query(min_length=1, max_length=200)], academic_year: str):
        entry = curricula.get((institution, academic_year))
        return response([entry] if entry else [], empty="No published curriculum coverage for this institution and academic year")

    @app.get("/v1/recommendations/institutions")
    def institution_recommendations(institution: Annotated[str, Query(min_length=1, max_length=200)], academic_year: str,
                                    geography: Selector, occupation: Selector, month: date, horizon: Horizon,
                                    taxonomy: Selector, crosswalk: Selector, limit: Limit = 25):
        entry = curricula.get((institution, academic_year))
        if (not entry or entry["taxonomy_version"] != taxonomy or not entry.get("reviewed_complete_curriculum")
                or entry.get("geography") != geography or entry.get("occupation") != occupation
                or not entry.get("valid_from", "9999") <= month.isoformat() <= entry.get("valid_through", "")):
            return response([], empty="No matching complete curriculum review applies to this cohort and month")
        programme = {**entry, "skills": [item["skill_id"] for item in entry["skills"]]}
        return recommendations("institution", selection(geography, occupation, month, horizon, taxonomy, crosswalk),
                               taxonomy, limit, programme)

    @app.get("/v1/policy/regions")
    def regions(geography: Selector, occupation: Selector, month: date, horizon: Horizon,
                taxonomy: Selector, crosswalk: Selector, limit: Limit = 25):
        return recommendations("policy", selection(geography, occupation, month, horizon, taxonomy, crosswalk), taxonomy, limit)

    return app


app = create_app()
