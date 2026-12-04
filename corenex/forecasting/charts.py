"""Plot directly observed cohort shares and their evidence-backed changes."""

from collections import defaultdict


def write_exploration(series, path):
    from plotly import graph_objects as go
    from plotly.subplots import make_subplots

    cohorts = defaultdict(list)
    for entry in series:
        key = entry["key"]
        if any(row["share"] is not None for row in entry["history"]):
            cohorts[(key["geography"], key["occupation"])].append(entry)
    if not cohorts:
        return False
    figure = make_subplots(rows=3, cols=1, subplot_titles=("Leading skills in the latest observed month",
                                                          "Monthly shares of leading skills",
                                                          "Largest supported rises and declines"))
    groups = []
    for (region, occupation), entries in sorted(cohorts.items()):
        start = len(figure.data)
        latest = max(row["month"] for item in entries for row in item["history"] if row["share"] is not None)
        current = {item["key"]["skill_id"]: row["share"] for item in entries for row in item["history"]
                   if row["month"] == latest and row["share"] is not None}
        leaders = sorted(current, key=lambda skill: (-current[skill], skill))[:10]
        figure.add_trace(go.Bar(x=leaders, y=[current[skill] for skill in leaders],
                                name=latest, showlegend=False), row=1, col=1)
        for item in entries:
            skill = item["key"]["skill_id"]
            if skill in leaders[:5]:
                history = item["history"]
                figure.add_trace(go.Scatter(x=[row["month"] for row in history], y=[row["share"] for row in history],
                                            mode="lines+markers", connectgaps=False, name=skill), row=2, col=1)
        changes = sorted((item["diagnostics"]["trailing_12_absolute_change"], item["key"]["skill_id"])
                         for item in entries if item["diagnostics"]["direction"] in {"rising", "declining"})
        extremes = [item for item in changes if item[0] < 0][:5] + [item for item in changes if item[0] > 0][-5:]
        figure.add_trace(go.Bar(x=[skill for _, skill in extremes], y=[change for change, _ in extremes],
                                name="Share change", showlegend=False), row=3, col=1)
        groups.append((f"{region} / {occupation}", range(start, len(figure.data))))
    for index, trace in enumerate(figure.data):
        trace.visible = index in groups[0][1]
    figure.update_yaxes(tickformat=".1%", title_text="Posting share", row=1, col=1)
    figure.update_yaxes(tickformat=".1%", title_text="Posting share", row=2, col=1)
    figure.update_yaxes(tickformat=".1%", title_text="Share change", row=3, col=1)
    figure.update_layout(title="CoreNex monthly skill demand by geography and occupation", height=1000,
                         template="plotly_white", updatemenus=[dict(x=0, y=1.065, buttons=[
                             dict(label=label, method="restyle", args=["visible", [i in indices for i in range(len(figure.data))]])
                             for label, indices in groups
                         ])])
    figure.write_html(path, include_plotlyjs=True, div_id="corenex-monthly-skill-exploration")
    return True
