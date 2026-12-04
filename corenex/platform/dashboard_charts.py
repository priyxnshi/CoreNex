"""Chart presentation for observed, forecast and demonstration data."""

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


def bar(items, category, value, title, units, provenance, *, percent=False):
    if not items:
        return
    fig = px.bar(
        items,
        x=value,
        y=category,
        orientation="h",
        title=title,
        labels={value: units, category: category.title()},
    )
    fig.update_layout(
        height=min(480, 110 + len(items) * 34),
        margin={"l": 10, "r": 15, "b": 10, "t": 50},
    )
    fig.update_yaxes(autorange="reversed")
    if percent:
        fig.update_xaxes(tickformat=".0%", range=[0, 1])
    st.plotly_chart(fig, width="stretch", alt=title)
    st.caption(provenance)


def trend(history, forecast, bounds, provenance):
    if not history and not forecast:
        return
    fig = go.Figure()
    for rows, name, color in (
        (history, "Observed", "#135843"),
        (forecast, "Forecast", "#7050a0"),
    ):
        if rows:
            fig.add_scatter(
                x=[row["month"] for row in rows],
                y=[row["share"] for row in rows],
                name=name,
                mode="lines+markers",
                marker={"color": color},
                connectgaps=False,
            )
    if forecast and bounds:
        last = forecast[-1]
        fig.add_scatter(
            x=[last["month"]],
            y=[last["share"]],
            name="End-horizon interval",
            mode="markers",
            marker={"color": "#7050a0", "size": 9},
            error_y={
                "type": "data",
                "symmetric": False,
                "array": [bounds[1] - last["share"]],
                "arrayminus": [last["share"] - bounds[0]],
            },
        )
    fig.update_layout(
        title="Monthly skill demand and forecast",
        xaxis_title="Calendar month",
        yaxis_title="Share of eligible postings",
        hovermode="x unified",
        height=360,
    )
    fig.update_yaxes(tickformat=".0%", rangemode="tozero")
    st.plotly_chart(
        fig,
        width="stretch",
        alt="Observed and forecast monthly skill share with available uncertainty",
    )
    st.caption(provenance)


def heatmap(rows):
    if not rows:
        return
    regions = sorted({row["geography"] for row in rows})
    skills = sorted({row["label"] for row in rows})
    data = {(row["geography"], row["label"]): row["gap"].get("sgi") for row in rows}
    figure = go.Figure(
        go.Heatmap(
            x=skills,
            y=regions,
            z=[[data.get((region, key)) for key in skills] for region in regions],
            colorscale="PuOr",
            zmin=-1,
            zmax=1,
            colorbar={"title": "SGI"},
            hoverongaps=False,
        )
    )
    figure.update_layout(
        title=f"Skill gaps for software development · {rows[0]['month']}",
        xaxis_title="Skill",
        yaxis_title="Illustrative region",
        height=330,
    )
    st.plotly_chart(
        figure,
        width="stretch",
        alt="Synthetic occupation-skill gap comparison across two regions",
    )
    st.caption(
        "Synthetic demonstration. Zero indicates equal supply and demand; blank cells indicate insufficient evidence."
    )
