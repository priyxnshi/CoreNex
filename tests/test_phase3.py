import hashlib
import json
from datetime import date

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("pandas")

from fastapi.testclient import TestClient

from corenex.forecasting.backtest import interval_radius, run
from corenex.forecasting.demand import ALL, Key, Observation, aggregate, shift
from corenex.forecasting.diagnostics import describe
from corenex.forecasting.features import row, supervised
from corenex.forecasting.metrics import score
from corenex.forecasting.models import ADVANCED, BASELINES, seasonal
from corenex.forecasting.pipeline import build
from corenex.forecasting.service import create_app


def fixture_series(count):
    """Deterministic synthetic fixture for mechanics, never market evidence."""
    start = date(2018, 1, 1)
    return [Observation(shift(start, index), shift(start, index + 1), "complete",
                        10 + index % 12 + index // 12, 100) for index in range(count)]


def test_deduplication_scoped_denominators_and_unknown_months():
    jan = date(2024, 1, 1)
    postings = [
        {"posting_id": "a", "posted_date": jan, "geography": "IN-KA", "occupation": "developer", "scanned": True},
        {"posting_id": "b", "posted_date": jan, "geography": "IN-TN", "occupation": "developer", "scanned": True},
        {"posting_id": "c", "posted_date": jan, "geography": "IN-KA", "occupation": "analyst", "scanned": False},
        {"posting_id": "d", "posted_date": None, "geography": "IN-TN", "occupation": None, "scanned": True},
    ]
    mentions = [{"posting_id": "a", "skill_id": "skill", "mapping_status": "matched"}] * 2
    coverage = [{
        "month": jan, "available_on": shift(jan), "coverage": "complete", "geography": g, "occupation": o,
    } for g, o in [(ALL, ALL), (ALL, "developer"), ("IN-KA", "developer"), ("IN-TN", "developer")]]
    coverage += [dict(coverage[1], month=shift(jan, 2), available_on=shift(jan, 3))]
    data, quality = aggregate([*postings, postings[0]], mentions, coverage, ["skill"])
    assert data[Key("skill", ALL, ALL)][0].coverage == "partial"
    assert data[Key("skill", ALL, "developer")][0].share == .5
    assert data[Key("skill", "IN-KA", "developer")][0].share == 1
    assert data[Key("skill", "IN-TN", "developer")][0].share == 0
    assert data[Key("skill", ALL, "developer")][1].coverage == "missing"
    assert data[Key("skill", ALL, "developer")][2].share is None
    assert quality["duplicates_removed"] == quality["undated_postings"] == 1
    with pytest.raises(ValueError, match="duplicate coverage"):
        aggregate(postings, mentions, [coverage[0], coverage[0]], ["skill"])


def test_counts_require_release_after_month_and_complete_bounded_values():
    jan = date(2024, 1, 1)
    with pytest.raises(ValueError, match="post-close"):
        Observation(jan, jan, "complete", 0, 0)
    with pytest.raises(ValueError, match="valid counts"):
        Observation(jan, shift(jan), "complete", 2, 1)
    with pytest.raises(ValueError, match="incomplete"):
        Observation(jan, shift(jan), "partial", 0, 1)


def test_shifted_features_do_not_see_target_values_or_future():
    dates = [item.month for item in fixture_series(18)]
    values = list(range(18))
    features, target = supervised(dates, values)
    assert features[0] == row(values[:12], dates[12])
    assert features[0][:5] == [11, 10, 9, 6, 0]
    assert target[0] == 12
    edited = [*values[:12], 1000, *values[13:]]
    assert supervised(dates, edited)[0][0] == features[0]
    assert supervised(dates, edited)[0][1] != features[1]


@pytest.mark.parametrize("horizon", [3, 6, 12])
def test_rolling_selection_and_report_have_separate_released_outcomes(horizon):
    data = fixture_series(67)
    result = run(data, horizon, data[-1].available_on, BASELINES)
    assert result["status"] == "available"
    groups = list(result["comparison"].values())
    selection = groups[0]["selection"]["pairs"]
    test = groups[0]["evaluation"]["pairs"]
    latest_selection_release = max(shift(date.fromisoformat(pair["target_month"])) for pair in selection)
    earliest_evaluation_cutoff = min(date.fromisoformat(pair["information_cutoff"]) for pair in test)
    assert latest_selection_release <= earliest_evaluation_cutoff
    for same in groups[1:]:
        evaluated_months = [pair["target_month"] for pair in same["evaluation"]["pairs"]]
        assert evaluated_months == [pair["target_month"] for pair in test]
    assert len(result["forecast"]) == horizon
    assert result["forecast"][-1]["month"] == shift(data[-1].month, horizon).isoformat()
    assert len(test) == 3


def test_delayed_releases_are_not_joined_into_an_earlier_prefix():
    rows = fixture_series(70)
    later = rows[-4]
    rows[-4] = Observation(later.month, shift(later.month, 10), "complete", later.mentions, later.eligible)
    result = run(rows, 3, rows[-1].available_on)
    assert result["status"] == "insufficient_history"
    assert "stale" in result["reason"]


def test_short_and_stale_series_do_not_forecast():
    short = fixture_series(12)
    assert run(short, 3, short[-1].available_on)["status"] == "insufficient_history"
    long = fixture_series(65)
    assert run(long, 12, shift(long[-1].month, 3))["status"] == "insufficient_history"
    assert seasonal([], [x / 12 for x in range(12)], [None] * 13).values[-1] == 0


def test_zero_safe_metrics_and_insufficient_interval_residuals():
    zero = score([0, 0], [0, 0.1])
    assert zero["mape_pct"] is zero["wape_pct"] is None
    assert zero["smape_pct"] == 100
    assert zero["bias"] == .05
    assert interval_radius([.1] * 4, .8, 10) is None
    assert interval_radius([.1] * 12, .8, 10) == .1


def test_emergence_requires_sustained_signal():
    jan = date(2020, 1, 1)
    sustained = [Observation(shift(jan, i), shift(jan, i + 1), "complete", v, 1000)
                 for i, v in enumerate([10] * 4 + [20] * 4 + [40] * 4)]
    one_spike = [Observation(shift(jan, i), shift(jan, i + 1), "complete", v, 1000)
                 for i, v in enumerate([10] * 11 + [200])]
    assert describe(sustained)["emerging"]
    assert not describe(one_spike)["emerging"]
    assert describe(one_spike)["spike_months"] == [one_spike[-1].month.isoformat()]


def test_forecast_api_respects_insufficient_history_and_request_validation(monkeypatch):
    monkeypatch.delenv("CORENEX_FORECAST_RELEASE", raising=False)
    with TestClient(create_app(readiness={"eligible_calendar_monthly_skill_series": 0})) as client:
        reply = client.get("/v1/forecasts", params={"skill_id": "skill", "horizon": 12})
        assert reply.status_code == 200
        result = reply.json()
        assert result["status"] == "insufficient_history"
        assert result["forecast"] == [] and result["model_version"] is None
        assert client.get("/v1/forecasts", params={"skill_id": "skill", "horizon": 4}).status_code == 422


def test_signed_off_fixture_bundle_to_api(tmp_path):
    start = date(2019, 1, 1)
    bundles = {name: [] for name in ("postings.jsonl", "mentions.jsonl", "coverage.jsonl", "skills.jsonl")}
    for index in range(63):
        month = shift(start, index)
        bundles["postings.jsonl"].append({"posting_id": str(index), "posted_date": month.isoformat(),
                                         "geography": "IN-KA", "occupation": "developer", "scanned": True})
        bundles["coverage.jsonl"].append({"month": month.isoformat(), "available_on": shift(month).isoformat(),
                                         "coverage": "complete", "geography": ALL, "occupation": ALL})
        bundles["mentions.jsonl"].append({"posting_id": str(index), "skill_id": "skill",
                                          "mapping_status": "matched", "taxonomy_version": "test"})
    bundles["skills.jsonl"].append({"skill_id": "skill", "taxonomy_version": "test"})
    hashes = {}
    for filename, rows in bundles.items():
        text = "\n".join(map(json.dumps, rows)).encode()
        (tmp_path / filename).write_bytes(text)
        hashes[filename] = hashlib.sha256(text).hexdigest()
    manifest = {"genuine_postings": True, "forecast_use_approved": True, "source_id": "unit-fixture",
                "source_version": "test", "licence": "test", "rights_ref": "fixture", "sha256": hashes,
                "taxonomy_version": "test", "methodology_version": "test"}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    forecast = build(tmp_path, shift(start, 63), advanced=[])
    with TestClient(create_app(forecast, {})) as client:
        record = client.get("/v1/forecasts", params={"skill_id": "skill", "horizon": 6}).json()
        assert record["status"] == "available" and len(record["forecast"]) == 6
        assert record["model_version"] and record["source_version"] == "test"
        assert record["evaluation_metrics"]["count"] == 3
        assert record["history"][-1]["share"] == 1
    (tmp_path / "postings.jsonl").write_text("bad")
    with pytest.raises(ValueError, match="hash mismatch"):
        build(tmp_path, shift(start, 63), advanced=[])


def test_exploration_emits_only_observed_shares(tmp_path):
    pytest.importorskip("plotly")
    from corenex.forecasting.charts import write_exploration
    from corenex.forecasting.pipeline import historical

    output = tmp_path / "chart.html"
    assert not write_exploration([], output)
    assert not output.exists()
    data = fixture_series(30)
    series = [{"key": {"skill_id": "fixture-skill", "geography": "IN-KA", "occupation": "developer"},
               "history": historical(data), "diagnostics": describe(data)}]
    assert write_exploration(series, output)
    html = output.read_text(encoding="utf-8")
    assert 'corenex-monthly-skill-exploration' in html and 'fixture-skill' in html


@pytest.mark.parametrize("name", ["prophet", "xgboost", "lstm"])
def test_optional_adapters_on_synthetic_fixture(name):
    pytest.importorskip({"prophet": "prophet", "xgboost": "xgboost", "lstm": "torch"}[name])
    model = next(candidate for candidate in ADVANCED if candidate.name == name)
    data = fixture_series(78)
    forecast = model.predict([row.month for row in data], [row.share for row in data],
                             [shift(data[-1].month, step) for step in range(1, 13)])
    assert len(forecast.values) == 12
    assert all(0 <= value <= 1 for value in forecast.values)
    assert forecast.artifact["format"].startswith(name)
