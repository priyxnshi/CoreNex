"""Role dashboards using only the authenticated API's evidence and decisions."""

import json
from datetime import date

import streamlit as st

from .dashboard_charts import bar, heatmap, trend
from .dashboard_client import request


def api(path, params=None, method="GET", body=None):
    return request(
        method, path, token=st.session_state.access_token, params=params, body=body
    )


def table(items, alt):
    if items:
        st.dataframe(items, hide_index=True, width="stretch", alt=alt)


def report_download(data, filename):
    st.download_button(
        "Download evidence report",
        json.dumps(data, indent=2, ensure_ascii=False),
        file_name=filename,
        mime="application/json",
        key=f"download-{filename}",
    )


def readiness():
    value = api("market/readiness")
    a, b, c = st.columns(3)
    a.metric("Forecast series loaded", value["loaded_forecast_series"], border=True)
    b.metric("Comparable skill gaps loaded", value["loaded_skill_gaps"], border=True)
    c.metric(
        "Latest supply audit", value.get("audit_as_of") or "Unavailable", border=True
    )
    if not value["loaded_forecast_series"] or not value["loaded_skill_gaps"]:
        st.info(
            "Current market estimates are limited by comparable posting history and assessed entrant evidence.",
            title="Evidence coverage",
        )
    return value


def market_filters(prefix):
    occupations = {"ALL": "All occupations"}
    occupations.update(
        {
            row["occupation_id"]: row["preferred_label"]
            for row in api("occupations")["items"]
        }
    )
    with st.form(f"{prefix}-filters"):
        first, second = st.columns(2)
        geography = first.selectbox(
            "Geography",
            [
                "ALL",
                "IN-KA",
                "IN-TN",
                "IN-TS",
                "IN-MH",
                "IN-DL",
                "IN-HR",
                "IN-UP",
                "IN-WB",
            ],
            key=f"{prefix}-region",
        )
        occupation = second.selectbox(
            "Occupation",
            list(occupations),
            format_func=occupations.__getitem__,
            key=f"{prefix}-occupation",
        )
        custom = st.text_input(
            "Alternative occupation code from your approved forecast release",
            key=f"{prefix}-custom-occ",
        )
        first, second = st.columns(2)
        horizon = first.selectbox(
            "Forecast horizon (months)", [3, 6, 12], key=f"{prefix}-horizon"
        )
        month = second.date_input(
            "Comparison month", date.today().replace(day=1), key=f"{prefix}-month"
        )
        first, second = st.columns(2)
        taxonomy = first.text_input(
            "Taxonomy release", "v1.2.0", key=f"{prefix}-taxonomy"
        )
        crosswalk = second.text_input(
            "Occupation crosswalk version", "india-it-v1", key=f"{prefix}-crosswalk"
        )
        skill = st.text_input("Standardized skill ID", key=f"{prefix}-skill")
        submitted = st.form_submit_button(
            "Load evidence", type="primary", key=f"{prefix}-load"
        )
    state_key = f"{prefix}-selected"
    if submitted:
        st.session_state[state_key] = (
            {
                "geography": geography,
                "occupation": custom.strip() or occupation,
                "horizon": horizon,
                "month": month.replace(day=1).isoformat(),
                "taxonomy": taxonomy,
                "crosswalk": crosswalk,
            },
            skill,
        )
    return st.session_state.get(state_key, (None, ""))


def forecast(selection, skill):
    if skill:
        params = {key: selection[key] for key in ("geography", "occupation", "horizon")}
        result = api("demand/forecast", {**params, "skill_id": skill})
        trend(
            result["history"],
            result["forecast"],
            result["end_horizon_interval"],
            f"Phase 3 · {result.get('source_version') or 'No eligible source series'} · {result.get('model') or 'Forecast unavailable'}",
        )
        if result["reason"]:
            st.info(result["reason"])


def cards(data):
    if not data["items"]:
        st.info(
            data.get("reason")
            or "No recommendation met the configured evidence threshold."
        )
    for item in data["items"]:
        with st.container(border=True):
            st.subheader(item.get("label") or item["skill_id"])
            st.write(item["reason"])
            if item.get("why_it_matters"):
                st.caption(item["why_it_matters"])
            st.write(
                {
                    "Demand (seats)": item["forecast_demand"],
                    "Supply (people)": item["estimated_supply"],
                    "SGI": round(item["sgi"], 3),
                    "Confidence": item["confidence"],
                }
            )
            if item["learning_sequence"]:
                st.caption(
                    "Learning sequence: " + " → ".join(item["learning_sequence"])
                )
            for resource in item["resources"]:
                st.link_button(
                    resource["title"], resource["url"], icon=":material/open_in_new:"
                )
            st.caption("Evidence: " + " · ".join(item["evidence"]))


def extraction(kind):
    with st.expander(
        "Analyze approved text", on_change="rerun", key=f"extract-{kind}"
    ) as section:
        if not section.open:
            return
        with st.form(f"extract-{kind}-form", clear_on_submit=True):
            text = st.text_area(
                "Paste text with permission to process it. Remove personal information.",
                max_chars=24000,
                key=f"{kind}-text",
            )
            run = st.form_submit_button("Extract and map skills", key=f"{kind}-run")
        if run and text.strip():
            result = api(
                "skills/extract", method="POST", body={"text": text, "kind": kind}
            )
            st.caption(
                f"Extractor {result['model_version']} · taxonomy {result['taxonomy_version']}"
            )
            table(
                [
                    {
                        key: item[key]
                        for key in (
                            "phrase",
                            "canonical_name",
                            "mapping_status",
                            "mapping_confidence",
                        )
                    }
                    for item in result["skills"]
                ],
                "Extracted skill spans and taxonomy links",
            )
            if not result["skills"]:
                st.info("No skills mapped in this text.")


def student():
    st.title("My skills and career pathways")
    st.caption(
        "Explore occupation requirements and evidence-backed learning priorities."
    )
    readiness()
    profile = api("profile")
    st.subheader("Self-reported skill profile")
    st.caption(
        "The profile stores ESCO identifiers. Skills entered here are self-reported."
    )
    with st.form("profile-form"):
        identifiers = st.text_area(
            "ESCO skill IDs, one per line",
            "\n".join(profile["skill_ids"]),
            key="profile-ids",
        )
        if st.form_submit_button("Save skill profile", key="profile-save"):
            api(
                "profile",
                method="PUT",
                body={
                    "skill_ids": [
                        line.strip()
                        for line in identifiers.splitlines()
                        if line.strip()
                    ]
                },
            )
            st.success("Skill profile saved")
    extraction("job_description")
    st.subheader("Occupation and market comparison")
    selection, skill = market_filters("student")
    if selection:
        if selection["occupation"] != "ALL":
            reference = api(
                "occupations/skills", {"occupation": selection["occupation"]}
            )
            owned = set(profile["skill_ids"])
            table(
                [
                    {**item, "in_my_profile": item["skill_id"] in owned}
                    for item in reference["items"]
                ],
                "Occupation skills and whether each appears in the self-reported profile",
            )
        forecast(selection, skill)
        cards(api("analysis/students", selection))
        emerging = api("analysis/emerging", selection)
        table(
            [
                {
                    "skill_id": row["skill_id"],
                    "growth_points": row["demand"]["growth_share_points"],
                }
                for row in emerging["items"]
            ],
            "Skills with an eligible emerging-demand signal",
        )


def institution(user):
    st.title("Curriculum and industry demand")
    st.caption(user["institution"])
    readiness()
    with st.form("curriculum-form"):
        year = st.text_input("Academic year", "2016-17", key="curriculum-year")
        if st.form_submit_button(
            "Load curriculum", type="primary", key="curriculum-load"
        ):
            st.session_state["selected-curriculum-year"] = year
    if (year := st.session_state.get("selected-curriculum-year")) is not None:
        data = api("curriculum", {"academic_year": year})
        if data["items"]:
            current = data["items"][0]
            st.subheader("Documented skill coverage")
            st.caption(
                "Course-outline coverage measures documented exposure. Competency requires assessment."
            )
            if current["skills"] and "reviewed_course_fraction" in current["skills"][0]:
                bar(
                    current["skills"],
                    "label",
                    "reviewed_course_fraction",
                    f"Analyzed curriculum · {year}",
                    "Fraction of analyzed courses",
                    " · ".join(current["evidence"]),
                    percent=True,
                )
            table(current["skills"], "Curriculum skill coverage")
            report_download(data, "curriculum-evidence.json")
        else:
            st.info(data["reason"])
    extraction("syllabus")
    selection, skill = market_filters("institution")
    if selection and year:
        forecast(selection, skill)
        results = api("analysis/institutions", {**selection, "academic_year": year})
        cards(results)
        if results["items"]:
            report_download(results, "curriculum-gap-report.json")


def policymaker():
    st.title("Regional skills and training outlook")
    st.caption(
        "CoreNex estimates are project analysis. The geographic footprint below is based on a listing sample."
    )
    readiness()
    coverage = api("market/regions")
    bar(
        coverage["items"],
        "region",
        "count",
        "India IT listing coverage by region",
        coverage["unit"],
        f"{coverage['source']}. This inventory measures listing presence in the source sample.",
    )
    selection, skill = market_filters("policy")
    if selection:
        forecast(selection, skill)
        if skill:
            for operation in ("supply", "gap"):
                result = api(f"analysis/{operation}", {**selection, "skill_id": skill})
                if result["items"]:
                    st.write(result["items"][0])
        kind = st.segmented_control(
            "Ranking",
            ["shortages", "surpluses", "emerging"],
            default="shortages",
            key="ranking-kind",
        )
        if kind:
            data = api(f"analysis/{kind}", selection)
            rows = [
                {
                    "skill": row["skill_id"],
                    "sgi": row["gap"].get("sgi"),
                    "growth": row["demand"]["growth_share_points"],
                }
                for row in data["items"]
            ]
            if rows:
                bar(
                    rows,
                    "skill",
                    "growth" if kind == "emerging" else "sgi",
                    f"{kind.title()} · {selection['month']}",
                    "Forecast-share change (percentage points)"
                    if kind == "emerging"
                    else "Skill Gap Index",
                    f"Phase 4 · {data.get('release_version') or 'Unversioned'}",
                )
                report_download(data, "regional-evidence.json")
            else:
                st.info(data["reason"])
        cards(api("analysis/policy", selection))


def administrator():
    st.title("System operations")
    data = api("admin/status")
    first, second, third = st.columns(3)
    first.metric("Warehouse assets", len(data["warehouse"]), border=True)
    second.metric(
        "API responses recorded", sum(data["responses"].values()), border=True
    )
    third.metric(
        "API memory (MiB)",
        f"{data['runtime']['process_rss_bytes'] / 2**20:.0f}",
        border=True,
    )
    st.caption(
        f"Host CPU {data['runtime']['cpu_percent']:.1f}% · {data['runtime']['disk_free_bytes'] / 2**30:.1f} GiB free"
    )
    table(data["warehouse"], "Latest validated warehouse release and source row counts")
    st.subheader("Quality and model evidence")
    evaluation = data["model_evaluation"]
    bar(
        [
            {"metric": key, "value": value}
            for key, value in evaluation["metrics"].items()
        ],
        "metric",
        "value",
        "English extraction benchmark",
        "Metric value",
        evaluation["source"],
        percent=True,
    )
    st.write(
        {
            "Loaded NLP model": data["active_nlp_model"] or "Not loaded",
            "Approved artifacts": list(data["model_approvals"]),
            "Forecast status": data["readiness"]["forecast_status"],
            "Supply status": data["readiness"]["supply_status"],
        }
    )
    st.json(data["readiness"]["source_quality"], expanded=False)
    st.subheader("Users and administrative audit")
    table(api("admin/users"), "Account names, roles and status")
    with st.form("admin-create", clear_on_submit=True):
        username = st.text_input("New username", key="new-username")
        password = st.text_input(
            "Initial password", type="password", key="new-password"
        )
        role = st.selectbox(
            "Account role",
            ["student", "institution", "policymaker", "administrator"],
            key="new-role",
        )
        institution_name = st.text_input(
            "Institution (if applicable)", key="new-institution"
        )
        if st.form_submit_button("Create user", key="create-account"):
            api(
                "admin/users",
                method="POST",
                body={
                    "username": username,
                    "password": password,
                    "role": role,
                    "institution": institution_name or None,
                },
            )
            st.success("Account created")
    with st.form("admin-disable"):
        target = st.number_input(
            "Account ID to disable", min_value=1, step=1, key="disable-account-id"
        )
        confirmed = st.checkbox(
            "Revoke this account's access and active sessions", key="disable-confirm"
        )
        if st.form_submit_button("Disable user", key="disable-account") and confirmed:
            api(f"admin/users/{target}", method="DELETE")
            st.success("Account disabled")
    table(api("admin/audit")["items"], "Audit entries for account administration")


def evidence_page():
    st.title("Market observations and provenance")
    readiness()
    observed = api("market/snapshots")
    dates = sorted({row["date"] for row in observed["items"]}, reverse=True)
    if dates:
        choice = st.selectbox("Snapshot date", dates, key="snapshot-date")
        bar(
            [row for row in observed["items"] if row["date"] == choice],
            "skill",
            "share_pct",
            f"Leading skills in Jobspiq's {choice} snapshot",
            observed["unit"],
            f"{observed['source']}. Overlapping windows are descriptive snapshots.",
        )
        st.link_button(
            "Source and licence", observed["evidence"], icon=":material/open_in_new:"
        )
    else:
        st.info("The public snapshot artifact is unavailable.")


def demonstration():
    st.title("Demonstration sandbox")
    st.warning(
        "Synthetic demonstration data. These results describe an illustrative scenario."
    )
    horizon = st.selectbox("Forecast horizon (months)", [3, 6, 12], key="demo-horizon")
    data = api("demonstration", {"horizon": horizon})
    heatmap(data["rows"])
    labels = [f"{row['label']} · {row['geography']}" for row in data["rows"]]
    key = st.selectbox("Skill and region", labels, key="demo-series")
    row = data["rows"][labels.index(key)]
    trend(
        row["history"],
        row["curve"],
        row["interval"],
        "Synthetic demand series backtested with Phase 3 baselines.",
    )
    st.caption("Sample learner profile: " + ", ".join(data["sample_profile"]["skills"]))
    cards({"items": data["recommendations"]})
