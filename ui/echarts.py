"""Charts on st.echarts_chart (docs/POLISH.md 3): they follow the theme and animate when the data
changes. Each has a stable key, so a rerun with the same data does not replay its entrance.

Colors follow docs/BRAND.md: the focus series Indigo, the rest gray, a threshold dashed red with a
label, a normal range as an Indigo 50 band. Every number in a spec comes from the engine.
"""

import pandas as pd
import streamlit as st

from ui.palette import HEADING, INDIGO, INDIGO_50, INDIGO_200, INDIGO_400, NIGHT
from ui.text import RED

GREEN = "#1E7B34"  # "saved", the OK green of the severity words
ENTRANCE_MS = 1200  # a line draws in once
UPDATE_MS = 350  # values move to their new place when a control changes the data


def draw(spec: dict, title: str, key: str, height: int = 320) -> None:
    """Show a chart in a card. The title states the finding, not the topic."""
    spec = {
        "animationDuration": ENTRANCE_MS,
        "animationDurationUpdate": UPDATE_MS,
        "textStyle": {"fontFamily": "Inter, sans-serif"},
        **spec,
        "title": {
            "text": title,
            "left": 0,
            "top": 0,
            "textStyle": {
                "fontFamily": f"{HEADING}, sans-serif".replace("'", ""),
                "fontSize": 17,
                "fontWeight": 600,
                "color": NIGHT,
            },
        },  # fmt: skip
    }
    with st.container(border=True):
        st.echarts_chart(spec, key=key, height=height, alt=title)


def _label(words: str, color: str) -> dict:
    return {"show": True, "position": "right", "color": color, "fontWeight": 600,
            "formatter": words}  # fmt: skip


def scenario_bars(orders: pd.DataFrame) -> dict:
    """Value at risk by order: the baseline as a dashed outline, the scenario filled Indigo, and
    "now at risk" or "saved" beside the orders that changed. Values in $M, from the engine."""
    names = list(orders["AUFNR"])[::-1]  # the first order on top
    rows = orders.iloc[::-1]
    baseline, scenario = [], []
    for before, after, change in zip(rows["before"], rows["after"], rows["change"], strict=True):
        was, now = {"value": round(before / 1e6, 2)}, {"value": round(after / 1e6, 2)}
        if change == "saved":  # the label sits after the dashed outline that is left
            was["label"] = _label("– saved", GREEN)
        elif change == "now at risk":
            now["label"] = _label("+ now at risk", RED)
        baseline.append(was)
        scenario.append(now)
    return {
        "grid": {"left": 8, "right": 120, "top": 48, "bottom": 8, "containLabel": True},
        "legend": {
            "right": 0,
            "top": 2,
            "data": ["baseline", "scenario"],
            "textStyle": {"color": NIGHT},
        },  # fmt: skip
        "tooltip": {
            "trigger": "axis",
            "axisPointer": {"type": "shadow"},
            "valueFormatter": "$%.2fM",
        },  # fmt: skip
        "xAxis": {
            "type": "value",
            "axisLabel": {"formatter": "${value}M", "color": INDIGO_400},
            "splitLine": {"lineStyle": {"color": INDIGO_50}},
        },  # fmt: skip
        "yAxis": {
            "type": "category",
            "data": names,
            "axisLabel": {"fontFamily": "JetBrains Mono, monospace", "color": NIGHT},
            "axisTick": {"show": False},
        },  # fmt: skip
        "series": [
            {
                "name": "baseline",
                "type": "bar",
                "data": baseline,
                "barWidth": 22,
                "itemStyle": {
                    "color": "rgba(0,0,0,0)",
                    "borderColor": INDIGO_200,
                    "borderType": "dashed",
                    "borderWidth": 1.5,
                },
                "z": 1,
            },
            {
                "name": "scenario",
                "type": "bar",
                "data": scenario,
                "barWidth": 22,
                "barGap": "-100%",
                "itemStyle": {"color": INDIGO, "borderRadius": 3},
                "z": 2,
            },
        ],  # fmt: skip
    }


# docs/BRAND.md: the focus series Indigo, the others gray, in this order.
GRAYS = ["#A9B4BE", "#7A8B99", "#C5CDD4", INDIGO_200]


def _lines(frame: pd.DataFrame, names: dict[str, str], column: str, scale: float) -> list[dict]:
    series = []
    first = next(iter(names))
    for (lifnr, name), color in zip(names.items(), [INDIGO, *GRAYS], strict=False):
        rows = frame[frame["LIFNR"] == lifnr]
        points = [[pd.Timestamp(m).date().isoformat(), round(float(v) * scale, 1)]
                  for m, v in zip(rows["month"], rows[column], strict=True)]  # fmt: skip
        series.append(
            {
                "name": name,
                "type": "line",
                "data": points,
                "symbolSize": 6,
                "z": 3 if lifnr == first else 2,
                "lineStyle": {"color": color, "width": 2.6 if lifnr == first else 2},
                "itemStyle": {"color": color},
            }  # fmt: skip
        )
    return series


def _frame(
    axis_name: str, unit: str, tip: str, series: list[dict], top: float | None = None
) -> dict:
    """`tip` is the tooltip's printf number format: Streamlit ignores any other kind."""
    y = {"type": "value", "name": axis_name, "nameLocation": "middle", "nameGap": 42, "min": 0,
         "axisLabel": {"formatter": "{value}" + unit, "color": INDIGO_400},
         "splitLine": {"lineStyle": {"color": INDIGO_50}}}  # fmt: skip
    if top is not None:
        y["max"] = top
    return {
        "grid": {"left": 32, "right": 16, "top": 64, "bottom": 8, "containLabel": True},
        "legend": {"top": 26, "right": 0, "textStyle": {"color": NIGHT}},
        "tooltip": {"trigger": "axis", "valueFormatter": tip},
        "xAxis": {"type": "time", "axisLabel": {"formatter": "{MMM} {yyyy}", "color": INDIGO_400}},
        "yAxis": y,
        "series": series,
    }


def on_time_lines(history: dict, names: dict[str, str], limit: float) -> dict:
    """Monthly share of lines on time per supplier, with the late supplier threshold dashed red."""
    series = _lines(history["on_time"], names, "on_time", 100)
    if series:
        series[0]["markLine"] = {
            "symbol": "none", "silent": True,
            "lineStyle": {"color": RED, "type": "dashed", "width": 1},
            "label": {"formatter": f"Late supplier below {limit:.0%}", "color": RED,
                      "position": "insideStartBottom"},
            "data": [{"yAxis": round(limit * 100, 1)}],
        }  # fmt: skip
    return _frame("Lines on time", "%", "%.1f%%", series, top=100)


def lead_time_lines(history: dict, names: dict[str, str]) -> dict:
    """Monthly mean lead time per supplier, with the first supplier's normal range as a band."""
    series = _lines(history["lead_time"], names, "lead_time", 1)
    first, normal = next(iter(names)), history["normal"]
    if series and first in normal.index:
        row = normal.loc[first]
        low = row["lead_time_before"] - row["lead_time_before_sd"]
        high = row["lead_time_before"] + row["lead_time_before_sd"]
        series[0]["markArea"] = {
            "silent": True, "itemStyle": {"color": INDIGO_50},
            "label": {"formatter": f"Normal range, {names[first]}: {low:.0f} to {high:.0f} days",
                      "position": [4, -16], "color": INDIGO_400},
            "data": [[{"yAxis": round(float(low), 1)}, {"yAxis": round(float(high), 1)}]],
        }  # fmt: skip
    return _frame("Lead time (days)", "", "%.0f days", series)
