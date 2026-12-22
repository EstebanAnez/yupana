"""production_order_risk: which builds in the next 30 days may lack a part, and why."""

import pandas as pd
from duckdb import DuckDBPyConnection

from engine import metrics
from engine.config import definitions, param
from engine.scenario import BASELINE, Scenario
from engine.sql import query


def _risk(key: str) -> float:
    return param("production_order_risk", key)


# PO lines without a goods receipt. SAP dates decide whether they can count as cover.
UNRECEIVED = """
    SELECT l.EBELN, l.EBELP, l.LIFNR, l.MATNR, l.MENGE, s.EINDT,
        CASE WHEN s.EINDT IS NULL THEN 'no_schedule'
            WHEN s.EINDT <= as_of() THEN 'overdue' ELSE 'open' END AS state
    FROM po_lines l LEFT JOIN clean_EKET s USING (EBELN, EBELP)
    ANTI JOIN clean_EKBE r ON r.EBELN = l.EBELN AND r.EBELP = l.EBELP
"""


def _short_components(con: DuckDBPyConnection, scenario: Scenario = BASELINE) -> pd.DataFrame:
    """One row per order, uncovered component and vendor responsible for the component.

    Orders draw on supply in start date order. An order is short when stock plus open PO quantity
    expected by its need date is less than everything needed up to and including that order.
    A what-if `scenario` changes expected dates and stock here; the baseline changes nothing.
    """
    recent = int(_risk("recent_days"))
    expected = scenario.expected_sql("u.EINDT + coalesce(d.usual_delay, 0)")
    stock = scenario.stock_sql("coalesce(any_value(s.LABST), 0)")
    return query(
        con,
        f"""
        WITH vendor_delay AS (
            SELECT LIFNR, ceil(avg(greatest(days_late, 0)))::INT AS usual_delay
            FROM delivery_lines
            WHERE days_late IS NOT NULL AND BUDAT > as_of() - {recent} GROUP BY LIFNR
        ), unreceived AS (
            SELECT u.*, {expected} AS expected
            FROM ({UNRECEIVED}) u LEFT JOIN vendor_delay d USING (LIFNR)
        ), needs AS (
            SELECT o.AUFNR, o.GSTRP, r.MATNR, sum(r.BDMNG) AS need, min(r.BDTER) AS need_date
            FROM clean_AFKO o JOIN clean_RESB r USING (AUFNR)
            WHERE o.GSTRP BETWEEN as_of() AND as_of() + {int(_risk("horizon_days"))}
            GROUP BY ALL
        ), queued AS (
            SELECT *, sum(need) OVER (
                PARTITION BY MATNR ORDER BY GSTRP, AUFNR ROWS UNBOUNDED PRECEDING
            ) AS total_need
            FROM needs
        ), covered AS (
            SELECT q.AUFNR, q.MATNR, q.need, q.need_date, q.total_need,
                {stock} AS stock,
                coalesce(sum(u.MENGE), 0) AS arriving_in_time
            FROM queued q LEFT JOIN clean_MARD s USING (MATNR)
            LEFT JOIN unreceived u
                ON u.MATNR = q.MATNR AND u.state = 'open' AND u.expected <= q.need_date
            GROUP BY ALL
        ), short AS (
            SELECT *, least(need, total_need - stock - arriving_in_time) AS short_qty
            FROM covered WHERE total_need > stock + arriving_in_time
        ), supply AS (
            SELECT MATNR, LIFNR,
                coalesce(sum(MENGE) FILTER (state = 'open'), 0) AS open_qty,
                min(EINDT) FILTER (state = 'open') AS next_promised,
                min(expected) FILTER (state = 'open') AS next_expected
            FROM unreceived GROUP BY ALL
        ), uncertain AS (
            SELECT MATNR, sum(MENGE) FILTER (state = 'overdue') AS overdue_qty,
                sum(MENGE) FILTER (state = 'no_schedule') AS no_schedule_qty
            FROM unreceived GROUP BY MATNR
        ), last_vendor AS (
            SELECT MATNR, arg_max(LIFNR, (coalesce(BUDAT, BEDAT), EBELN)) AS LIFNR
            FROM delivery_lines GROUP BY MATNR
        ), responsible AS (
            SELECT MATNR, LIFNR FROM supply WHERE open_qty > 0
            UNION ALL
            SELECT MATNR, LIFNR FROM last_vendor
            WHERE MATNR NOT IN (SELECT MATNR FROM supply WHERE open_qty > 0)
        )
        SELECT s.AUFNR, s.MATNR, m.MAKTX AS component, r.LIFNR, v.NAME1 AS vendor_name,
            s.need::BIGINT AS need, s.need_date, s.stock::BIGINT AS stock,
            s.total_need::BIGINT AS total_need, s.arriving_in_time::BIGINT AS arriving_in_time,
            s.short_qty::BIGINT AS short_qty,
            coalesce(p.open_qty, 0)::BIGINT AS open_qty,
            coalesce(x.overdue_qty, 0)::BIGINT AS overdue_qty,
            coalesce(x.no_schedule_qty, 0)::BIGINT AS no_schedule_qty,
            p.next_promised, p.next_expected, coalesce(d.usual_delay, 0) AS usual_delay
        FROM short s
        JOIN clean_MARA m USING (MATNR)
        LEFT JOIN responsible r USING (MATNR)
        LEFT JOIN clean_vendors v ON v.LIFNR = r.LIFNR
        LEFT JOIN supply p ON p.MATNR = s.MATNR AND p.LIFNR = r.LIFNR
        LEFT JOIN uncertain x ON x.MATNR = s.MATNR
        LEFT JOIN vendor_delay d ON d.LIFNR = r.LIFNR
        ORDER BY s.need_date, s.AUFNR, s.MATNR, r.LIFNR
    """,
    )


def production_order_risk(con: DuckDBPyConnection, scenario: Scenario = BASELINE) -> pd.DataFrame:
    """At risk orders: one row per order, short component and vendor, with reasons and evidence.

    `reasons` can be empty: the part is short but nothing is wrong with its vendor.
    """
    rows = _short_components(con, scenario)
    sql = rows.attrs["sql"]
    delivery = metrics.on_time(con, by="vendor", days=int(_risk("recent_days")))
    trend = metrics.lead_time_trend(con)
    contracts = metrics.contract_status(con, by="material")
    drifting = set(metrics.drifting_vendors(con)["LIFNR"]) - set(scenario.quality)

    rows = rows.merge(delivery[["LIFNR", "on_time"]], on="LIFNR", how="left")
    rows = rows.merge(trend[["LIFNR", "lead_time_trend"]], on="LIFNR", how="left")
    rows = rows.merge(
        contracts[["LIFNR", "MATNR", "contract_status"]], on=["LIFNR", "MATNR"], how="left"
    )
    flags = {
        "late_supplier": rows["on_time"] < _risk("late_supplier_below"),
        "lead_time_rising": rows["lead_time_trend"] > _risk("lead_time_rising_above"),
        "quality_drift": rows["LIFNR"].isin(drifting),
        "no_contract": rows["contract_status"] == "none",
    }
    order = definitions()["metrics"]["production_order_risk"]["reasons"]
    rows["reasons"] = [[r for r in order if flags[r][i]] for i in rows.index]
    rows.attrs["sql"] = sql
    return rows


def open_supply(con: DuckDBPyConnection) -> pd.DataFrame:
    """Orders of the next 30 days with every part and supplier that has an open PO line for it.

    Unlike production_order_risk this ignores stock, so an order can be here and not be at risk.
    """
    rows = con.execute(
        f"""
        WITH supply AS (
            SELECT MATNR, LIFNR, sum(MENGE)::BIGINT AS open_qty, min(EINDT) AS next_promised
            FROM ({UNRECEIVED}) WHERE state = 'open' GROUP BY ALL
        ), needs AS (
            SELECT DISTINCT o.AUFNR, o.GSTRP, r.MATNR
            FROM clean_AFKO o JOIN clean_RESB r USING (AUFNR)
            WHERE o.GSTRP BETWEEN as_of() AND as_of() + {int(_risk("horizon_days"))}
        )
        SELECT n.AUFNR, n.GSTRP, n.MATNR, m.MAKTX AS component, u.LIFNR, v.NAME1 AS vendor_name,
            u.open_qty, u.next_promised
        FROM needs n JOIN supply u USING (MATNR) JOIN clean_MARA m USING (MATNR)
        JOIN clean_vendors v ON v.LIFNR = u.LIFNR
        ORDER BY n.GSTRP, n.AUFNR, n.MATNR, u.LIFNR
        """
    ).df()
    delivery = metrics.on_time(con, by="vendor", days=int(_risk("recent_days")))
    delivery = delivery[["LIFNR", "on_time"]].rename(columns={"on_time": "on_time_recent"})
    rows = rows.merge(delivery, on="LIFNR", how="left")
    return rows.assign(late_supplier=rows["on_time_recent"] < _risk("late_supplier_below"))


def risk_summary(
    con: DuckDBPyConnection, details: pd.DataFrame | None = None, scenario: Scenario = BASELINE
) -> pd.DataFrame:
    """Every order starting in the next 30 days, at risk ones first, with value at risk.

    Pass the production_order_risk result as `details` if you already have it.
    """
    orders = query(
        con,
        f"""
        SELECT o.AUFNR, o.MATNR, m.MAKTX AS product, o.GSTRP, o.PSMNG,
            o.PSMNG * c.std_price AS order_value
        FROM clean_AFKO o JOIN clean_MARA m USING (MATNR)
        LEFT JOIN clean_STD_COST c ON c.MATNR = o.MATNR AND c.year = year(as_of())
        WHERE o.GSTRP BETWEEN as_of() AND as_of() + {int(_risk("horizon_days"))}
    """,
    )
    details = production_order_risk(con, scenario) if details is None else details
    order = list(definitions()["metrics"]["production_order_risk"]["reasons"])
    found = details.groupby("AUFNR")["reasons"].agg(lambda x: {r for reasons in x for r in reasons})
    parts = details.groupby("AUFNR")["component"].agg(lambda x: sorted(set(x)))

    orders["at_risk"] = orders["AUFNR"].isin(found.index)
    orders["reasons"] = [[r for r in order if r in found.get(a, ())] for a in orders["AUFNR"]]
    orders["short_components"] = [parts.get(a, []) for a in orders["AUFNR"]]
    orders["value_at_risk"] = orders["order_value"].where(orders["at_risk"], 0.0)
    return orders.sort_values(
        ["at_risk", "GSTRP", "AUFNR"], ascending=[False, True, True], ignore_index=True
    )


def unreceived_lines(con: DuckDBPyConnection, materials: list[str]) -> pd.DataFrame:
    """PO lines still to be received for these parts: open, overdue or without a promised date."""
    if not materials:
        return pd.DataFrame()
    marks = ", ".join("?" for _ in materials)
    return con.execute(
        f"""
        SELECT u.EBELN, u.EBELP, k.BEDAT, u.LIFNR, v.NAME1 AS vendor_name, u.MATNR,
            m.MAKTX AS material_name, u.MENGE, u.EINDT, u.state
        FROM ({UNRECEIVED}) u JOIN clean_EKKO k USING (EBELN)
        JOIN clean_vendors v ON v.LIFNR = u.LIFNR JOIN clean_MARA m ON m.MATNR = u.MATNR
        WHERE u.MATNR IN ({marks}) ORDER BY u.EINDT NULLS LAST, u.EBELN, u.EBELP
        """,
        materials,
    ).df()
