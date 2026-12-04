"""Auditable recommendation rules over the aligned aggregate release."""

from .settings import POLICY


def ranked(rows, direction):
    qualified = [row for row in rows if row["gap"].get("classification") == direction]
    priority = {
        "shortage": lambda gap: -gap["sensitivity"]["low"],
        "surplus": lambda gap: gap["sensitivity"]["high"],
        "balanced": lambda gap: abs(gap["sgi"]),
    }[direction]
    return sorted(qualified, key=lambda row: (priority(row["gap"]), row["skill_id"]))


def emerging(rows):
    return sorted((row for row in rows if row["demand"].get("emerging") and row["demand"]["growth_share_points"] > 0),
                  key=lambda row: (-row["demand"]["growth_share_points"], row["skill_id"]))


def recommendation(row, audience, catalog, curriculum=None):
    demand = row["demand"]
    supply = row["supply"]
    gap = row["gap"]
    note = catalog.get(row["skill_id"], {})
    prerequisites = note.get("prerequisites", [])
    curriculum_evidence = []
    if audience == "institution":
        if not curriculum or not curriculum["reviewed_complete_curriculum"] or row["skill_id"] in curriculum["skills"]:
            return None
        reason = "Review the absent mapped topic in the reviewed curriculum. Its matched-market shortage persisted across scenarios."
        curriculum_evidence = curriculum["evidence"]
    elif audience == "policy":
        if row["geography"] == "ALL":
            return None
        reason = "Review targeted training capacity in this region. The conservative gap bound exceeds the configured threshold."
    else:
        reason = "Prioritize this skill for the selected occupation. The conservative gap bound exceeds the configured threshold."
    return {"skill_id": row["skill_id"], "label": note.get("label"), "occupation": row["occupation"],
            "geography": row["geography"], "target_month": row["month"], "horizon": row["horizon"],
            "forecast_demand": demand["point"], "estimated_supply": supply["point"], "sgi": gap["sgi"],
            "uncertainty": gap["sensitivity"], "growth_share_points": demand["growth_share_points"],
            "confidence": gap["confidence"], "reason": reason,
            "rule": {"name": "scenario_stable_shortage", "minimum_sgi_lower_bound": POLICY["material_sgi"]},
            "why_it_matters": note.get("why_it_matters", "The aligned model forecasts entrant seats requiring this skill."),
            "prerequisites": prerequisites, "learning_sequence": [*prerequisites, row["skill_id"]] if note else [],
            "resources": note.get("resources", []), "taxonomy_version": row["taxonomy_version"],
            "demand_version": demand["version"], "supply_version": supply["version"],
            "curriculum_version": curriculum.get("curriculum_version") if curriculum else None,
            "evidence": list(dict.fromkeys([*demand["evidence"], *supply["evidence"], *curriculum_evidence,
                                           *note.get("evidence", [])]))}
