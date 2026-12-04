"""Synthetic, explicitly labelled integration scenario built with the real methods."""

from datetime import date
from functools import lru_cache

from corenex.forecasting.backtest import run
from corenex.forecasting.demand import Observation, shift
from corenex.supply.estimate import UNIT, Band, SupplyInput, compare, estimate_supply
from corenex.supply.recommend import ranked, recommendation

LABEL = "Synthetic demonstration only · no India labour-market findings"
SKILLS = {"demo-cpp": "C++", "demo-python": "Python", "demo-sql": "SQL"}


@lru_cache(maxsize=3)
def scenario(horizon):
    reference = date(2018, 1, 1)
    dates = [shift(reference, i) for i in range(95)]
    reports = []
    for region_index, region in enumerate(("Demo North", "Demo South")):
        for skill_index, (skill_id, label) in enumerate(SKILLS.items()):
            history = [
                Observation(
                    month,
                    shift(month),
                    "complete",
                    25 + skill_index * 15 + region_index * 7 + i // 3 + i % 12,
                    250,
                )
                for i, month in enumerate(dates)
            ]
            cutoff = history[-1].available_on
            model = run(history, horizon, cutoff)
            assert model["status"] == "available" and model["end_horizon_interval"]
            curve = model["forecast"]
            final = curve[-1]
            low, high = model["end_horizon_interval"]
            multiplier = 300
            demand = {
                "status": "available",
                "unit": UNIT,
                "point": final["share"] * multiplier,
                "low": low * multiplier,
                "high": high * multiplier,
                "version": model["model"],
                "growth_share_points": (final["share"] - history[-1].share) * 100,
                "evidence": ["Synthetic series and illustrative seat conversion"],
            }
            supply_input = SupplyInput.model_validate(
                {
                    "geography": region.replace(" ", "-"),
                    "occupation": "demo-software",
                    "month": final["month"],
                    "taxonomy_version": "synthetic-v1",
                    "population": "entry_level_new_entrants",
                    "crosswalk_version": "demo-v1",
                    "skill_id": skill_id,
                    "source_version": "synthetic-v1",
                    "evidence_ref": "Synthetic assessment counts",
                    "available_on": cutoff,
                    "assessment_end": dates[-1],
                    "method": "representative_assessment_of_available_entrants",
                    "cohort_complete": True,
                    "deduplicated": True,
                    "strata": [
                        {
                            "id": "demo-a",
                            "available_people": Band(low=120, point=120, high=120),
                            "assessed": 500,
                            "passed": (160, 240, 490)[skill_index],
                        }
                    ],
                }
            )
            supply = estimate_supply(supply_input, cutoff)
            reports.append(
                {
                    "skill_id": skill_id,
                    "label": label,
                    "geography": region,
                    "occupation": "Software development",
                    "taxonomy_version": "synthetic-v1",
                    "month": final["month"],
                    "horizon": horizon,
                    "history": [
                        {"month": row.month.isoformat(), "share": row.share}
                        for row in history[-24:]
                    ],
                    "curve": curve,
                    "interval": [low, high],
                    "metrics": model["metrics"],
                    "demand": demand,
                    "supply": supply,
                    "gap": compare(demand, supply),
                }
            )
    catalog = {
        key: {
            "label": label,
            "prerequisites": ["Demo programming foundations"],
            "evidence": [LABEL],
        }
        for key, label in SKILLS.items()
    }
    return {
        "mode": "demonstration",
        "warning": LABEL,
        "rows": reports,
        "sample_profile": {"skills": ["demo-sql"], "profile_type": "synthetic"},
        "recommendations": [
            recommendation(row, "student", catalog)
            for row in ranked(reports, "shortage")
        ],
    }
