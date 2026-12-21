"""Plotly charts in one calm style: accent for the main series, grays for context (UI.md 7)."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ui.text import ACCENT, AMBER, NEUTRAL, RED

# docs/BRAND.md: series in this order; to make a point, the focus series Indigo and the rest gray.
SERIES = [ACCENT, "#726EA1", "#7A8B99", "#BFBDD4", "#C5CDD4"]
GRAYS = ["#C5CDD4", "#A9B4BE", "#7A8B99", "#BFBDD4"]  # comparison series beside a focus series
BAND = "#E1E0EB"  # Indigo 100: a normal range
PARETO_BARS = 25


def draw(fig: go.Figure, title: str, key: str, height: int = 320) -> None:
    """Show a figure. The title states the finding, not the topic."""
    fig.update_layout(
        title={
            "text": title,
            "font": {"size": 17, "family": "Space Grotesk, sans-serif"},
            "x": 0,
            "xanchor": "left",
        },
        height=height,
        margin={"l": 10, "r": 10, "t": 56, "b": 10},
        legend={"orientation": "h", "y": 1.0, "yanchor": "bottom", "x": 1, "xanchor": "right"},
        hoverlabel={"font": {"size": 13}},
        bargap=0.3,
    )
    with st.container(border=True):
        st.plotly_chart(fig, key=key, config={"displayModeBar": False}, alt=title)


def limit_line(fig: go.Figure, value: float, label: str, color: str = NEUTRAL, **kwargs) -> None:
    fig.add_hline(
        y=value, line={"dash": "dash", "width": 1, "color": color}, annotation_text=label,
        annotation_position="bottom left", annotation_font={"size": 12, "color": color}, **kwargs,
    )  # fmt: skip


def _beside(value: float, line: float) -> str:
    """Where a label goes so that the vertical median line does not strike it through."""
    if abs(value - line) > 0.06:
        return "top center"
    return "top right" if value >= line else "top left"


def kraljic(quadrants: pd.DataFrame, names: dict[str, str]) -> go.Figure:
    """Spend share against supply risk, split at the medians into four named corners."""
    split = quadrants.iloc[0]
    x, y = split["supply_risk_median"], split["profit_impact_median"]
    fig = go.Figure()
    for strategic, color in ((False, "#7A8B99"), (True, ACCENT)):
        rows = quadrants[(quadrants["quadrant"] == "strategic") == strategic]
        fig.add_scatter(
            x=rows["supply_risk"], y=rows["profit_impact"], mode="markers+text",
            text=rows["category_name"].str.split(" ").str[0],
            textposition=[_beside(v, x) for v in rows["supply_risk"]],
            marker={"size": 13, "color": color}, showlegend=False, cliponaxis=False,
            customdata=rows[["category_name", "vendors", "approach"]],
            hovertemplate="%{customdata[0]}<br>%{y:.1%} of addressable spend, supply risk %{x:.2f}"
            "<br>%{customdata[1]} suppliers<br>Approach: %{customdata[2]}<extra></extra>",
        )  # fmt: skip
    line = {"dash": "dash", "width": 1, "color": NEUTRAL}
    label = {"annotation_text": "median", "annotation_font": {"size": 12, "color": NEUTRAL}}
    fig.add_vline(x=x, line=line, annotation_position="bottom right", **label)
    fig.add_hline(y=y, line=line, annotation_position="bottom right", **label)
    corners = {
        "strategic": (1, 1),
        "leverage": (0, 1),
        "bottleneck": (1, 0),
        "non_critical": (0, 0),
    }
    for quadrant, (right, top) in corners.items():
        fig.add_annotation(
            text=f"<b>{names[quadrant]}</b>", xref="paper", yref="paper", x=right, y=top,
            xanchor="right" if right else "left", yanchor="top" if top else "bottom",
            showarrow=False, font={"size": 13, "color": NEUTRAL},
        )  # fmt: skip
    fig.update_xaxes(title="Supply risk (0 low, 1 high)", range=[-0.05, 1.05])
    fig.update_yaxes(title="Share of addressable spend", tickformat=".0%", rangemode="tozero")
    return fig


def records_by_buyer(counts: pd.DataFrame, names: dict[str, str]) -> go.Figure:
    fig = go.Figure()
    for column, color in zip(counts, SERIES, strict=False):
        fig.add_bar(y=counts.index, x=counts[column], name=names[column], orientation="h",
                    marker_color=color,
                    hovertemplate="%{y}: %{x} records<extra></extra>")  # fmt: skip
    fig.update_layout(barmode="stack")
    fig.update_xaxes(title="Flagged PO lines")
    return fig


def lead_time_lines(history: dict, names: dict[str, str]) -> go.Figure:
    """Monthly mean lead time per supplier, with the first supplier's normal range shaded."""
    frame, normal = history["lead_time"], history["normal"]
    fig = go.Figure()
    first = next(iter(names))
    if first in normal.index:
        row = normal.loc[first]
        low = row["lead_time_before"] - row["lead_time_before_sd"]
        high = row["lead_time_before"] + row["lead_time_before_sd"]
        fig.add_hrect(y0=low, y1=high, fillcolor=BAND, opacity=0.6, line_width=0,
                      annotation_text=f"Normal range, {names[first]}: {low:.0f} to {high:.0f} days",
                      annotation_position="outside bottom left",
                      annotation_font_size=12)  # fmt: skip
    for (lifnr, name), color in zip(names.items(), [ACCENT, *GRAYS], strict=False):
        rows = frame[frame["LIFNR"] == lifnr]
        fig.add_scatter(x=rows["month"], y=rows["lead_time"], name=name, mode="lines+markers",
                        line={"color": color, "width": 2.6 if lifnr == first else 2},
                        hovertemplate="%{x|%b %Y}: %{y:.1f} days<extra>"
                        + name + "</extra>")  # fmt: skip
    fig.update_yaxes(title="Lead time (days)", rangemode="tozero")
    fig.update_xaxes(tickformat="%b %Y")
    return fig


def on_time_lines(history: dict, names: dict[str, str], limit: float) -> go.Figure:
    frame = history["on_time"]
    fig = go.Figure()
    for (lifnr, name), color in zip(names.items(), [ACCENT, *GRAYS], strict=False):
        rows = frame[frame["LIFNR"] == lifnr]
        fig.add_scatter(x=rows["month"], y=rows["on_time"], name=name, mode="lines+markers",
                        line={"color": color, "width": 2.6 if lifnr == next(iter(names)) else 2},
                        customdata=rows["received_lines"],
                        hovertemplate="%{x|%b %Y}: %{y:.1%} of %{customdata} lines<extra>"
                        + name + "</extra>")  # fmt: skip
    limit_line(fig, limit, f"Late supplier below {limit:.0%}", RED)
    fig.update_yaxes(title="Lines on time", tickformat=".0%", range=[0, 1.05])
    fig.update_xaxes(tickformat="%b %Y")
    return fig


def p_chart(chart: pd.DataFrame) -> go.Figure:
    drift = chart["drift"]
    fig = go.Figure()
    fig.add_scatter(x=chart["month"], y=chart["upper_limit"], name="Upper limit", mode="lines",
                    line={"color": RED, "dash": "dash", "width": 1},
                    hovertemplate="Limit %{y:.2%}<extra></extra>")  # fmt: skip
    fig.add_scatter(x=chart["month"], y=chart["pbar"], name="Average", mode="lines",
                    line={"color": NEUTRAL, "dash": "dot", "width": 1},
                    hovertemplate="Average %{y:.2%}<extra></extra>")  # fmt: skip
    fig.add_scatter(x=chart["month"], y=chart["defect_share"], name="Defect share",
                    mode="lines+markers", line={"color": ACCENT, "width": 2},
                    marker={"size": 9, "color": [RED if d else ACCENT for d in drift]},
                    hovertemplate="%{x|%b %Y}: %{y:.2%}<extra></extra>")  # fmt: skip
    fig.update_yaxes(
        title="Rejected share of inspected units", tickformat=".1%", rangemode="tozero"
    )
    fig.update_xaxes(tickformat="%b %Y")
    return fig


def pareto(curve: pd.DataFrame) -> go.Figure:
    shown = curve.head(PARETO_BARS)
    fig = go.Figure()
    fig.add_bar(x=shown["vendor_name"], y=shown["spend"], name="Spend", marker_color=ACCENT,
                hovertemplate="%{x}: $%{y:,.0f}<extra></extra>")  # fmt: skip
    fig.add_scatter(x=shown["vendor_name"], y=shown["cumulative_share"], name="Running share",
                    yaxis="y2", mode="lines", line={"color": "#7A8B99", "width": 2},
                    hovertemplate="%{y:.1%} of spend<extra></extra>")  # fmt: skip
    fig.update_layout(
        yaxis2={"overlaying": "y", "side": "right", "range": [0, 1.05], "tickformat": ".0%",
                "tickmode": "linear", "dtick": 0.25, "showgrid": False,
                "title": "Running share of spend"},
    )  # fmt: skip
    fig.update_yaxes(title="Spend (USD)", rangemode="tozero", selector={"side": None})
    fig.update_xaxes(tickangle=-40, tickfont={"size": 10})
    return fig


def bars_across(labels, values, axis: str) -> go.Figure:
    """Horizontal bars in dollars, the largest on top when values are sorted ascending."""
    fig = go.Figure()
    fig.add_bar(y=labels, x=values, orientation="h", marker_color=ACCENT,
                hovertemplate="%{y}: $%{x:,.0f}<extra></extra>")  # fmt: skip
    fig.update_xaxes(title=axis, rangemode="tozero")
    return fig


def spend_by_month(frame: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_bar(x=frame["month"], y=frame["spend"], marker_color=ACCENT,
                hovertemplate="%{x|%b %Y}: $%{y:,.0f}<extra></extra>")  # fmt: skip
    fig.update_xaxes(tickformat="%b %Y")
    fig.update_yaxes(title="Spend (USD)", rangemode="tozero")
    return fig


def savings_by_buyer(savings: pd.DataFrame) -> go.Figure:
    """Grouped, never stacked: the two kinds must not read as one number."""
    fig = go.Figure()
    for column, name, color in (
        ("hard_savings", "Hard savings", ACCENT),
        ("cost_avoidance", "Cost avoidance", "#A9B4BE"),
    ):
        fig.add_bar(x=savings["buyer_name"], y=savings[column], name=name, marker_color=color,
                    hovertemplate="%{x}: $%{y:,.0f}<extra>" + name + "</extra>")  # fmt: skip
    fig.update_layout(barmode="group")
    fig.update_yaxes(title="USD", rangemode="tozero")
    return fig


def price_index(prices: pd.DataFrame) -> go.Figure:
    """Price change per part over 12 months."""
    shown = prices.sort_values("price_trend_12m").tail(12)
    colors = [AMBER if v > 0.03 else ACCENT for v in shown["price_trend_12m"]]
    fig = go.Figure()
    fig.add_bar(y=shown["material_name"], x=shown["price_trend_12m"], orientation="h",
                marker_color=colors, hovertemplate="%{y}: %{x:+.1%}<extra></extra>")  # fmt: skip
    fig.update_xaxes(title="Price change over 12 months", tickformat="+.0%")
    return fig
