"""Estimate comparable monthly entry-level seats and qualified available entrants."""

from datetime import date
from math import isfinite, sqrt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from .settings import POLICY

UNIT = "entry_level_person_equivalent_monthly_flow"
Population = Literal["entry_level_new_entrants"]
Code = Annotated[str, Field(min_length=1, max_length=300, pattern=r"^\S+$")]
Count = Annotated[StrictInt, Field(ge=0)]
Nonnegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, hide_input_in_errors=True)


class Band(Contract):
    low: Nonnegative
    point: Nonnegative
    high: Nonnegative

    @field_validator("low", "point", "high", mode="before")
    @classmethod
    def real_number(cls, value):
        if isinstance(value, bool) or not isinstance(value, (float, int)):
            raise ValueError("sensitivity bounds must be numbers")
        return value

    @model_validator(mode="after")
    def ordered(self):
        if not self.low <= self.point <= self.high:
            raise ValueError("low, point and high must be ordered")
        return self


class Cohort(Contract):
    geography: Code
    occupation: Code
    month: date
    taxonomy_version: Code
    population: Population
    crosswalk_version: Code

    @model_validator(mode="after")
    def calendar_month(self):
        if self.month.day != 1:
            raise ValueError("use the first day of the calendar month")
        return self

    def identity(self):
        return (self.geography, self.occupation, self.month, self.taxonomy_version,
                self.population, self.crosswalk_version)


class SupplyStratum(Contract):
    id: Code
    available_people: Band
    assessed: Count
    passed: Count

    @model_validator(mode="after")
    def valid_assessment(self):
        if self.passed > self.assessed:
            raise ValueError("passes cannot exceed assessments")
        return self


class SupplyInput(Cohort):
    skill_id: Code
    source_version: Code
    evidence_ref: str = Field(min_length=1, max_length=500)
    available_on: date
    assessment_end: date
    method: Literal["representative_assessment_of_available_entrants"]
    cohort_complete: Literal[True]
    deduplicated: Literal[True]
    strata: list[SupplyStratum] = Field(min_length=1)

    @model_validator(mode="after")
    def valid_release(self):
        ids = [row.id for row in self.strata]
        if self.assessment_end > self.available_on or len(ids) != len(set(ids)):
            raise ValueError("assessment date or strata are inconsistent")
        return self


class Calibration(Cohort):
    skill_id: Code
    source_version: Code
    posting_source_version: Code
    evidence_ref: str = Field(min_length=1, max_length=500)
    available_on: date
    observed_through: date
    estimated_eligible_postings: Band
    entrant_seats_per_matching_posting: Band
    audited_matching_postings: Count
    method: Literal["audited_entry_level_seats_per_skill_matching_posting"]

    @model_validator(mode="after")
    def valid_release(self):
        if self.observed_through > self.available_on:
            raise ValueError("calibration precedes the completion of its observation period")
        return self


def wilson(successes, count):
    p = successes / count
    z = POLICY["wilson_z"]
    denominator = 1 + z**2 / count
    middle = (p + z**2 / (2 * count)) / denominator
    radius = z * sqrt(p * (1 - p) / count + z**2 / (4 * count**2)) / denominator
    return max(0.0, middle - radius), min(1.0, middle + radius)


def estimate_supply(row, as_of):
    if row.available_on > as_of:
        return {"status": "insufficient_evidence", "reason": "Supply inputs were unavailable at the cutoff"}
    if any(item.assessed < POLICY["minimum_stratum_assessed"] for item in row.strata):
        return {"status": "insufficient_evidence", "reason": "An assessment stratum is below minimum support"}
    prevalence = [item.passed / item.assessed for item in row.strata]
    bounds = [wilson(item.passed, item.assessed) for item in row.strata]
    point = sum(item.available_people.point * rate for item, rate in zip(row.strata, prevalence, strict=True))
    low = sum(item.available_people.low * bound[0] for item, bound in zip(row.strata, bounds, strict=True))
    high = sum(item.available_people.high * bound[1] for item, bound in zip(row.strata, bounds, strict=True))
    pooled_rate = sum(item.passed for item in row.strata) / sum(item.assessed for item in row.strata)
    pooled = pooled_rate * sum(item.available_people.point for item in row.strata)
    if not all(isfinite(value) for value in (low, point, high, pooled)):
        raise ValueError("non-finite estimated supply")
    return {"status": "available", "unit": UNIT, "point": point, "low": min(low, point, pooled),
            "high": max(high, point, pooled), "alternative_pooled": pooled, "version": row.source_version,
            "available_on": row.available_on.isoformat(), "evidence": [row.evidence_ref],
            "method": row.method, "assessment_end": row.assessment_end.isoformat()}


def estimate_demand(calibration, forecast, skill_series, horizon, as_of, identity):
    unavailable = {"status": "insufficient_evidence"}
    if calibration is None:
        return {**unavailable, "reason": "No compatible posting volume and entry-level seat calibration"}
    if (calibration.identity() != identity or calibration.available_on > as_of
            or calibration.audited_matching_postings < POLICY["minimum_calibration_postings"]):
        return {**unavailable, "reason": "Calibration is incompatible, unavailable at cutoff or below minimum support"}
    if forecast is None or skill_series is None:
        return {**unavailable, "reason": "No eligible Phase 3 forecast for this skill and cohort"}
    source = forecast["source"]
    if (date.fromisoformat(forecast["as_of"]) != as_of or source["taxonomy_version"] != calibration.taxonomy_version
            or source["source_version"] != calibration.posting_source_version):
        return {**unavailable, "reason": "Forecast source, taxonomy or forecast vintage does not match calibration"}
    result = skill_series["horizons"].get(str(horizon), {})
    if result.get("status") != "available" or not result.get("model_version"):
        return {**unavailable, "reason": "Phase 3 does not have an evaluated forecast at this horizon"}
    history = [item for item in skill_series["history"] if item["share"] is not None
               and item["available_on"] and date.fromisoformat(item["available_on"]) <= as_of]
    if sum(item["mentions"] > 0 for item in history) < POLICY["minimum_demand_skill_months"]:
        return {**unavailable, "reason": "The forecast skill history has too few supported months"}
    curve = result["forecast"]
    if len(curve) != horizon or date.fromisoformat(curve[-1]["month"]) != calibration.month:
        return {**unavailable, "reason": "Forecast and supply must cover the same end-horizon calendar month"}
    share = curve[-1]["share"]
    interval = result.get("end_horizon_interval")
    if interval is None:
        return {**unavailable, "reason": "The forecast does not have an end-horizon uncertainty interval"}
    low, high = interval
    if not 0 <= low <= share <= high <= 1:
        raise ValueError("Phase 3 forecast share or bounds are inconsistent")
    posting = calibration.estimated_eligible_postings
    seats = calibration.entrant_seats_per_matching_posting
    flow = Band(low=low * posting.low * seats.low, point=share * posting.point * seats.point,
                high=high * posting.high * seats.high)
    source_ref = source.get("rights_ref") or source["source_id"]
    return {"status": "available", "unit": UNIT, **flow.model_dump(),
            "forecast_share": share, "growth_share_points": 100 * (share - history[-1]["share"]),
            "model": result["model"], "version": result["model_version"], "source_version": source["source_version"],
            "calibration_version": calibration.source_version, "method": calibration.method,
            "evidence": [source_ref, calibration.evidence_ref],
            "emerging": skill_series.get("diagnostics", {}).get("emerging", False)}


def sgi(demand, supply, demand_unit=UNIT, supply_unit=UNIT):
    if demand_unit != UNIT or supply_unit != UNIT:
        raise ValueError("SGI requires comparable monthly entry-level person-equivalent flows")
    for value in (demand, supply):
        if value is not None and (isinstance(value, bool) or not isfinite(value) or value < 0):
            raise ValueError("SGI inputs must be finite and nonnegative")
    if demand is None or supply is None or demand == supply == 0:
        return None
    scale = max(demand, supply)
    d, s = demand / scale, supply / scale
    return (d - s) / (d + s)


def compare(demand, supply):
    if demand["status"] != "available" or supply["status"] != "available":
        return {"status": "insufficient_evidence", "sgi": None, "confidence": "insufficient",
                "reason": "Both aligned flows and their uncertainty inputs are required"}
    args = demand["unit"], supply["unit"]
    point = sgi(demand["point"], supply["point"], *args)
    if point is None:
        return {"status": "undefined", "sgi": None, "confidence": "insufficient", "reason": "Both point estimates are zero"}
    low = sgi(demand["low"], supply["high"], *args)
    high = sgi(demand["high"], supply["low"], *args)
    alternative = sgi(demand["point"], supply["alternative_pooled"], *args)
    bound = POLICY["material_sgi"]
    if low is not None and high is not None and low > bound:
        direction = "shortage"
    elif low is not None and high is not None and high < -bound:
        direction = "surplus"
    elif low is not None and high is not None and -bound <= low <= high <= bound:
        direction = "balanced"
    else:
        direction = "uncertain"
    return {"status": "available", "sgi": point, "sensitivity": {"low": low, "high": high, "pooled_sgi": alternative},
            "classification": direction, "confidence": "scenario_stable" if direction != "uncertain" else "scenario_sensitive",
            "unit": UNIT}
