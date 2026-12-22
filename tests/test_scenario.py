"""What-if scenarios (docs/POLISH.md 2): the same engine on changed inputs, never a copy of it."""

from datetime import timedelta

import pandas as pd
import pytest

from engine import risk
from engine import scenario as sc
from engine.scenario import Scenario


@pytest.fixture(scope="module")
def con(one_world):
    return one_world.con


@pytest.fixture(scope="module")
def baseline(con):
    return risk.risk_summary(con)


def _open_vendors(con) -> list[str]:
    found = con.sql(f"SELECT DISTINCT LIFNR FROM ({risk.UNRECEIVED}) WHERE state = 'open'")
    return sorted(v for (v,) in found.fetchall())


def test_a_zero_scenario_is_the_baseline_exactly(con, baseline):
    vendor = _open_vendors(con)[0]
    part = risk.production_order_risk(con)["MATNR"].iloc[0]
    zero = Scenario(delay=((vendor, 0),), stock=((part, 0),), expedite_cost=5000)
    assert zero.empty and zero == sc.BASELINE and zero.text() == ""
    pd.testing.assert_frame_equal(risk.risk_summary(con, scenario=zero), baseline)
    details, plain = risk.production_order_risk(con, zero), risk.production_order_risk(con)
    assert details.attrs["sql"] == plain.attrs["sql"], "the same SQL, not a copy"
    result = sc.run(con, zero, baseline)
    assert result.before == result.after and result.added == result.saved == 0


def test_more_delay_never_lowers_the_number_at_risk(con):
    grew = False
    for vendor in _open_vendors(con)[:12]:
        before = set()
        last = (0, 0.0)
        for days in (0, 5, 10, 15, 20, 30):
            summary = risk.risk_summary(con, scenario=Scenario(delay=((vendor, days),)))
            at_risk = set(summary.loc[summary["at_risk"], "AUFNR"])
            totals = (len(at_risk), float(summary["value_at_risk"].sum()))
            assert at_risk >= before, f"{vendor} +{days} days saved an order"
            assert totals[0] >= last[0] and totals[1] >= last[1] - 1e-6
            grew |= totals[0] > last[0] and days > 0
            before, last = at_risk, totals
    assert grew, "some delay adds an order, so the test can fail"


def test_expediting_the_blocking_po_takes_the_order_off_the_list(con, baseline, one_world):
    details = risk.production_order_risk(con)
    one_part = details.groupby("AUFNR")["MATNR"].nunique()
    order = next(a for a in baseline.loc[baseline["at_risk"], "AUFNR"] if one_part.get(a) == 1)
    row = details[details["AUFNR"] == order].iloc[0]
    lines = risk.unreceived_lines(con, [row.MATNR])
    blocking = lines[(lines["state"] == "open") & (lines["MENGE"] >= row.short_qty)].iloc[0]
    tomorrow = one_world.as_of + timedelta(days=1)
    plan = Scenario(expedite=((blocking.EBELN, int(blocking.EBELP), tomorrow),), expedite_cost=1)
    result = sc.run(con, plan, baseline)
    changed = result.orders.set_index("AUFNR")
    assert changed.loc[order, "change"] == "saved" and not changed.loc[order, "at_risk_after"]
    assert result.after[0] < result.before[0] and result.added == 0


def test_quality_back_to_normal_clears_the_reason_but_not_the_shortage(con, baseline):
    details = risk.production_order_risk(con)
    drifting = details[details["reasons"].map(lambda r: "quality_drift" in r)]
    vendor = drifting["LIFNR"].iloc[0]
    result = sc.run(con, Scenario(quality=(vendor,)), baseline)
    assert result.reasons_cleared == drifting["AUFNR"].nunique()
    assert result.after == result.before, "the part is still short"


def test_safety_stock_covers_the_short_part(con, baseline):
    details = risk.production_order_risk(con)
    part = details.groupby("MATNR")["short_qty"].sum().idxmax()
    plan = Scenario(stock=((part, int(sc.params()["max_safety_stock"])),))
    result = sc.run(con, plan, baseline)
    only_this = details.groupby("AUFNR")["MATNR"].agg(set)
    covered = {a for a, parts in only_this.items() if parts == {part}}
    assert covered and covered <= set(
        result.orders.loc[result.orders["change"] == "saved", "AUFNR"]
    )


def test_running_and_saving_scenarios_never_change_the_baseline(con, baseline):
    vendor = _open_vendors(con)[0]
    for plan in (Scenario(delay=((vendor, 30),)), Scenario(quality=("100932",))):
        sc.run(con, plan, baseline)
    pd.testing.assert_frame_equal(risk.risk_summary(con), baseline)


def test_the_url_text_round_trips_and_ignores_what_it_cannot_read(one_world):
    day = one_world.as_of + timedelta(days=3)
    plan = Scenario(
        delay=(("100633", 10),), expedite=(("4500002911", 10, day),), expedite_cost=12_800,
        quality=("100932",), stock=(("SENS-0001", 50),),
    )  # fmt: skip
    assert Scenario.from_text(plan.text()) == plan
    assert Scenario.from_text("d100633.99").delay == (("100633", 30),), "held to the limit"
    for bad in ("d1';DROP", "sSENS-0001.50'--", "e1.2.20271340.5", "x", "", "~~"):
        assert Scenario.from_text(bad).empty, bad
    assert "'" not in Scenario(delay=(("1'", 5),)).expected_sql("u.EINDT")


def test_the_scenario_tab_totals_are_live_formulas(con, baseline):
    from sheets import export
    from tests.fake_sheets import FakeClient

    vendor = risk.production_order_risk(con)["LIFNR"].iloc[0]
    part = risk.production_order_risk(con)["MATNR"].iloc[0]
    result = sc.run(con, Scenario(delay=((vendor, 30),), stock=((part, 200),)), baseline)
    rows = export.scenario_rows(result.orders, "delay +30 d", 0)
    assert rows[3][1].startswith("=COUNTIFS(") and rows[4][2].startswith("=SUM(")
    client = FakeClient()
    book = export.send_scenario(client, result.orders, "delay +30 d", 0)
    shown = book.worksheet(export.SCENARIO).get_all_values()
    assert [float(shown[3][1]), float(shown[3][2])] == [result.before[0], result.after[0]]
    assert float(shown[4][2]) == pytest.approx(result.after[1], abs=0.01)
