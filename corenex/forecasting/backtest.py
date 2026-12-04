"""Rolling origins, separate selection and evaluation, and honest availability."""

from dataclasses import dataclass
from datetime import date
from math import ceil, isfinite

from .demand import HORIZONS, Observation, calendar, shift
from .metrics import score
from .models import BASELINES
from .settings import POLICY


@dataclass
class Origin:
    rows: list[Observation]
    cutoff: date
    target: Observation

    @property
    def month(self):
        return self.rows[-1].month


def prefix(rows, index, cutoff):
    usable = []
    for position in range(index, -1, -1):
        item = rows[position]
        if item.share is None or item.available_on > cutoff:
            break
        usable.append(item)
    return usable[::-1]


def origins(rows, horizon, as_of, policy):
    result = []
    for index in range(len(rows) - horizon):
        end, target = rows[index], rows[index + horizon]
        if end.available_on is None or target.share is None or target.available_on > as_of:
            continue
        # A late origin release cannot forecast a target month that has closed.
        if end.available_on >= shift(end.month, 2) or end.available_on >= target.available_on:
            continue
        window = prefix(rows, index, end.available_on)
        if (len(window) >= policy["min_training_months"]
                and sum(item.mentions > 0 for item in window) >= policy["minimum_positive_months"]):
            result.append(Origin(window, end.available_on, target))
    return result


def checked_forecast(candidate, history, horizon):
    months = [row.month for row in history]
    values = [row.share for row in history]
    future = [shift(months[-1], step) for step in range(1, horizon + 1)]
    result = candidate.predict(months, values, future)
    if len(result.values) != horizon or any(not isfinite(number) or not 0 <= number <= 1
                                           for number in result.values):
        raise ValueError(f"{candidate.name} did not produce valid share forecasts")
    return future, result


def interval_radius(errors, coverage, minimum):
    if len(errors) < minimum:
        return None
    ordered = sorted(abs(error) for error in errors)
    rank = ceil((len(ordered) + 1) * coverage)
    return ordered[rank - 1] if rank <= len(ordered) else None


def run(rows, horizon, as_of, candidates=BASELINES, policy=POLICY):
    if horizon not in HORIZONS:
        raise ValueError("horizon must be 3, 6, or 12 months")
    data = calendar(rows)
    valid = [row for row in data if row.share is not None and row.available_on <= as_of]
    coverage = {"complete_available_months": len(valid), "total_calendar_months": len(data),
                "partial_months": sum(row.coverage == "partial" for row in data),
                "missing_months": sum(row.coverage == "missing" for row in data),
                "last_available_month": valid[-1].month.isoformat() if valid else None}
    reason = "No comparable series with enough observed months and separated temporal origins"
    eligible = origins(data, horizon, as_of, policy)
    report_count = policy["report_origins"]
    test = eligible[-report_count:]
    select = [origin for origin in eligible[:-report_count]
              if test and origin.target.available_on <= test[0].cutoff]
    unavailable = {"status": "insufficient_history", "reason": reason,
                   "coverage": coverage, "selection_origins": len(select), "evaluation_origins": len(test)}
    if not valid or len(test) < report_count or len(select) < policy["selection_origins"]:
        return unavailable
    index = data.index(valid[-1])
    current = prefix(data, index, as_of)
    if (len(current) < policy["min_training_months"] or as_of >= shift(current[-1].month, 2)
            or sum(item.mentions > 0 for item in current) < policy["minimum_positive_months"]):
        return dict(unavailable, reason="Latest compatible complete history is too short, sparse or stale")
    minimum = min([len(current), *(len(origin.rows) for origin in select + test)])
    comparison = {}
    active = [candidate for candidate in candidates if candidate.minimum_months <= minimum]
    if not active:
        return unavailable
    for candidate in active:
        comparison[candidate.name] = {}
        for label, windows in (("selection", select), ("evaluation", test)):
            pairs = []
            for origin in windows:
                _, curve = checked_forecast(candidate, origin.rows, horizon)
                pairs.append({"origin_month": origin.month.isoformat(), "information_cutoff": origin.cutoff.isoformat(),
                              "target_month": origin.target.month.isoformat(),
                              "actual": origin.target.share, "forecast": curve.values[-1]})
            comparison[candidate.name][label] = {
                "metrics": score((item["actual"] for item in pairs), (item["forecast"] for item in pairs)),
                "pairs": pairs,
            }
    selected = min(active, key=lambda candidate: comparison[candidate.name]["selection"]["metrics"]["mae"])
    dates, final = checked_forecast(selected, current, horizon)
    errors = [pair["actual"] - pair["forecast"] for pair in comparison[selected.name]["selection"]["pairs"]]
    radius = interval_radius(errors, policy["interval_coverage"], policy["minimum_interval_residuals"])
    # This radius is calibrated at the requested horizon only.
    interval = ([max(0.0, final.values[-1] - radius), min(1.0, final.values[-1] + radius)]
                if radius is not None else None)
    outcomes = comparison[selected.name]["evaluation"]
    return {
        "status": "available", "horizon": horizon, "model": selected.name, "coverage": coverage,
        "origin_month": current[-1].month.isoformat(), "information_cutoff": as_of.isoformat(),
        "forecast": [{"month": month.isoformat(), "share": value}
                     for month, value in zip(dates, final.values, strict=True)],
        "end_horizon_interval": interval, "nominal_interval_coverage": policy["interval_coverage"] if interval else None,
        "evaluation_interval_coverage": (sum(abs(pair["actual"] - pair["forecast"]) <= radius
                                             for pair in outcomes["pairs"]) / len(outcomes["pairs"])
                                         if radius is not None else None),
        "metrics": outcomes["metrics"], "comparison": comparison, "explanation": final.explanation,
        "ineligible_models": [candidate.name for candidate in candidates if candidate not in active],
        "model_artifact": final.artifact,
    }
