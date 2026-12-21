"""The ready made tables the analyst reads give the same numbers as the engine and the pages."""

import pandas as pd
import pytest

from engine import metrics, quality

LAST_YEAR = "> as_of() - INTERVAL 12 MONTH"
TOTALS = {
    "spend": ("sum(spend)", "spend_lines", "BEDAT"),
    "addressable_spend": ("sum(spend) FILTER (addressable)", "spend_lines", "BEDAT"),
    "hard_savings": ("sum(hard_savings)", "savings_lines", "BEDAT"),
    "cost_avoidance": ("sum(cost_avoidance)", "avoidance_lines", "BEDAT"),
    "maverick_spend": ("sum(spend)", "maverick_lines", "BEDAT"),
    "ppv": ("sum(ppv)", "ppv_lines", "BEDAT"),
    "on_time": ("avg(on_time::INT)", "receipt_lines", "received_on"),
    "in_full": ("avg(in_full::INT)", "receipt_lines", "received_on"),
    "otif": ("avg(otif::INT)", "receipt_lines", "received_on"),
    "lead_time": ("avg(lead_time)", "receipt_lines", "received_on"),
    "defect_ppm": ("1e6 * sum(rejected_qty) / sum(LOSMENGE)", "inspection_lots", "BUDAT"),
}


def one(world, sql: str):
    return world.con.execute(sql).fetchall()[0][0]


@pytest.mark.parametrize("name", TOTALS)
def test_lines_add_up_to_the_metric(one_world, name):
    value, table, date = TOTALS[name]
    sql = f"SELECT {value} FROM {table} WHERE {date} {LAST_YEAR} AND {date} <= as_of()"
    engine = getattr(metrics, name)(one_world.con)[name].iloc[0]
    assert float(one(one_world, sql)) == pytest.approx(float(engine), rel=1e-9)


def test_concentration_can_be_read_from_the_supplier_table(one_world):
    share = one(
        one_world,
        "SELECT sum(spend_12m) FILTER (top_20_percent) / sum(spend_12m) FROM vendor_facts",
    )
    engine = metrics.supplier_concentration(one_world.con).iloc[0]
    assert share == pytest.approx(engine["supplier_concentration"])
    top = one(one_world, "SELECT count(*) FILTER (top_20_percent) FROM vendor_facts")
    assert top == engine["top_vendors"]


def test_supplier_price_trend_is_the_engine_value(one_world):
    engine = metrics.price_trend_12m(one_world.con, by="vendor").set_index("LIFNR")
    table = one_world.con.execute("SELECT LIFNR, price_trend_12m FROM vendor_facts").df()
    pd.testing.assert_series_equal(
        table.set_index("LIFNR")["price_trend_12m"].dropna().sort_index(),
        engine["price_trend_12m"].dropna().sort_index(),
    )


def test_every_part_with_stock_or_need_is_listed_once_with_its_name(one_world):
    table = one_world.con.execute("SELECT * FROM stock_facts").df()
    parts = set(metrics.safety_stock(one_world.con)["MATNR"])
    parts |= set(metrics.stock_cover_days(one_world.con)["MATNR"])
    assert table["MATNR"].is_unique and set(table["MATNR"]) == parts
    assert table["material_name"].notna().all()


def test_names_instead_of_codes(one_world):
    names = {n for (n,) in one_world.con.execute("SELECT NAME1 FROM clean_vendors").fetchall()}
    spreads = one_world.con.execute("SELECT * FROM price_spreads").df()
    assert set(spreads["cheapest_vendor"]) | set(spreads["dearest_vendor"]) <= names
    reasons = one_world.con.execute("SELECT negotiation_reasons FROM vendor_facts").df()
    assert not reasons["negotiation_reasons"].str.contains("_").any()


def test_the_health_row_counts_each_line_once(one_world):
    engine = quality.data_health_score(one_world.con)
    row = one_world.con.execute("SELECT * FROM data_health").df().iloc[0]
    assert row["flagged_lines"] == engine["flagged_lines"]
    assert row["score"] == pytest.approx(engine["score"])
    twice = one(one_world, "SELECT sum(spend_at_stake) FROM flagged_records")
    assert twice >= row["spend_at_stake"]


def test_orders_and_their_open_supply_match_the_sap_tables(one_world):
    """Written again from the clean tables, so the engine and this query have to agree."""
    late = """SELECT LIFNR FROM delivery_lines WHERE BUDAT > as_of() - 90 AND on_time IS NOT NULL
        GROUP BY LIFNR HAVING avg(on_time::INT) < 0.8"""
    expected = one_world.con.execute(f"""
        SELECT DISTINCT o.AUFNR, r.MATNR, k.LIFNR, k.LIFNR IN ({late}) AS late_supplier
        FROM clean_AFKO o JOIN clean_RESB r ON r.AUFNR = o.AUFNR
        JOIN clean_EKPO p ON p.MATNR = r.MATNR
        JOIN clean_EKKO k ON k.EBELN = p.EBELN AND k.BSTYP = 'F'
        JOIN clean_EKET e ON e.EBELN = p.EBELN AND e.EBELP = p.EBELP
        WHERE o.GSTRP BETWEEN as_of() AND as_of() + 30 AND e.EINDT > as_of() AND NOT EXISTS (
            SELECT 1 FROM clean_EKBE b WHERE b.EBELN = p.EBELN AND b.EBELP = p.EBELP)
        ORDER BY ALL""").df()
    table = one_world.con.execute(
        "SELECT AUFNR, MATNR, LIFNR, late_supplier FROM order_open_supply ORDER BY ALL"
    ).df()
    assert table["late_supplier"].any() and not table["late_supplier"].all()
    pd.testing.assert_frame_equal(table, expected, check_dtype=False)
