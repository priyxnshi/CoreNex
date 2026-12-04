"""Validate provider aggregates at their published rolling-window grain."""

import numpy as np
import pandas as pd

from .quality import dates, integer, profile, require, required


def ingest(frame, asset):
    common = ["as_of", "window_days", "attribution"]
    skill = asset["id"] == "jobspiq_skills"
    fields = (["rank", "skill", "active_jobs", "share_of_tech_jobs_pct", "page_url"]
              if skill else ["group_type", "group", "stated_salaries", "lower_quartile_lpa",
                             "median_lpa", "upper_quartile_lpa"])
    required(frame, fields + common)
    out = frame[fields + common].copy()
    require(out.notna().all().all() and out.map(lambda x: str(x).strip() != "").all().all(),
            "Jobspiq required fields must be populated")
    expected_date = asset["version"].split("@")[0]
    require(dates(out["as_of"]).notna().all() and out["as_of"].eq(expected_date).all(),
            "Jobspiq as_of differs from the pinned observation date")
    require(out["attribution"].str.contains("Jobspiq", case=False).all(), "missing Jobspiq attribution")
    integer(out, "window_days", 1)
    require(out["window_days"].eq(30 if skill else 90).all(), "unexpected Jobspiq rolling window")
    if skill:
        integer(out, "rank", 1)
        integer(out, "active_jobs")
        out["share_of_tech_jobs_pct"] = pd.to_numeric(out["share_of_tech_jobs_pct"], errors="coerce")
        require(out["share_of_tech_jobs_pct"].between(0, 100).all(), "invalid posting share")
        require(not out["skill"].str.strip().str.casefold().duplicated().any()
                and not out["rank"].duplicated().any(), "duplicate skill label or rank")
        numeric = ["rank", "active_jobs", "share_of_tech_jobs_pct"]
        categories = []
    else:
        integer(out, "stated_salaries", 25)
        numeric = ["stated_salaries", "lower_quartile_lpa", "median_lpa", "upper_quartile_lpa"]
        quartiles = numeric[1:]
        out[quartiles] = out[quartiles].apply(pd.to_numeric, errors="coerce")
        require(np.isfinite(out[quartiles].to_numpy()).all()
                and out["lower_quartile_lpa"].ge(0).all()
                and out["lower_quartile_lpa"].le(out["median_lpa"]).all()
                and out["median_lpa"].le(out["upper_quartile_lpa"]).all(), "invalid salary quartiles")
        require(out["group_type"].isin(["overall", "experience", "role_family", "skill"]).all()
                and not out.duplicated(["group_type", "group"]).any(), "invalid or duplicate salary group")
        categories = ["group_type"]
    return out, profile(frame, numeric=numeric, categories=categories, time_column="as_of")
