"""Data health: every check in data/metrics.yaml data_quality_checks, plus data_health_score.

Each rule is one SQL view (dq_<check>) over the raw tables. The clean_* views in engine/db.py use
the same views, so what the Data health page flags is exactly what the metrics leave out.
"""

import textwrap
from dataclasses import dataclass

import pandas as pd
from duckdb import DuckDBPyConnection

from engine.config import checks, param
from engine.sql import query

LEGAL_SUFFIXES = "INC|LLC|LTD|CO|CORP|COMPANY|CORPORATION|INCORPORATED|LIMITED"


def view_sql() -> dict[str, str]:
    """View name -> SELECT, in creation order. Reads raw tables only."""
    return {
        # Uppercase, punctuation to spaces, single spaces, then legal suffixes off the end.
        "dq_vendor_map": f"""
            WITH names AS (
                SELECT LIFNR, LAND1, ORT01,
                    trim(regexp_replace(upper(NAME1), '[^A-Z0-9]+', ' ', 'g')) AS plain
                FROM LFA1
            ), normalized AS (
                SELECT *, regexp_replace(plain, '( ({LEGAL_SUFFIXES}))+$', '') AS vendor_key
                FROM names
            ), spend AS (
                SELECT k.LIFNR, sum(p.NETPR * p.MENGE / p.PEINH) AS spend
                FROM EKPO p JOIN EKKO k USING (EBELN) WHERE k.BSTYP = 'F' GROUP BY ALL
            )
            SELECT LIFNR, vendor_key,
                first_value(LIFNR) OVER (same ORDER BY coalesce(spend, 0) DESC, LIFNR)
                    AS golden_LIFNR,
                count(*) OVER (same) AS records
            FROM normalized LEFT JOIN spend USING (LIFNR)
            WINDOW same AS (PARTITION BY vendor_key, LAND1, ORT01)
        """,
        "dq_duplicate_vendor": """
            SELECT v.LIFNR, v.NAME1, v.LAND1, v.ORT01, m.golden_LIFNR,
                v.LIFNR = m.golden_LIFNR AS is_golden
            FROM LFA1 v JOIN dq_vendor_map m USING (LIFNR) WHERE m.records > 1
        """,
        "dq_price_unit_error": f"""
            WITH lines AS (
                SELECT p.*, k.BEDAT, p.NETPR / p.PEINH AS price
                FROM EKPO p JOIN EKKO k USING (EBELN) WHERE k.BSTYP = 'F'
            ), norms AS (
                SELECT MATNR, median(price) AS median_price FROM lines
                WHERE BEDAT > as_of() - INTERVAL 12 MONTH GROUP BY MATNR
            )
            SELECT EBELN, EBELP, MATNR, MENGE, NETPR, PEINH, median_price,
                price / median_price AS times_median
            FROM lines JOIN norms USING (MATNR)
            WHERE price > {param("price_unit_error", "median_multiple")} * median_price
        """,
        "dq_gr_before_po": """
            SELECT r.EBELN, r.EBELP, k.BEDAT, r.BUDAT, k.BEDAT - r.BUDAT AS days_before_po
            FROM EKBE r JOIN EKKO k USING (EBELN) WHERE r.BUDAT < k.BEDAT
        """,
        "dq_missing_schedule_line": """
            SELECT p.EBELN, p.EBELP, p.MATNR, p.MENGE
            FROM EKPO p JOIN EKKO k USING (EBELN)
            ANTI JOIN EKET s ON s.EBELN = p.EBELN AND s.EBELP = p.EBELP
            WHERE k.BSTYP = 'F'
        """,
        # Every PO line a check touches. For duplicates, the lines on the record to be remapped.
        "dq_flagged_lines": """
            SELECT 'duplicate_vendor' AS check_name, p.EBELN, p.EBELP
            FROM EKPO p JOIN EKKO k USING (EBELN) JOIN dq_duplicate_vendor d USING (LIFNR)
            WHERE k.BSTYP = 'F' AND NOT d.is_golden
            UNION ALL SELECT 'price_unit_error', EBELN, EBELP FROM dq_price_unit_error
            UNION ALL SELECT 'gr_before_po', EBELN, EBELP FROM dq_gr_before_po
            UNION ALL SELECT 'missing_schedule_line', EBELN, EBELP FROM dq_missing_schedule_line
        """,
    }


@dataclass(frozen=True)
class CheckResult:
    name: str
    rows: pd.DataFrame  # the flagged records
    spend_at_stake: float  # USD, as keyed in the raw data, wrong prices included
    expected_spend: float | None  # price_unit_error only: the same lines at the median price
    why_it_matters: str
    fix: str

    @property
    def count(self) -> int:
        return len(self.rows)


# Raw PO lines with the context a person needs to find and fix a record.
LINE_CONTEXT = """
    SELECT p.EBELN, p.EBELP, k.BEDAT, k.LIFNR, v.NAME1, p.MATNR, m.MAKTX, k.EKGRP,
        p.NETPR * p.MENGE / p.PEINH AS spend
    FROM EKPO p JOIN EKKO k USING (EBELN) JOIN LFA1 v USING (LIFNR) JOIN MARA m USING (MATNR)
"""

FLAGGED_ROWS = {
    "duplicate_vendor": """
        SELECT d.*, coalesce(s.lines, 0) AS lines, coalesce(s.spend, 0) AS spend
        FROM dq_duplicate_vendor d LEFT JOIN (
            SELECT k.LIFNR, count(*) AS lines, sum(p.NETPR * p.MENGE / p.PEINH) AS spend
            FROM EKPO p JOIN EKKO k USING (EBELN)
            WHERE k.BSTYP = 'F' AND k.BEDAT > as_of() - INTERVAL 12 MONTH GROUP BY k.LIFNR
        ) s USING (LIFNR)
        ORDER BY golden_LIFNR, is_golden DESC, LIFNR
    """,
    "price_unit_error": f"""
        SELECT c.*, e.NETPR, e.PEINH, e.median_price, e.times_median,
            e.median_price * e.MENGE AS expected_spend
        FROM dq_price_unit_error e JOIN ({LINE_CONTEXT}) c USING (EBELN, EBELP)
        ORDER BY spend DESC
    """,
    "gr_before_po": f"""
        SELECT c.*, e.BUDAT, e.days_before_po
        FROM dq_gr_before_po e JOIN ({LINE_CONTEXT}) c USING (EBELN, EBELP)
        ORDER BY days_before_po DESC, EBELN, EBELP
    """,
    "missing_schedule_line": f"""
        SELECT c.*, e.MENGE
        FROM dq_missing_schedule_line e JOIN ({LINE_CONTEXT}) c USING (EBELN, EBELP)
        ORDER BY spend DESC
    """,
}


def run_check(con: DuckDBPyConnection, name: str) -> CheckResult:
    """Run one check on the raw data."""
    definition = checks()[name]
    rows = query(con, FLAGGED_ROWS[name])
    rows.attrs["sql"] = textwrap.dedent(view_sql()[f"dq_{name}"]).strip()  # the rule itself
    return CheckResult(
        name=name,
        rows=rows,
        spend_at_stake=float(rows["spend"].sum()),
        expected_spend=float(rows["expected_spend"].sum()) if "expected_spend" in rows else None,
        why_it_matters=definition.get("why_it_matters", definition["description"]),
        fix=definition["fix"],
    )


def run_all_checks(con: DuckDBPyConnection) -> dict[str, CheckResult]:
    return {name: run_check(con, name) for name in checks()}


def spend_at_stake(con: DuckDBPyConnection) -> dict:
    """Spend on all flagged lines, each counted once, as keyed and at normal prices."""
    rows = query(
        con,
        """
        WITH flagged AS (
            SELECT EBELN, EBELP FROM dq_flagged_lines WHERE check_name <> 'duplicate_vendor'
            UNION
            SELECT p.EBELN, p.EBELP
            FROM EKPO p JOIN EKKO k USING (EBELN) JOIN dq_duplicate_vendor USING (LIFNR)
            WHERE k.BSTYP = 'F' AND k.BEDAT > as_of() - INTERVAL 12 MONTH
        )
        SELECT sum(p.NETPR * p.MENGE / p.PEINH) AS spend_at_stake,
            sum(coalesce(e.median_price, p.NETPR / p.PEINH) * p.MENGE) AS expected_spend
        FROM flagged JOIN EKPO p USING (EBELN, EBELP)
        LEFT JOIN dq_price_unit_error e USING (EBELN, EBELP)
        """,
    )
    totals = {name: float(rows[name][0]) for name in ("spend_at_stake", "expected_spend")}
    return totals | {"sql": rows.attrs["sql"]}


def data_health_score(con: DuckDBPyConnection) -> dict:
    """Share of 12 month PO lines that pass every check."""
    rows = query(
        con,
        """
        SELECT count(*), count(f.EBELN)
        FROM EKPO p JOIN EKKO k USING (EBELN)
        LEFT JOIN (SELECT DISTINCT EBELN, EBELP FROM dq_flagged_lines) f
            ON f.EBELN = p.EBELN AND f.EBELP = p.EBELP
        WHERE k.BSTYP = 'F' AND k.BEDAT > as_of() - INTERVAL 12 MONTH AND k.BEDAT <= as_of()
    """,
    )
    total, flagged = rows.iloc[0]
    return {
        "score": 1 - flagged / total,
        "flagged_lines": flagged,
        "total_lines": total,
        "sql": rows.attrs["sql"],
    }


def duplicate_record_lines(con: DuckDBPyConnection) -> int:
    """How many of the score's flagged lines are posted to a duplicate supplier record: the fix
    list shows that check as records, so the page names these lines apart."""
    rows = query(
        con,
        """
        SELECT count(DISTINCT (f.EBELN, f.EBELP))
        FROM dq_flagged_lines f JOIN EKKO k USING (EBELN)
        WHERE f.check_name = 'duplicate_vendor' AND k.BSTYP = 'F'
            AND k.BEDAT > as_of() - INTERVAL 12 MONTH AND k.BEDAT <= as_of()
    """,
    )
    return int(rows.iloc[0, 0])


def duplicate_vendor_rank(con: DuckDBPyConnection) -> pd.DataFrame:
    """12 month spend rank of each duplicate record before merging and of the merged vendor."""
    return query(
        con,
        """
        WITH before AS (
            SELECT k.LIFNR, sum(p.NETPR * p.MENGE / p.PEINH) AS spend_before,
                rank() OVER (ORDER BY spend_before DESC) AS rank_before
            FROM EKPO p JOIN EKKO k USING (EBELN)
            WHERE k.BSTYP = 'F' AND k.BEDAT > as_of() - INTERVAL 12 MONTH AND k.BEDAT <= as_of()
            GROUP BY k.LIFNR
        ), after AS (
            SELECT LIFNR AS golden_LIFNR, sum(spend) AS spend_after,
                rank() OVER (ORDER BY spend_after DESC) AS rank_after
            FROM po_lines WHERE BEDAT > as_of() - INTERVAL 12 MONTH AND BEDAT <= as_of()
            GROUP BY LIFNR
        )
        SELECT d.LIFNR, d.NAME1, d.golden_LIFNR, spend_before, rank_before, spend_after, rank_after
        FROM dq_duplicate_vendor d
        LEFT JOIN before USING (LIFNR) LEFT JOIN after USING (golden_LIFNR)
        ORDER BY golden_LIFNR, rank_before
    """,
    )
