"""Serve a pinned forecast release or a machine-readable readiness result."""

import json
import os
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Query
from pydantic import BaseModel
from corenex.api_policy import NATIVE_TELEMETRY

from .settings import DATA, POLICY

Status = Literal["available", "insufficient_history"]
Horizon = Literal["3", "6", "12"]


class ForecastResponse(BaseModel):
    status: Status
    skill_id: str
    geography: str
    occupation: str
    horizon: int
    reason: str | None = None
    history: list[dict]
    forecast: list[dict]
    coverage: dict
    model: str | None = None
    model_version: str | None = None
    evaluation_metrics: dict | None = None
    end_horizon_interval: list[float] | None = None
    nominal_interval_coverage: float | None = None
    forecast_timestamp: str | None = None
    information_cutoff: str | None = None
    taxonomy_version: str | None = None
    source_version: str | None = None
    units: Literal["fraction_of_eligible_postings"] = "fraction_of_eligible_postings"


def create_app(release=None, readiness=None):
    if readiness is None:
        path = DATA / "phase3-public" / "readiness.json"
        readiness = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if release is None and os.environ.get("CORENEX_FORECAST_RELEASE"):
        release = json.loads(Path(os.environ["CORENEX_FORECAST_RELEASE"]).read_text(encoding="utf-8"))
    indexed = {(row["key"]["skill_id"], row["key"]["geography"], row["key"]["occupation"]): row
               for row in release["series"]} if release else {}
    app = FastAPI(title="CoreNex monthly skill demand forecasting", version="3.0.0", telemetry=NATIVE_TELEMETRY)

    @app.get("/v1/forecasts/readiness")
    def readiness_report():
        return {**readiness, "forecast_release_loaded": release is not None,
                "pipeline_version": POLICY["pipeline_version"], "loaded_series": len(indexed)}

    @app.get("/v1/forecasts", response_model=ForecastResponse)
    def predict(skill_id: Annotated[str, Query(min_length=1, max_length=250)], horizon: Horizon,
                geography: Annotated[str, Query(min_length=1, max_length=50)] = "ALL",
                occupation: Annotated[str, Query(min_length=1, max_length=100)] = "ALL"):
        common = {"skill_id": skill_id, "horizon": int(horizon), "geography": geography, "occupation": occupation}
        found = indexed.get((skill_id, geography, occupation))
        if found is None:
            return ForecastResponse(
                **common, status="insufficient_history",
                reason="No validated calendar-month skill share series for this cohort",
                forecast=[], history=[], coverage={
                    "eligible_calendar_monthly_skill_series": readiness.get("eligible_calendar_monthly_skill_series", 0),
                    "minimum_training_months": POLICY["min_training_months"],
                },
            )
        record = found["horizons"][horizon]
        return ForecastResponse(
            **common, status=record["status"], reason=record.get("reason"),
            history=found["history"], forecast=record.get("forecast", []), coverage=record["coverage"],
            model=record.get("model"), model_version=record.get("model_version"),
            evaluation_metrics=record.get("metrics"), end_horizon_interval=record.get("end_horizon_interval"),
            nominal_interval_coverage=record.get("nominal_interval_coverage"),
            forecast_timestamp=release["generated_at"] if record["status"] == "available" else None,
            information_cutoff=record.get("information_cutoff"),
            taxonomy_version=release["source"]["taxonomy_version"], source_version=release["source"]["source_version"],
        )

    return app


app = create_app()
