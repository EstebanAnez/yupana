"""Metric arithmetic on tiny hand built data with answers worked out by hand."""

import pytest

from engine import metrics, quality, risk
from tests.conftest import day

VENDORS = [
    {"LIFNR": "1", "NAME1": "First", "LAND1": "US", "ORT01": "Erie"},
    {"LIFNR": "2", "NAME1": "Second", "LAND1": "US", "ORT01": "Erie"},
]
PARTS = [
    {"MATNR": "M1", "MAKTX": "Bracket", "MATKL": "CAST"},
    {"MATNR": "M2", "MAKTX": "Gloves", "MATKL": "MRO"},
    {"MATNR": "CAR", "MAKTX": "Car", "MATKL": "VEHC"},
]


def purchases(*lines):
    """Lines as dicts with number, bedat and optionally vendor, part, qty, price, eindt, budat."""
    tables = {"LFA1": VENDORS, "MARA": PARTS, "EKKO": [], "EKPO": [], "EKET": [], "EKBE": []}
    for x in lines:
        part = x.get("part", "M1")
        quantity = x.get("qty", 10)
        key = {"EBELN": str(x["number"]), "EBELP": 10}
        header = {"BSTYP": x.get("type", "F"), "LIFNR": x.get("vendor", "1"), "EKGRP": "N01"}
        dates = {"BEDAT": day(x["bedat"])}
        if x.get("type") == "K":
            dates |= {"KDATB": day(x["bedat"]), "KDATE": day(x["ends"])}
        tables["EKKO"].append({"EBELN": key["EBELN"], **header, **dates})
        tables["EKPO"].append(
            {
                **key,
                "MATNR": part,
                "MATKL": "MRO" if part == "M2" else "CAST",
                "MENGE": quantity,
                "NETPR": float(x.get("price", 5)),
                "PEINH": x.get("per", 1),
                "KONNR": x.get("contract"),
            }
        )
        if "eindt" in x:
            tables["EKET"].append({**key, "ETENR": 1, "EINDT": day(x["eindt"]), "MENGE": quantity})
        if "budat" in x:
            received = x.get("received", quantity)
            tables["EKBE"].append(
                {**key, "VGABE": "1", "BUDAT": day(x["budat"]), "MENGE": received}
            )
    return tables


def test_spend_uses_the_price_unit_and_leaves_out_contracts_and_old_lines(tiny):
    con = tiny(
        **purchases(
            {"number": 1, "bedat": -10, "qty": 200, "price": 50, "per": 100},  # 100
            {"number": 2, "bedat": -20, "qty": 10, "price": 5, "part": "M2"},  # 50, MRO
            {"number": 3, "bedat": -500, "qty": 1000, "price": 5},
            {"number": 4, "bedat": -30, "type": "K", "ends": 100, "qty": 9999},
        )
    )
    assert metrics.spend(con)["spend"][0] == 150
    assert metrics.addressable_spend(con)["addressable_spend"][0] == 100
    assert metrics.spend(con, months=None)["spend"][0] == 5150


def test_spend_under_management_needs_a_contract_or_a_valid_info_record(tiny):
    tables = purchases(
        {"number": 1, "bedat": -10, "contract": "46"},  # 50 on contract
        {"number": 2, "bedat": -10},  # 50, info record valid
        {"number": 3, "bedat": -10},  # 50, info record expired
        {"number": 4, "bedat": -10},  # 50, nothing
    )
    tables["EKPO"][1]["INFNR"] = "I1"
    tables["EKPO"][2]["INFNR"] = "I2"
    tables["EINA_EINE"] = [
        {"INFNR": "I1", "LIFNR": "1", "valid_from": day(-90), "valid_to": day(90)},
        {"INFNR": "I2", "LIFNR": "1", "valid_from": day(-90), "valid_to": day(-30)},
    ]
    assert metrics.spend_under_management(tiny(**tables))["spend_under_management"][0] == 0.5


def test_maverick_spend(tiny):
    con = tiny(
        **purchases(
            {"number": 46, "bedat": -100, "type": "K", "ends": 50, "price": 4},
            {"number": 1, "bedat": -10, "contract": "46", "price": 4},  # on contract
            {"number": 2, "bedat": -10},  # same vendor, contract not referenced: 50
            {"number": 3, "bedat": -10, "vendor": "2", "qty": 20},  # other vendor: 100
            {"number": 4, "bedat": -200, "vendor": "2"},  # before the contract started
        )
    )
    result = metrics.maverick_spend(con).iloc[0]
    assert result["maverick_spend"] == 150
    assert result["paid_above_contract"] == 30


def test_hard_savings_compare_with_the_price_before_the_latest_change(tiny):
    con = tiny(
        **purchases(
            {"number": 1, "bedat": -500, "price": 10},
            {"number": 2, "bedat": -400, "price": 9},  # saves 10, but outside 12 months
            {"number": 3, "bedat": -100, "price": 9},  # baseline 10: saves 10
            {"number": 4, "bedat": -50, "price": 7},  # baseline 9: saves 20
            {"number": 5, "bedat": -20, "price": 8},  # a rise from 7: saves nothing
            {"number": 6, "bedat": -10, "price": 1, "vendor": "2"},  # no history
        )
    )
    assert metrics.hard_savings(con)["hard_savings"][0] == 30
    assert metrics.hard_savings(con, months=None)["hard_savings"][0] == 40


def test_price_error_does_not_create_savings(tiny):
    good = [{"number": n, "bedat": -90 + n, "price": 5} for n in range(1, 6)]
    con = tiny(**purchases(*good, {"number": 6, "bedat": -50, "price": 500},
                           {"number": 7, "bedat": -40, "price": 5}))  # fmt: skip
    assert quality.run_check(con, "price_unit_error").count == 1
    assert metrics.hard_savings(con)["hard_savings"][0] == 0
    assert metrics.spend(con)["spend"][0] == 300


def test_cost_avoidance_counts_each_line_against_one_notice(tiny):
    tables = purchases(
        {"number": 1, "bedat": -80},  # before any notice
        {"number": 2, "bedat": -60},  # first notice: 2 x 10
        {"number": 3, "bedat": -20},  # second notice: 1 x 10
    )
    tables["PRICE_EVENTS"] = [
        {"event_id": e, "LIFNR": "1", "MATNR": "M1", "EKGRP": "N01", "notice_date": day(d),
         "old_price": 5.0, "announced_price": a, "negotiated_price": 5.0}
        for e, d, a in (("A", -70, 7.0), ("B", -30, 6.0))
    ]  # fmt: skip
    assert metrics.cost_avoidance(tiny(**tables), by="buyer")["cost_avoidance"][0] == 30


def test_ppv_and_price_spread_and_price_trend(tiny):
    tables = purchases(
        {"number": 1, "bedat": -10, "price": 6},
        {"number": 2, "bedat": -20, "price": 5, "vendor": "2"},
        {"number": 3, "bedat": -400, "price": 4},
    )
    tables["STD_COST"] = [
        {"MATNR": "M1", "year": 2026, "std_price": 5.0},
        {"MATNR": "M1", "year": 2025, "std_price": 1.0},
    ]
    con = tiny(**tables)
    assert metrics.ppv(con)["ppv"][0] == 10
    spread = metrics.price_spread(con).iloc[0]
    assert spread["price_spread"] == pytest.approx(0.2)
    assert (spread["cheapest_vendor"], spread["dearest_vendor"]) == ("2", "1")
    trend = metrics.price_trend_12m(con)
    assert list(trend["LIFNR"]) == ["1"]
    assert trend["price_trend_12m"][0] == pytest.approx(0.5)


def test_delivery_metrics(tiny):
    con = tiny(
        **purchases(
            {"number": 1, "bedat": -60, "eindt": -40, "budat": -40},  # on time, in full, 20 days
            {"number": 2, "bedat": -60, "eindt": -40, "budat": -30},  # late, in full, 30 days
            {"number": 3, "bedat": -60, "eindt": -40, "budat": -50, "qty": 100, "received": 97},
            {"number": 4, "bedat": -60, "eindt": -40, "budat": -70},  # before the PO: no timing
            {"number": 5, "bedat": -60, "budat": -45},  # no promise: 15 days, no on time
            {"number": 6, "bedat": -60, "eindt": -40},  # not received
        )
    )
    assert metrics.on_time(con)["on_time"][0] == pytest.approx(2 / 3)
    assert metrics.in_full(con)["in_full"][0] == pytest.approx(4 / 5)
    assert metrics.otif(con)["otif"][0] == pytest.approx(1 / 3)
    lead = metrics.lead_time(con).iloc[0]
    assert (lead["lead_time"], lead["received_lines"]) == (18.75, 4)


def test_lead_time_trend_and_variability(tiny):
    con = tiny(
        **purchases(
            {"number": 1, "bedat": -600, "budat": -500},  # too old to count
            {"number": 2, "bedat": -300, "budat": -290},  # before: 10 days
            {"number": 3, "bedat": -200, "budat": -180},  # before: 20 days
            {"number": 4, "bedat": -40, "budat": -20},  # recent: 20 days
        )
    )
    assert metrics.lead_time_trend(con)["lead_time_trend"][0] == pytest.approx(20 / 15 - 1)
    # Lead times 10, 20, 20: mean 50 / 3, sample standard deviation 5.7735.
    variability = metrics.lead_time_variability(con)["lead_time_variability"][0]
    assert variability == pytest.approx(5.7735 / (50 / 3), rel=1e-4)


def test_defects_and_p_chart(tiny):
    tables = purchases(
        {"number": 1, "bedat": -80, "budat": -70, "qty": 1000},
        {"number": 2, "bedat": -40, "budat": -35, "qty": 1000},
        {"number": 3, "bedat": -20, "budat": -5, "qty": 1000},
    )
    tables["QALS"] = [
        {"PRUEFLOS": str(n), "EBELN": str(n), "EBELP": 10, "LIFNR": "1", "MATNR": "M1",
         "LOSMENGE": 1000, "rejected_qty": rejected}
        for n, rejected in ((1, 5), (2, 5), (3, 50))
    ]  # fmt: skip
    con = tiny(**tables)
    assert metrics.defect_ppm(con)["defect_ppm"][0] == pytest.approx(20000)
    chart = metrics.defect_p_chart(con)
    # pbar = 60 / 3000 = 0.02, limit = 0.02 + 3 * sqrt(0.02 * 0.98 / 1000) = 0.03328
    assert chart["upper_limit"].tolist() == pytest.approx([0.03328] * 3, abs=1e-5)
    assert chart["drift"].tolist() == [False, False, True]


@pytest.mark.parametrize(
    ("ends", "status"), [(-1, "none"), (0, "expiring"), (90, "expiring"), (91, "active")]
)
def test_contract_status(tiny, ends, status):
    con = tiny(**purchases({"number": 46, "bedat": -200, "type": "K", "ends": ends}))
    vendors = metrics.contract_status(con).set_index("LIFNR")["contract_status"]
    assert vendors.to_dict() == {"1": status, "2": "none"}


def test_supplier_concentration(tiny):
    con = tiny(**purchases({"number": 1, "bedat": -10, "qty": 30},
                           {"number": 2, "bedat": -10, "qty": 10, "vendor": "2"}))  # fmt: skip
    result = metrics.supplier_concentration(con).iloc[0]
    assert (result["supplier_concentration"], result["top_vendors"]) == (0.75, 1)


def test_unknown_dimension_is_refused(one_world):
    with pytest.raises(ValueError, match="Unknown dimension"):
        metrics.spend(one_world.con, by="LIFNR; DROP TABLE x")


def test_order_risk_allocates_stock_then_open_pos_in_start_date_order(tiny):
    tables = purchases(
        # The vendor's last receipts: 0 and 5 days late, so 3 days are added to every promise.
        {"number": 1, "bedat": -60, "eindt": -40, "budat": -40},
        {"number": 2, "bedat": -60, "eindt": -40, "budat": -35},
        {"number": 3, "bedat": -30, "eindt": 9, "qty": 50},  # expected day 12: helps from order C
        {"number": 4, "bedat": -30, "eindt": -2, "qty": 500},  # overdue: no cover
        {"number": 5, "bedat": -30, "qty": 500},  # no schedule line: no cover
    )
    tables["MARD"] = [{"MATNR": "M1", "WERKS": "NL01", "LABST": 100}]
    starts = {"A": (2, 80), "B": (10, 50), "C": (12, 20), "D": (20, 10), "E": (40, 999)}
    tables["AFKO"] = [
        {"AUFNR": a, "MATNR": "CAR", "GSTRP": day(d), "PSMNG": 2} for a, (d, _) in starts.items()
    ]
    tables["RESB"] = [
        {"AUFNR": a, "MATNR": "M1", "BDMNG": q, "BDTER": day(d)} for a, (d, q) in starts.items()
    ]
    tables["STD_COST"] = [{"MATNR": "CAR", "year": 2026, "std_price": 1000.0}]
    con = tiny(**tables)

    # Running need after A, B, C, D: 80, 130, 150, 160. Supply: 100 until day 12, then 150.
    # So B is 30 short, C is just covered and D is 10 short. E starts after 30 days.
    found = risk.production_order_risk(con)
    assert dict(zip(found["AUFNR"], found["short_qty"], strict=True)) == {"B": 30, "D": 10}
    first = found.iloc[0]
    assert (first["open_qty"], first["overdue_qty"], first["no_schedule_qty"]) == (50, 500, 500)
    assert first["usual_delay"] == 3
    assert first["reasons"] == ["late_supplier", "no_contract"]
    summary = risk.risk_summary(con)
    assert list(summary["AUFNR"]) == ["B", "D", "A", "C"]
    assert summary["value_at_risk"].sum() == 4000


def test_months_use_the_order_date_for_spend_and_the_receipt_date_for_otif(tiny):
    con = tiny(**purchases({"number": 1, "bedat": -60, "eindt": -10, "budat": -10}))
    assert str(metrics.spend(con, by="month")["month"][0])[:10] == "2026-04-01"
    assert str(metrics.otif(con, by="month")["month"][0])[:10] == "2026-06-01"


def test_contract_status_by_material_only_covers_parts_on_the_contract(tiny):
    con = tiny(
        **purchases(
            {"number": 46, "bedat": -200, "type": "K", "ends": 200},
            {"number": 1, "bedat": -10, "contract": "46"},
            {"number": 2, "bedat": -10, "part": "M2"},
        )
    )
    status = metrics.contract_status(con, by="material").set_index("MATNR")["contract_status"]
    assert status.to_dict() == {"M1": "active", "M2": "none"}


def test_vendor_price_trend_is_weighted_by_recent_spend(tiny):
    con = tiny(
        **purchases(
            {"number": 1, "bedat": -400, "price": 10},
            {"number": 2, "bedat": -10, "price": 11, "qty": 300},  # +10 percent on 3300
            {"number": 3, "bedat": -400, "price": 10, "part": "M2"},
            {"number": 4, "bedat": -10, "price": 15, "part": "M2", "qty": 20},  # +50 percent on 300
        )
    )
    trend = metrics.price_trend_12m(con, by="vendor")["price_trend_12m"][0]
    assert trend == pytest.approx((0.1 * 3300 + 0.5 * 300) / 3600)


@pytest.mark.parametrize(("bad_month", "flagged"), [(-80, False), (-70, True), (-5, True)])
def test_only_the_current_and_two_previous_months_count_as_drift(tiny, bad_month, flagged):
    """Today is June 15: a bad March (80 days ago) is over, a bad April still counts."""
    lots = {1: -120, 2: bad_month}
    tables = purchases(
        *({"number": n, "bedat": d - 5, "budat": d, "qty": 1000} for n, d in lots.items())
    )
    tables["QALS"] = [
        {"PRUEFLOS": str(n), "EBELN": str(n), "EBELP": 10, "LIFNR": "1", "MATNR": "M1",
         "LOSMENGE": 1000, "rejected_qty": 50 if n == 2 else 1}
        for n in lots
    ]  # fmt: skip
    assert (len(metrics.drifting_vendors(tiny(**tables))) == 1) is flagged


def test_short_part_without_open_pos_belongs_to_the_last_vendor_that_delivered(tiny):
    tables = purchases(
        {"number": 1, "bedat": -60, "budat": -40, "vendor": "2"},
        {"number": 2, "bedat": -30, "eindt": -2, "qty": 70},  # newer, overdue, never delivered
    )
    tables["AFKO"] = [{"AUFNR": "A", "MATNR": "CAR", "GSTRP": day(5), "PSMNG": 1}]
    tables["RESB"] = [{"AUFNR": "A", "MATNR": "M1", "BDMNG": 4, "BDTER": day(5)}]
    found = risk.production_order_risk(tiny(**tables))
    assert found[["LIFNR", "short_qty", "open_qty", "overdue_qty"]].values.tolist() == [
        ["2", 4, 0, 70]
    ]


def test_only_keeps_the_given_keys_and_refuses_anything_else(tiny):
    con = tiny(
        **purchases(
            {"number": 1, "bedat": -10},
            {"number": 2, "bedat": -10, "vendor": "2"},
            {"number": 3, "bedat": -10, "vendor": "2", "part": "M2"},
        )
    )
    assert metrics.spend(con, only={"vendor": ["2"]})["spend"][0] == 100
    assert metrics.spend(con, only={"vendor": ["2"], "category": ["CAST"]})["spend"][0] == 50
    assert metrics.spend(con, only={"vendor": []})["spend"][0] == 150
    with pytest.raises(ValueError, match="Unexpected vendor key"):
        metrics.spend(con, only={"vendor": ["2') OR true --"]})


def test_results_carry_their_sql(tiny):
    con = tiny(**purchases({"number": 1, "bedat": -10}))
    sql = metrics.spend(con, by="vendor").attrs["sql"]
    assert con.execute(sql).df()["spend"][0] == 50


def test_on_time_trend_leaves_out_the_months_in_between(tiny):
    def line(number, received, late):
        return {
            "number": number,
            "bedat": received - 30,
            "eindt": received - late,
            "budat": received,
        }

    con = tiny(**purchases(line(1, -300, 0), line(2, -250, 0), line(3, -120, 5), line(4, -20, 5)))
    trend = metrics.on_time_trend(con).iloc[0]
    assert (trend["on_time_before"], trend["on_time_recent"]) == (1, 0)
