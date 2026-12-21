"""The SQL guard: what may run, and what must never reach the database."""

import pytest

from ai import guard

GOOD = {
    "plain": "SELECT sum(spend) FROM spend_lines WHERE BEDAT > as_of() - INTERVAL 12 MONTH",
    "case does not matter": "select vendor_name from VENDOR_FACTS order by spend_rank limit 10",
    "with": """WITH late AS (SELECT LIFNR FROM vendor_facts WHERE on_time_recent < 0.8),
        orders AS (SELECT r.* FROM order_risk_parts r JOIN late USING (LIFNR))
        SELECT o.AUFNR, k.GSTRP FROM orders o JOIN order_risk k USING (AUFNR)""",
    "union": "SELECT EBELN FROM clean_EKKO UNION ALL SELECT EBELN FROM maverick_lines",
    "subquery": "SELECT * FROM (SELECT LIFNR FROM clean_vendors) v WHERE LIFNR IN "
    "(SELECT LIFNR FROM po_lines)",
    "raw table": "SELECT count(*) FROM LFA1",
    "window": "SELECT LIFNR, rank() OVER (ORDER BY spend_12m DESC) AS r FROM vendor_facts",
    "from first": "FROM order_risk",
    "dates": "SELECT date_trunc('month', BEDAT) AS month, median(price), string_agg(EBELN, ', ') "
    "FROM spend_lines GROUP BY ALL",
    "trailing semicolon": "SELECT 1 AS one FROM EKKO LIMIT 1;",
}

CHANGES = [
    "DELETE FROM EKKO WHERE BEDAT < '2026-01-01'",
    "DROP TABLE EKPO",
    "UPDATE EKPO SET NETPR = 0",
    "INSERT INTO EKKO SELECT * FROM EKKO",
    "CREATE TABLE x AS SELECT * FROM EKKO",
    "COPY EKKO TO 'out.csv'",
    "ATTACH 'other.duckdb'",
    "PRAGMA show_tables",
    "SET threads = 1",
    "CALL pragma_version()",
    "SELECT 1 AS a FROM EKKO; DROP TABLE EKKO",
]

BAD = {
    "file function": "SELECT * FROM read_csv('secrets.csv')",
    "file name": "SELECT * FROM 'data/raw/_planted.json'",
    "text file": "SELECT * FROM read_text('.env')",
    "unknown table": "SELECT * FROM salaries",
    "hidden table": "SELECT * FROM dq_vendor_map",
    "settings": "SELECT * FROM duckdb_settings()",
    "schema": "SELECT * FROM information_schema.tables",
    "own schema": "SELECT * FROM main.EKKO",
    "catalog": "SELECT * FROM other.main.EKKO",
    "in a subquery": "SELECT * FROM EKKO WHERE EBELN IN (SELECT name FROM duckdb_tables)",
    "in a with": "WITH duckdb_settings AS (SELECT * FROM duckdb_settings) "
    "SELECT * FROM duckdb_settings",
    "used before it is written": "WITH a AS (SELECT * FROM b), b AS (SELECT * FROM EKKO) "
    "SELECT * FROM a",
    "inner with": "SELECT * FROM _meta, (WITH _meta AS (SELECT 1) SELECT * FROM _meta) x",
    "recursive": "WITH RECURSIVE t AS (SELECT 1 AS n FROM EKKO UNION ALL SELECT n + 1 FROM t) "
    "SELECT * FROM t",
    "environment": "SELECT getenv('ANTHROPIC_API_KEY') FROM EKKO",
    "setting": "SELECT current_setting('threads') FROM EKKO",
    "query function": "SELECT * FROM query('SELECT 1')",
    "clock": "SELECT * FROM EKKO WHERE BEDAT < CURRENT_DATE",
    "clock function": "SELECT * FROM EKKO WHERE BEDAT < now()",
    "today": "SELECT * FROM EKKO WHERE BEDAT < today()",
    "random": "SELECT * FROM EKKO ORDER BY random()",
    "sample": "SELECT * FROM EKKO TABLESAMPLE 10%",
    "pivot": "PIVOT spend_lines ON category_name USING sum(spend)",
    "typed in rows": "SELECT * FROM (VALUES (1), (2)) AS t(a), EKKO",
    "endless rows": "SELECT * FROM range(1000000000)",
    "two statements": "SELECT 1 AS a FROM EKKO; SELECT 2 AS b FROM EKKO",
    "not sql": "Which orders are at risk?",
    "export": "EXPORT DATABASE 'here'",
    "empty": "  ",
}


@pytest.mark.parametrize("sql", GOOD.values(), ids=GOOD)
def test_a_select_over_known_tables_runs(one_world, sql):
    checked = guard.check(sql)
    assert checked.tables
    before = one_world.con.execute(sql).fetchall()
    assert sorted(map(str, one_world.con.execute(checked.sql).fetchall())) == sorted(
        map(str, before)
    )


@pytest.mark.parametrize("sql", CHANGES)
def test_anything_that_is_not_a_select_is_refused(sql):
    with pytest.raises(guard.NotReadOnly):
        guard.check(sql)


@pytest.mark.parametrize("sql", BAD.values(), ids=BAD)
def test_a_select_that_reaches_too_far_is_refused(sql):
    with pytest.raises(guard.GuardError):
        guard.check(sql)


def test_tables_are_reported_without_the_with_parts():
    checked = guard.check(GOOD["with"])
    assert checked.tables == {"vendor_facts", "order_risk_parts", "order_risk"}


def test_the_database_itself_refuses_changes_too(one_world):
    for sql in ("DROP TABLE clean_EKPO", "COPY EKKO TO 'out.csv'", "FROM read_csv('app.py')"):
        with pytest.raises(Exception, match=r"read-only|disabled|allowed"):
            one_world.con.execute(sql)


def test_every_table_on_the_list_exists(one_world):
    for name in guard.ALLOWED.values():
        one_world.con.execute(f"SELECT * FROM {name} LIMIT 0")
