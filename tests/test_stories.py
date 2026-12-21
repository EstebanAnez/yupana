"""One test per planted story in docs/SPEC.md section 2, each through the engine on clean views."""

import pytest

from engine import metrics, quality


def row(frame, **match):
    for column, value in match.items():
        frame = frame[frame[column] == value]
    assert len(frame) == 1
    return frame.iloc[0]


def top_vendors(con, count=10):
    return list(metrics.spend(con, by="vendor")["LIFNR"][:count])


def test_story_1_three_of_the_top_10_vendors_have_no_agreement(world):
    top = top_vendors(world.con)
    status = metrics.contract_status(world.con)
    without_contract = set(status[status["contract_status"] == "none"]["LIFNR"])
    with_info_record = set(
        world.con.sql("SELECT DISTINCT LIFNR FROM clean_EINA_EINE").df()["LIFNR"]
    )
    gap = [v for v in top if v in without_contract and v not in with_info_record]
    assert sorted(gap) == world.planted["contract_gap"]


def test_story_2_battery_contract_expires_while_prices_drift_up(world):
    vendor = world.planted["expiring_battery"]
    status = row(metrics.contract_status(world.con), LIFNR=vendor)
    assert status["contract_status"] == "expiring"
    assert status["days_left"] == 45
    trend = metrics.price_trend_12m(world.con, by="vendor")
    assert 0.05 <= row(trend, LIFNR=vendor)["price_trend_12m"] <= 0.07
    assert trend["LIFNR"].iloc[0] == vendor  # the steepest rise of all vendors


def test_story_3_two_buyers_deliver_savings_and_one_mostly_avoids_cost(world):
    hard = metrics.hard_savings(world.con, by="buyer").set_index("EKGRP")["hard_savings"]
    avoided = metrics.cost_avoidance(world.con, by="buyer").set_index("EKGRP")["cost_avoidance"]
    stars = world.planted["star_buyers"]
    assert set(hard.nlargest(2).index) == set(stars)
    assert hard[stars].sum() / hard.sum() > 0.60
    buyer = world.planted["avoidance_buyer"]
    assert avoided[buyer] / (avoided[buyer] + hard[buyer]) > 0.80
    assert avoided.idxmax() == buyer
    assert hard[buyer] < hard[stars].min()


def test_story_4_fasteners_are_split_with_a_wide_price_spread(world):
    vendors = metrics.spend(world.con, by=["category", "vendor"])
    vendors = vendors[vendors["MATKL"] == "FAST"]["LIFNR"]
    assert sorted(vendors) == world.planted["fast_vendors"]
    assert len(vendors) == 9
    spread = metrics.price_spread(world.con)
    assert spread["MATKL"].iloc[0] == "FAST"
    assert 0.30 <= spread["price_spread"].iloc[0] <= 0.36


def test_story_5_late_sensor_vendor_puts_exactly_these_builds_at_risk(world):
    con, planted = world.con, world.planted
    sensor = planted["late_sensor"]

    recent = metrics.on_time(con, by="vendor", days=90)
    assert 0.65 <= row(recent, LIFNR=sensor)["on_time"] <= 0.75
    assert (recent[recent["LIFNR"] != sensor]["on_time"] >= 0.80).all()
    before = con.sql(f"""
        SELECT avg(on_time::INT) FROM delivery_lines
        WHERE LIFNR = '{sensor}' AND BUDAT BETWEEN as_of() - 455 AND as_of() - 181
    """).fetchall()[0][0]
    assert 0.93 <= before <= 0.97

    trend = metrics.lead_time_trend(con)
    assert 0.25 <= row(trend, LIFNR=sensor)["lead_time_trend"] <= 0.35
    assert (trend[trend["LIFNR"] != sensor]["lead_time_trend"] <= 0.20).all()
    assert sensor in planted["contract_gap"]
    assert sensor in top_vendors(con)

    summary = world.risk_summary
    at_risk = summary[summary["at_risk"]]
    assert sorted(at_risk["AUFNR"]) == sorted(planted["at_risk_orders"])
    assert len(at_risk) == 5
    assert at_risk["MATNR"].str.startswith("VEHC").all()
    for order in at_risk.itertuples():
        expected = ["late_supplier", "lead_time_rising", "no_contract"]
        if order.AUFNR in planted["harness_orders"]:
            expected.insert(2, "quality_drift")
        assert order.reasons == expected
        assert order.value_at_risk > 0
    assert (summary[~summary["at_risk"]]["value_at_risk"] == 0).all()


def test_story_5_reasons_belong_to_the_vendor_of_the_short_part(world):
    risk = world.order_risk
    radar = risk[risk["MATNR"] == world.planted["radar_part"]]
    harness = risk[risk["MATNR"] == world.planted["harness_part"]]
    assert len(radar) + len(harness) == len(risk)
    assert set(radar["LIFNR"]) == {world.planted["late_sensor"]}
    assert set(harness["LIFNR"]) == {world.planted["drift_harness"]}
    assert sorted(harness["AUFNR"]) == sorted(world.planted["harness_orders"])
    assert all(reasons == ["quality_drift"] for reasons in harness["reasons"])
    # A radar PO is promised in time for the last order and only misses with the usual delay.
    last = radar.iloc[-1]
    assert last["next_promised"] <= last["need_date"] < last["next_expected"]


def test_story_5_other_parts_are_saved_by_open_pos(world):
    """The parts planted to depend on an open PO are not at risk, though stock alone is short."""
    parts = world.planted["covered_by_open_po"]
    assert len(parts) >= 8
    needs = world.con.sql("""
        SELECT r.MATNR, sum(r.BDMNG) > any_value(s.LABST) AS stock_is_short
        FROM RESB r JOIN AFKO o USING (AUFNR) JOIN MARD s ON s.MATNR = r.MATNR
        WHERE o.GSTRP BETWEEN as_of() AND as_of() + 30 GROUP BY r.MATNR
    """).df()
    assert needs[needs["MATNR"].isin(parts)]["stock_is_short"].all()
    assert not set(parts) & set(world.order_risk["MATNR"])


def test_story_6_one_harness_vendor_drifts_out_of_control(world):
    drifting = metrics.drifting_vendors(world.con)
    assert set(drifting["LIFNR"]) == {world.planted["drift_harness"]}
    assert (drifting["defect_share"] > drifting["upper_limit"]).all()


def test_story_7_maverick_lines_skip_a_cheaper_contract(world):
    lines = metrics.maverick_lines(world.con)
    found = sorted([e, int(p)] for e, p in zip(lines["EBELN"], lines["EBELP"], strict=True))
    assert found == sorted(world.planted["maverick_lines"])
    assert (lines["price"] > lines["contract_price"]).all()
    assert not lines["preferred_flag"].any()
    total = metrics.maverick_spend(world.con)["maverick_spend"][0]
    assert total == pytest.approx(lines["spend"].sum())


def test_story_8_merging_the_duplicate_moves_it_into_the_top_5(world):
    rank = quality.duplicate_vendor_rank(world.con)
    assert (rank["rank_before"] > 10).all()
    assert (rank["rank_after"] <= 5).all()
    assert world.planted["golden_vendor"] in top_vendors(world.con, 5)


def test_story_8_would_distort_the_other_stories_on_raw_data(one_world):
    """The clean views matter: the raw fastener spread is absurd because of the price errors."""
    raw = one_world.con.sql("""
        SELECT max(p.NETPR) / min(p.NETPR) - 1 FROM EKPO p JOIN EKKO k USING (EBELN)
        WHERE k.BSTYP = 'F' AND p.MATKL = 'FAST' AND k.BEDAT > as_of() - INTERVAL 12 MONTH
        GROUP BY p.MATNR ORDER BY 1 DESC LIMIT 1
    """).fetchall()[0][0]
    assert raw > 50
