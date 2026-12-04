"""Standardise a versioned O*NET reference without inferring Indian demand."""

import hashlib
import re

import pandas as pd

from .postings import clean_text
from .quality import profile, require, required

ONET_COLUMNS = {
    "O*NET-SOC Code": "occupation_id",
    "Title": "occupation_label",
    "Workplace Example": "skill_label",
    "Element ID": "category_id",
    "Element Name": "category_label",
    "Hot Technology": "hot_technology",
    "In Demand": "in_demand",
}


def ingest(frame, asset):
    required(frame, ONET_COLUMNS)
    out = frame[list(ONET_COLUMNS)].rename(columns=ONET_COLUMNS).copy()
    require(out.notna().all().all()
            and out.map(lambda value: bool(str(value).strip())).all().all(), "missing O*NET reference field")
    require(out["occupation_id"].str.fullmatch(r"\d{2}-\d{4}\.\d{2}").all(), "invalid O*NET SOC code")
    for column in ("hot_technology", "in_demand"):
        values = out[column].map({"Y": True, "N": False})
        require(values.notna().all(), f"invalid O*NET flag {column}")
        out[column] = values
    out["skill_id"] = [hashlib.sha256(f"{category}:{label}".encode()).hexdigest()
                       for category, label in zip(out["category_id"], out["skill_label"])]
    require(out.groupby("occupation_id")["occupation_label"].nunique().le(1).all(),
            "conflicting O*NET occupation labels")
    require(not out.duplicated(["occupation_id", "skill_id"]).any(),
            "duplicate O*NET software reference relationship")
    out["taxonomy_version"] = asset["version"]
    return out, profile(frame, text=("Title", "Workplace Example"), categories=("Hot Technology", "In Demand"))


def ingest_esco(frame, asset):
    required(frame, ["uri", "status", "preferredLabel", "description", "alternativeLabel", "_links"])
    require(len(frame) == 1, "expected one ESCO resource")
    row = frame.iloc[0]
    require(row["uri"] == asset["concept_uri"] and row["status"] == "released",
            "unexpected or obsolete ESCO occupation URI")
    aliases = row["alternativeLabel"].get("en", [])
    require(isinstance(aliases, list) and all(isinstance(v, str) for v in aliases), "bad ESCO alias list")
    records = []
    for relation, key in (("essential", "hasEssentialSkill"), ("optional", "hasOptionalSkill")):
        for item in row["_links"].get(key, []):
            require(re.fullmatch(r"http://data\.europa\.eu/esco/skill/[0-9a-f-]{36}", item["uri"])
                    and item["title"].strip(), "invalid ESCO skill reference")
            records.append({
                "occupation_id": row["uri"],
                "occupation_label": row["preferredLabel"]["en"],
                "occupation_description": clean_text(row["description"]["en"]["literal"]),
                "occupation_aliases": aliases,
                "skill_id": item["uri"],
                "skill_label": item["title"],
                "relationship": relation,
                "taxonomy_version": asset["version"],
            })
    output = pd.DataFrame(records)
    required(output, ["occupation_id", "skill_id", "relationship"])
    require(not output.duplicated(["occupation_id", "skill_id"]).any(), "duplicate ESCO skill relation")
    return output, {
        "rows": len(frame), "columns": len(frame.columns), "identified_occupation": row["uri"],
        "occupation_aliases": len(aliases), "linked_skills": len(output),
        "linked_skill_profile": profile(output, text=("skill_label",), categories=("relationship",)),
    }
