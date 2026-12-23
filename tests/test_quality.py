"""Each data quality check finds exactly its planted rows, and the clean views use them."""

import duckdb
import pytest

from engine import config, db, metrics, quality
from tests.conftest import day

LINE_CHECKS = ["price_unit_error", "gr_before_po", "missing_schedule_line"]


def keys(rows):
    return sorted([e, int(p)] for e, p in zip(rows["EBELN"], rows["EBELP"], strict=True))


def test_every_check_in_the_yaml_is_implemented():
    assert set(config.checks()) == set(quality.FLAGGED_ROWS)


@pytest.mark.parametrize("name", LINE_CHECKS)
def test_check_finds_exactly_the_planted_lines(world, name):
    result = quality.run_check(world.con, name)
    assert keys(result.rows) == sorted(world.planted[name])
    assert (
        result.count
        == {"price_unit_error": 12, "gr_before_po": 20, "missing_schedule_line": 25}[name]
    )
    lines = world.con.sql("SELECT EBELN, EBELP, NETPR * MENGE AS spend FROM EKPO").df()
    planted = {tuple(x) for x in world.planted[name]}
    is_planted = [k in planted for k in zip(lines["EBELN"], lines["EBELP"], strict=True)]
    assert result.spend_at_stake == pytest.approx(lines[is_planted]["spend"].sum())
    if name == "price_unit_error":  # keyed at 100 times the real price
        assert result.expected_spend == pytest.approx(result.spend_at_stake / 100, rel=0.35)


def test_duplicate_vendor_finds_exactly_the_planted_pair(world):
    result = quality.run_check(world.con, "duplicate_vendor")
    assert sorted(result.rows["LIFNR"]) == world.planted["duplicate_vendor"]
    assert set(result.rows["golden_LIFNR"]) == {world.planted["golden_vendor"]}
    merged = metrics.spend(world.con, by="vendor").set_index("LIFNR")["spend"]
    assert result.spend_at_stake == pytest.approx(merged[world.planted["golden_vendor"]])


def test_health_score_counts_distinct_flagged_lines(world):
    score = quality.data_health_score(world.con)
    raw = world.con.sql("""
        SELECT p.EBELN, p.EBELP, k.LIFNR FROM EKPO p JOIN EKKO k USING (EBELN)
        WHERE k.BSTYP = 'F' AND k.BEDAT > as_of() - INTERVAL 12 MONTH
    """).df()
    planted = {tuple(x) for name in LINE_CHECKS for x in world.planted[name]}
    duplicate = set(world.planted["duplicate_vendor"]) - {world.planted["golden_vendor"]}
    bad = [
        (e, p) in planted or v in duplicate
        for e, p, v in zip(raw["EBELN"], raw["EBELP"], raw["LIFNR"], strict=True)
    ]
    assert score["total_lines"] == len(raw)
    assert score["flagged_lines"] == sum(bad)
    assert score["score"] == pytest.approx(1 - sum(bad) / len(raw))
    assert 0.94 < score["score"] < 0.98
    on_duplicate = sum(v in duplicate for v in raw["LIFNR"])
    assert quality.duplicate_record_lines(world.con) == on_duplicate > 0


def test_clean_views_blank_the_bad_field_and_keep_every_row(world):
    for table in ("EKPO", "EKBE", "EKKO", "QALS"):
        raw, clean = (len(world.con.sql(f"FROM {t}").df()) for t in (table, f"clean_{table}"))
        assert raw == clean
    prices = world.con.sql("SELECT EBELN, EBELP FROM clean_EKPO WHERE NETPR IS NULL").df()
    dates = world.con.sql("SELECT EBELN, EBELP FROM clean_EKBE WHERE BUDAT IS NULL").df()
    assert keys(prices) == sorted(world.planted["price_unit_error"])
    assert keys(dates) == sorted(world.planted["gr_before_po"])


def test_vendor_names_match_only_on_same_name_country_and_city(tiny):
    def vendor(number, name, country="US", city="Erie"):
        return {"LIFNR": number, "NAME1": name, "LAND1": country, "ORT01": city}

    con = tiny(
        LFA1=[
            vendor("1", "Acorn Hill Metals, Inc."),
            vendor("2", "ACORN HILL METALS LLC"),
            vendor("3", "Acorn Hill Metals Inc.", city="Reno"),
            vendor("4", "Acorn Hill Coatings Inc."),
        ]
    )
    assert sorted(quality.run_check(con, "duplicate_vendor").rows["LIFNR"]) == ["1", "2"]


def test_contract_items_do_not_count_as_missing_a_schedule_line(tiny):
    con = tiny(
        LFA1=[{"LIFNR": "1", "NAME1": "A"}],
        MARA=[{"MATNR": "M1", "MAKTX": "Part"}],
        EKKO=[
            {"EBELN": "46", "BSTYP": "K", "LIFNR": "1", "BEDAT": day(-50)},
            {"EBELN": "45", "BSTYP": "F", "LIFNR": "1", "BEDAT": day(-20)},
        ],
        EKPO=[
            {"EBELN": e, "EBELP": 10, "MATNR": "M1", "MENGE": 1, "NETPR": 2.0, "PEINH": 1}
            for e in ("45", "46")
        ],
    )
    assert keys(quality.run_check(con, "missing_schedule_line").rows) == [["45", 10]]


def test_connection_is_read_only_and_cannot_read_other_files(one_world):
    with pytest.raises(duckdb.Error):
        one_world.con.execute("CREATE TABLE t (i INT)")
    with pytest.raises(duckdb.Error):
        one_world.con.execute("SELECT * FROM read_text('pyproject.toml')").fetchall()


def test_total_spend_at_stake_counts_each_line_once(one_world):
    con, planted = one_world.con, one_world.planted
    lines = con.sql("""
        SELECT p.EBELN, p.EBELP, k.LIFNR, k.BEDAT > as_of() - INTERVAL 12 MONTH AS recent,
            p.NETPR * p.MENGE AS spend
        FROM EKPO p JOIN EKKO k USING (EBELN) WHERE k.BSTYP = 'F'
    """).df()
    bad = {tuple(x) for name in LINE_CHECKS for x in planted[name]}
    keep = [
        (x.EBELN, x.EBELP) in bad or (x.LIFNR in planted["duplicate_vendor"] and x.recent)
        for x in lines.itertuples()
    ]
    total = quality.spend_at_stake(con)
    assert total["spend_at_stake"] == pytest.approx(lines[keep]["spend"].sum())
    assert total["expected_spend"] < total["spend_at_stake"]


def test_a_second_connection_is_locked_down_too(one_world):
    """The app opens a new connection while the old one may still be alive."""
    with db.connect(one_world.raw_dir) as con:
        assert con.execute("SELECT count(*) FROM EKPO").fetchall()[0][0] > 0
        with pytest.raises(duckdb.Error):
            con.execute("SET enable_external_access = true")
