"""The generated tables are repeatable, the right size and consistent with each other."""

import pandas as pd
import pytest

from data import gen


def scalar(con, sql):
    return con.sql(sql).fetchall()[0][0]


def test_same_seed_and_date_give_identical_tables(one_world):
    again, planted = gen.generate(one_world.as_of)
    assert planted == one_world.planted
    for name, table in one_world.tables.items():
        pd.testing.assert_frame_equal(table, again[name])


@pytest.mark.parametrize(
    ("table", "low", "high"),
    [
        ("LFA1", 55, 65),
        ("T024", 8, 8),
        ("MARA", 380, 420),
        ("EKET", 5500, 6600),
        ("QALS", 1350, 1750),
        ("AFKO WHERE GSTRP > as_of()", 110, 130),
    ],
)
def test_table_sizes_match_the_spec(one_world, table, low, high):
    assert low <= scalar(one_world.con, f"SELECT count(*) FROM {table}") <= high


@pytest.mark.parametrize(
    ("child", "parent", "keys"),
    [
        ("EKKO", "LFA1", "LIFNR"),
        ("EKKO", "T024", "EKGRP"),
        ("EKPO", "EKKO", "EBELN"),
        ("EKPO", "MARA", "MATNR"),
        ("EKPO WHERE INFNR IS NOT NULL", "EINA_EINE", "INFNR"),
        ("MARA", "T023T", "MATKL"),
        ("EKET", "EKPO", "EBELN, EBELP"),
        ("EKBE", "EKPO", "EBELN, EBELP"),
        ("QALS", "EKBE", "EBELN, EBELP"),
        ("RESB", "AFKO", "AUFNR"),
        ("RESB", "MARD", "MATNR"),
        ("AFKO", "STD_COST", "MATNR"),
        ("PRICE_EVENTS", "LFA1", "LIFNR"),
    ],
)
def test_no_orphan_keys(one_world, child, parent, keys):
    sql = f"SELECT count(*) FROM (FROM {child}) ANTI JOIN {parent} USING ({keys})"
    assert scalar(one_world.con, sql) == 0


def test_no_impossible_values(world):
    con = world.con
    assert scalar(con, "SELECT count(*) FROM EKBE WHERE BUDAT >= as_of()") == 0
    assert scalar(con, "SELECT count(*) FROM EKKO WHERE BEDAT > as_of()") == 0
    assert scalar(con, "SELECT count(*) FROM EKPO WHERE MENGE <= 0 OR NETPR <= 0") == 0
    assert scalar(con, "SELECT count(*) FROM EKPO WHERE PEINH <> 1") == 0
    assert (
        scalar(con, "SELECT count(*) FROM QALS WHERE rejected_qty NOT BETWEEN 0 AND LOSMENGE") == 0
    )
    assert scalar(con, "SELECT count(*) FROM (SELECT EBELN, EBELP FROM EKPO GROUP BY ALL "
                       "HAVING count(*) > 1)") == 0  # fmt: skip


def test_contract_references_are_valid(world):
    """Items on a contract point at a contract of the same vendor that covers the part."""
    sql = """
        SELECT count(*) FROM po_lines p
        LEFT JOIN clean_EKKO k ON k.EBELN = p.KONNR AND k.LIFNR = p.LIFNR
            AND p.BEDAT BETWEEN k.KDATB AND k.KDATE
        LEFT JOIN clean_EKPO c ON c.EBELN = p.KONNR AND c.MATNR = p.MATNR
        WHERE p.KONNR IS NOT NULL AND (k.EBELN IS NULL OR c.EBELN IS NULL)
    """
    assert scalar(world.con, sql) == 0
