"""Charts on st.echarts_chart (docs/POLISH.md 3): brand colors, threshold, band, stable keys."""

import json
import re

import pandas as pd
import pytest

from ui import echarts, queries
from ui.palette import INDIGO, INDIGO_50
from ui.text import RED


@pytest.fixture(scope="module")
def history(one_world):
    return queries.lead_time_history(one_world.con, ("100633", "100932"), 12)


NAMES = {"100633": "Orisento Sensing Co., Ltd.", "100932": "Arneses Punta Brava S.A. de C.V."}


def test_the_focus_supplier_is_indigo_and_the_rest_gray(history):
    spec = echarts.on_time_lines(history, NAMES, 0.8)
    json.dumps(spec)  # JSON only: st.echarts_chart takes no JavaScript callbacks
    first, second = spec["series"]
    assert first["lineStyle"]["color"] == INDIGO and second["lineStyle"]["color"] in echarts.GRAYS
    assert [s["name"] for s in spec["series"]] == list(NAMES.values())


def test_the_threshold_is_dashed_red_with_its_label(history):
    line = echarts.on_time_lines(history, NAMES, 0.8)["series"][0]["markLine"]
    assert line["lineStyle"] == {"color": RED, "type": "dashed", "width": 1}
    assert (
        line["data"] == [{"yAxis": 80.0}]
        and "Late supplier below 80%" in line["label"]["formatter"]
    )


def test_the_normal_range_is_an_indigo_50_band_from_the_engine(history):
    area = echarts.lead_time_lines(history, NAMES)["series"][0]["markArea"]
    row = history["normal"].loc["100633"]
    low, high = area["data"][0]
    assert area["itemStyle"]["color"] == INDIGO_50
    assert low["yAxis"] == pytest.approx(
        row["lead_time_before"] - row["lead_time_before_sd"], abs=0.05
    )
    assert high["yAxis"] == pytest.approx(
        row["lead_time_before"] + row["lead_time_before_sd"], abs=0.05
    )


def test_the_scenario_bars_mark_what_changed():
    change = ["saved", "now at risk", ""]
    orders = pd.DataFrame(
        {"AUFNR": ["1", "2", "3"], "before": [2.5e6, 0.0, 1e6], "after": [0.0, 1.2e6, 1e6],
         "change": change}
    )  # fmt: skip
    spec = echarts.scenario_bars(orders)
    json.dumps(spec)
    baseline, scenario = spec["series"]
    assert (
        baseline["itemStyle"]["borderType"] == "dashed" and scenario["itemStyle"]["color"] == INDIGO
    )
    labels = {b["value"]: b.get("label", {}).get("formatter") for b in baseline["data"]}
    assert labels[2.5] == "– saved"
    assert [s.get("label", {}).get("formatter") for s in scenario["data"]] == [
        None,
        "+ now at risk",
        None,
    ]


def test_every_chart_on_echarts_has_a_stable_key():
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    calls = [
        line
        for path in (root / "views").glob("*.py")
        for line in path.read_text("utf-8").splitlines()
    ]
    calls += (root / "ui/drawers.py").read_text("utf-8").splitlines()
    calls += (root / "ui/whatif.py").read_text("utf-8").splitlines()
    drawn = [line for line in calls if "echarts.draw(" in line]
    assert len(drawn) >= 4 and all(re.search(r'key="\w+"', line) for line in drawn)


def test_tooltips_use_number_formats_streamlit_keeps(history):
    """st.echarts_chart drops a tooltip valueFormatter that is not a named or printf format."""
    orders = pd.DataFrame({"AUFNR": ["1"], "before": [1e6], "after": [0.0], "change": ["saved"]})
    specs = [echarts.on_time_lines(history, NAMES, 0.8), echarts.lead_time_lines(history, NAMES),
             echarts.scenario_bars(orders)]  # fmt: skip
    for spec in specs:
        assert re.fullmatch(r"[^%{}]*%\.\d+f[^{}]*", spec["tooltip"]["valueFormatter"])
