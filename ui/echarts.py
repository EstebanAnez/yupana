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
            "valueFormatter": "${value}M",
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
