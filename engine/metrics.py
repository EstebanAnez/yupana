"""Metrics from data/metrics.yaml. Each function has the name of its yaml key.

Every function takes a connection from engine.db and returns a DataFrame. `by` is one dimension or
a list of them (vendor, category, buyer, material, month); with none, the result is one total row.
`months` is the look back window from the as_of date, 12 by default; None means all history.
`only` keeps the given vendors, categories, buyers or materials. The SQL that ran is in
`result.attrs["sql"]`.
"""

import re
from collections.abc import Mapping, Sequence

import pandas as pd
from duckdb import DuckDBPyConnection

from engine.config import definitions, param
from engine.sql import query

By = str | Sequence[str]
Only = Mapping[str, Sequence[str]] | None  # dimension -> keys to keep, e.g. {"category": ["SENS"]}

# Dimension -> output columns. `l` is the metric's line source; {date} is its date column.
DIMENSIONS = {
    "vendor": ["l.LIFNR", "v.NAME1 AS vendor_name"],
    "category": ["l.MATKL", "c.WGBEZ AS category_name"],
    "buyer": ["l.EKGRP", "b.EKNAM AS buyer_name"],
    "material": ["l.MATNR", "m.MAKTX AS material_name"],
    "month": ["date_trunc('month', {date})::DATE AS month"],
}


def _window(column: str, months: int | None = None, days: int | None = None) -> str:
    """Condition for the last `months` or `days` up to the as_of date."""
    if days is not None:
        return f"{column} > as_of() - {int(days)} AND {column} <= as_of()"
    if months is not None:
        return f"{column} > as_of() - INTERVAL {int(months)} MONTH AND {column} <= as_of()"
    return "true"


def _keep(only: Only) -> str:
    """Condition for the `only` filter. Keys are checked because they go into the SQL text."""
    conditions = []
    for name, keys in (only or {}).items():
        if name not in DIMENSIONS or name == "month":
            raise ValueError(f"Cannot filter by {name!r}")
        if not keys:
            continue
        if not all(re.fullmatch(r"[A-Za-z0-9_-]+", key) for key in keys):
            raise ValueError(f"Unexpected {name} key in {keys!r}")
        conditions.append(f"{DIMENSIONS[name][0]} IN ({', '.join(repr(k) for k in keys)})")
    return " AND ".join(conditions) or "true"


def _aggregate(
    con: DuckDBPyConnection,
    source: str,
    measures: str,
    by: By = (),
    date: str = "l.BEDAT",
    where: str = "true",
    only: Only = None,
) -> pd.DataFrame:
    """Aggregate a line level source by the given dimensions, largest first measure on top."""
    names = [by] if isinstance(by, str) else list(by)
    unknown = [n for n in names if n not in DIMENSIONS]
    if unknown:
        raise ValueError(f"Unknown dimension {unknown}. Choose from {list(DIMENSIONS)}")
    columns = [column.format(date=date) for name in names for column in DIMENSIONS[name]]
    first_measure = measures.split(" AS ")[1].split(",")[0].strip()
    order = "month, " if "month" in names else ""
    return query(
        con,
        f"""
        SELECT {", ".join([*columns, measures])}
        FROM {source} l
        LEFT JOIN clean_vendors v ON v.LIFNR = l.LIFNR
        LEFT JOIN clean_T023T c ON c.MATKL = l.MATKL
        LEFT JOIN clean_T024 b ON b.EKGRP = l.EKGRP
        LEFT JOIN clean_MARA m ON m.MATNR = l.MATNR
        WHERE {where} AND {_keep(only)}
        {"GROUP BY ALL" if columns else ""}
        ORDER BY {order}{first_measure} DESC
    """,
    )


# -------------------------------------------------------------------- spend


def addressable_condition() -> str:
    categories = definitions()["defaults"]["non_addressable_categories"]
    return "l.MATKL NOT IN ({})".format(", ".join(f"'{c}'" for c in categories))


def spend(con, by: By = (), months: int | None = 12, only: Only = None) -> pd.DataFrame:
    measures = "sum(l.spend) AS spend, count(*) AS po_lines"
    return _aggregate(con, "po_lines", measures, by, where=_window("l.BEDAT", months), only=only)


def addressable_spend(con, by: By = (), months: int | None = 12, only: Only = None) -> pd.DataFrame:
    where = f"{_window('l.BEDAT', months)} AND {addressable_condition()}"
    measures = "sum(l.spend) AS addressable_spend, count(*) AS po_lines"
    return _aggregate(con, "po_lines", measures, by, where=where, only=only)


MANAGED_LINES = """(
    SELECT p.*, p.KONNR IS NOT NULL OR i.INFNR IS NOT NULL AS managed
    FROM po_lines p LEFT JOIN clean_EINA_EINE i
        ON i.INFNR = p.INFNR AND p.BEDAT BETWEEN i.valid_from AND i.valid_to
)"""


def spend_under_management(
    con, by: By = (), months: int | None = 12, only: Only = None
) -> pd.DataFrame:
    measures = """
        coalesce(sum(l.spend) FILTER (l.managed), 0) / sum(l.spend) AS spend_under_management,
        coalesce(sum(l.spend) FILTER (l.managed), 0) AS managed_spend,
        sum(l.spend) AS addressable_spend
    """
    where = f"{_window('l.BEDAT', months)} AND {addressable_condition()}"
    return _aggregate(con, MANAGED_LINES, measures, by, where=where, only=only)


# PO lines that skipped a contract that was active for the material on the order date.
MAVERICK_LINES = """(
    SELECT p.*, arg_min(k.EBELN, c.NETPR / c.PEINH) AS contract,
        min(c.NETPR / c.PEINH) AS contract_price
    FROM po_lines p
    JOIN clean_EKPO c ON c.MATNR = p.MATNR
    JOIN clean_EKKO k ON k.EBELN = c.EBELN AND k.BSTYP = 'K' AND p.BEDAT BETWEEN k.KDATB AND k.KDATE
    GROUP BY ALL
    HAVING NOT coalesce(bool_or(p.KONNR = k.EBELN AND p.LIFNR = k.LIFNR), false)
)"""


def maverick_spend(con, by: By = (), months: int | None = 12, only: Only = None) -> pd.DataFrame:
    measures = """
        coalesce(sum(l.spend), 0) AS maverick_spend, count(*) AS po_lines,
        coalesce(sum((l.price - l.contract_price) * l.MENGE), 0) AS paid_above_contract
    """
    return _aggregate(
        con, MAVERICK_LINES, measures, by, where=_window("l.BEDAT", months), only=only
    )


def maverick_lines(con, months: int | None = 12, only: Only = None) -> pd.DataFrame:
    """The PO lines behind maverick_spend, each with the contract it skipped."""
    return query(
        con,
        f"""
        SELECT l.EBELN, l.EBELP, l.BEDAT, l.LIFNR, v.NAME1 AS vendor_name, v.preferred_flag,
            l.MATNR, l.EKGRP, l.MENGE, l.price, l.contract, l.contract_price, l.spend
        FROM {MAVERICK_LINES} l LEFT JOIN clean_vendors v USING (LIFNR)
        WHERE {_window("l.BEDAT", months)} AND {_keep(only)}
        ORDER BY l.spend DESC, l.EBELN, l.EBELP
    """,
    )


def pareto_curve(con, months: int | None = 12, only: Only = None) -> pd.DataFrame:
    """Vendors by spend with the running share of vendors and of spend."""
    curve = spend(con, by="vendor", months=months, only=only)
    curve["rank"] = range(1, len(curve) + 1)
    curve["vendor_share"] = curve["rank"] / len(curve)
    curve["cumulative_share"] = curve["spend"].cumsum() / curve["spend"].sum()
    return curve


def supplier_concentration(con, months: int | None = 12, only: Only = None) -> pd.DataFrame:
    curve = pareto_curve(con, months, only)
    if curve.empty:
        return pd.DataFrame(columns=["supplier_concentration", "top_vendors", "vendors"])
    share = param("supplier_concentration", "top_vendor_share")
    top = max(1, round(len(curve) * share))
    result = pd.DataFrame(
        {
            "supplier_concentration": [curve["cumulative_share"].iloc[top - 1]],
            "top_vendors": [top],
            "vendors": [len(curve)],
        }
    )
    result.attrs["sql"] = curve.attrs["sql"]
    return result


# -------------------------------------------------------------------- savings and prices

# baseline_price is the price just before the latest price change of that vendor and material.
SAVINGS_LINES = """(
    WITH priced AS (
        SELECT *, lag(price) OVER pair AS previous FROM po_lines WHERE price IS NOT NULL
        WINDOW pair AS (PARTITION BY LIFNR, MATNR ORDER BY BEDAT, EBELN, EBELP)
    ), based AS (
        SELECT *, last_value(CASE WHEN previous <> price THEN previous END IGNORE NULLS) OVER (
            PARTITION BY LIFNR, MATNR ORDER BY BEDAT, EBELN, EBELP ROWS UNBOUNDED PRECEDING
        ) AS baseline_price
        FROM priced
    )
    SELECT * FROM based WHERE price < baseline_price
)"""


def hard_savings(con, by: By = (), months: int | None = 12, only: Only = None) -> pd.DataFrame:
    """Never add this to cost_avoidance."""
    measures = """
        coalesce(sum((l.baseline_price - l.price) * l.MENGE), 0) AS hard_savings,
        count(*) AS po_lines
    """
    return _aggregate(con, SAVINGS_LINES, measures, by, where=_window("l.BEDAT", months), only=only)


AVOIDANCE_LINES = """(
    WITH notices AS (
        SELECT *, lead(notice_date) OVER (PARTITION BY LIFNR, MATNR ORDER BY notice_date)
            AS next_notice
        FROM clean_PRICE_EVENTS
    )
    SELECT p.* REPLACE (n.EKGRP AS EKGRP), n.event_id, n.announced_price, n.negotiated_price
    FROM po_lines p JOIN notices n ON n.LIFNR = p.LIFNR AND n.MATNR = p.MATNR
        AND p.BEDAT > n.notice_date AND p.BEDAT <= coalesce(n.next_notice, as_of())
)"""


def cost_avoidance(con, by: By = (), months: int | None = 12, only: Only = None) -> pd.DataFrame:
    """Credited to the buyer on the price notice. Never add this to hard_savings."""
    measures = """
        coalesce(sum((l.announced_price - l.negotiated_price) * l.MENGE), 0) AS cost_avoidance,
        count(DISTINCT l.event_id) AS notices
    """
    where = _window("l.BEDAT", months)
    return _aggregate(con, AVOIDANCE_LINES, measures, by, where=where, only=only)


PPV_LINES = """(
    SELECT p.*, s.std_price FROM po_lines p JOIN clean_STD_COST s
        ON s.MATNR = p.MATNR AND s.year = year(p.BEDAT)
    WHERE p.price IS NOT NULL
)"""


def ppv(con, by: By = (), months: int | None = 12, only: Only = None) -> pd.DataFrame:
    measures = """
        sum((l.price - l.std_price) * l.MENGE) AS ppv,
        sum((l.price - l.std_price) * l.MENGE) / sum(l.std_price * l.MENGE) AS ppv_share
    """
    return _aggregate(con, PPV_LINES, measures, by, where=_window("l.BEDAT", months), only=only)


def price_trend_12m(con, by: str = "material") -> pd.DataFrame:
    """One row per vendor and material, or per vendor (weighted by spend) with by='vendor'."""
    if by not in ("material", "vendor"):
        raise ValueError("price_trend_12m is by 'material' or 'vendor'")
    recent = int(param("price_trend_12m", "recent_months"))
    pairs = f"""
        WITH ages AS (
            SELECT *, {_window("BEDAT", recent)} AS is_recent,
                BEDAT > as_of() - INTERVAL {recent + 12} MONTH
                    AND BEDAT <= as_of() - INTERVAL 12 MONTH AS is_year_ago
            FROM po_lines
        )
        SELECT a.LIFNR, v.NAME1 AS vendor_name, a.MATNR, m.MAKTX AS material_name,
            avg(price) FILTER (is_year_ago) AS price_year_ago,
            avg(price) FILTER (is_recent) AS price_recent,
            price_recent / price_year_ago - 1 AS price_trend_12m,
            sum(spend) FILTER (is_recent) AS recent_spend
        FROM ages a JOIN clean_vendors v USING (LIFNR) JOIN clean_MARA m USING (MATNR)
        GROUP BY ALL
        HAVING price_trend_12m IS NOT NULL
        ORDER BY price_trend_12m DESC, a.LIFNR, a.MATNR
    """
    if by == "material":
        return query(con, pairs)
    return query(
        con,
        f"""
        SELECT LIFNR, vendor_name, count(*) AS materials,
            sum(price_trend_12m * recent_spend) / sum(recent_spend) AS price_trend_12m
        FROM ({pairs}) GROUP BY ALL ORDER BY price_trend_12m DESC, LIFNR
    """,
    )


def average_price(con, months: int | None = 12) -> pd.DataFrame:
    """What each vendor charged for each material on average: the prices price_spread compares."""
    return query(
        con,
        f"""
        SELECT MATNR, MATKL, LIFNR, avg(price) AS price
        FROM po_lines WHERE {_window("BEDAT", months)} AND price IS NOT NULL GROUP BY ALL
    """,
    )


def price_spread(con, months: int | None = 12) -> pd.DataFrame:
    """One row per material bought from at least two vendors."""
    return query(
        con,
        f"""
        WITH averages AS ({average_price(con, months).attrs["sql"]})
        SELECT a.MATNR, m.MAKTX AS material_name, a.MATKL, count(*) AS vendors,
            min(price) AS min_price, arg_min(a.LIFNR, price) AS cheapest_vendor,
            max(price) AS max_price, arg_max(a.LIFNR, price) AS dearest_vendor,
            (max(price) - min(price)) / min(price) AS price_spread
        FROM averages a JOIN clean_MARA m USING (MATNR)
        GROUP BY ALL HAVING count(*) > 1 ORDER BY price_spread DESC, a.MATNR
    """,
    )


# -------------------------------------------------------------------- delivery


def _delivery(con, measures, usable: str, by: By, months, days, only: Only = None) -> pd.DataFrame:
    # A receipt without a trustworthy date still has a quantity, so in_full can use it.
    date = "coalesce(l.BUDAT, l.EINDT, l.BEDAT)"
    where = f"{usable} IS NOT NULL AND {_window(date, months, days)}"
    return _aggregate(con, "delivery_lines", measures, by, date=date, where=where, only=only)


def on_time(
    con, by: By = (), months: int | None = 12, days: int | None = None, only: Only = None
) -> pd.DataFrame:
    """Share of received lines that were on time. Per line: the on_time column of delivery_lines."""
    measures = "avg(l.on_time::INT) AS on_time, count(*) AS received_lines"
    return _delivery(con, measures, "l.on_time", by, months, days, only)


def in_full(
    con, by: By = (), months: int | None = 12, days: int | None = None, only: Only = None
) -> pd.DataFrame:
    """Share of received lines that were in full. Per line: the in_full column of delivery_lines."""
    measures = "avg(l.in_full::INT) AS in_full, count(*) AS received_lines"
    return _delivery(con, measures, "l.in_full", by, months, days, only)


def otif(
    con, by: By = (), months: int | None = 12, days: int | None = None, only: Only = None
) -> pd.DataFrame:
    measures = "avg((l.on_time AND l.in_full)::INT) AS otif, count(*) AS received_lines"
    return _delivery(con, measures, "l.on_time", by, months, days, only)


def on_time_trend(con, only: Only = None) -> pd.DataFrame:
    """Per vendor, on time share of the last 90 days and of the months before the last 6."""
    recent, first, last = (
        int(param("on_time_trend", key))
        for key in ("recent_days", "before_from_days", "before_to_days")
    )
    measures = f"""
        avg(l.on_time::INT) FILTER (l.BUDAT > as_of() - {recent}) AS on_time_recent,
        avg(l.on_time::INT) FILTER (l.BUDAT <= as_of() - {last}) AS on_time_before,
        count(*) FILTER (l.BUDAT > as_of() - {recent}) AS recent_lines
    """
    return _delivery(con, measures, "l.on_time", "vendor", None, first, only)


def lead_time(
    con, by: By = (), months: int | None = 12, days: int | None = None, only: Only = None
) -> pd.DataFrame:
    measures = """
        avg(l.lead_time) AS lead_time, stddev_samp(l.lead_time) AS lead_time_sd,
        count(*) AS received_lines
    """
    return _delivery(con, measures, "l.lead_time", by, months, days, only)


def lead_time_variability(con, months: int | None = 12, only: Only = None) -> pd.DataFrame:
    """Coefficient of variation per vendor."""
    measures = """
        stddev_samp(l.lead_time) / avg(l.lead_time) AS lead_time_variability,
        avg(l.lead_time) AS lead_time, count(*) AS received_lines
    """
    return _delivery(con, measures, "l.lead_time", "vendor", months, None, only)


def lead_time_trend(con, only: Only = None) -> pd.DataFrame:
    """Per vendor, mean lead time of the last 90 days against the 12 months before that."""
    recent = int(param("lead_time_trend", "recent_days"))
    baseline = int(param("lead_time_trend", "baseline_days"))
    measures = f"""
        avg(l.lead_time) FILTER (l.BUDAT > as_of() - {recent})
            / avg(l.lead_time) FILTER (l.BUDAT <= as_of() - {recent}) - 1 AS lead_time_trend,
        avg(l.lead_time) FILTER (l.BUDAT > as_of() - {recent}) AS lead_time_recent,
        avg(l.lead_time) FILTER (l.BUDAT <= as_of() - {recent}) AS lead_time_before,
        stddev_samp(l.lead_time) FILTER (l.BUDAT <= as_of() - {recent}) AS lead_time_before_sd,
        count(*) FILTER (l.BUDAT > as_of() - {recent}) AS recent_lines
    """
    return _delivery(con, measures, "l.lead_time", "vendor", None, recent + baseline, only)


# -------------------------------------------------------------------- quality

# QALS has no date of its own; the lot is dated by its goods receipt.
INSPECTION_LOTS = """(
    SELECT q.*, d.BUDAT, d.EKGRP, d.MATKL
    FROM clean_QALS q JOIN delivery_lines d USING (EBELN, EBELP)
)"""


def defect_ppm(con, by: By = (), months: int | None = 12, only: Only = None) -> pd.DataFrame:
    measures = """
        sum(l.rejected_qty) / sum(l.LOSMENGE) * 1e6 AS defect_ppm,
        sum(l.rejected_qty)::BIGINT AS rejected_qty, sum(l.LOSMENGE)::BIGINT AS inspected_qty
    """
    where = _window("l.BUDAT", months)
    return _aggregate(con, INSPECTION_LOTS, measures, by, date="l.BUDAT", where=where, only=only)


def defect_p_chart(con) -> pd.DataFrame:
    """One row per vendor and month with control limits. drift marks a month above the upper one."""
    sigma = param("defect_p_chart", "sigma")
    return query(
        con,
        f"""
        WITH months AS (
            SELECT LIFNR, date_trunc('month', BUDAT)::DATE AS month,
                sum(LOSMENGE) AS inspected_qty, sum(rejected_qty) AS rejected_qty
            FROM {INSPECTION_LOTS} WHERE BUDAT IS NOT NULL GROUP BY ALL
        ), limits AS (
            SELECT *, rejected_qty / inspected_qty AS defect_share,
                sum(rejected_qty) OVER vendor / sum(inspected_qty) OVER vendor AS pbar,
                {sigma} * sqrt(pbar * (1 - pbar) / inspected_qty) AS spread
            FROM months WINDOW vendor AS (PARTITION BY LIFNR)
        )
        SELECT LIFNR, NAME1 AS vendor_name, month, inspected_qty::BIGINT AS inspected_qty,
            rejected_qty::BIGINT AS rejected_qty, defect_share, pbar,
            greatest(pbar - spread, 0) AS lower_limit, pbar + spread AS upper_limit,
            defect_share > pbar + spread AS drift
        FROM limits JOIN clean_vendors USING (LIFNR) ORDER BY LIFNR, month
    """,
    )


def first_drift_month(con) -> pd.Timestamp:
    """First day of the last 3 months: this calendar month and the two before."""
    recent = int(param("defect_p_chart", "drift_months"))
    sql = f"SELECT (date_trunc('month', as_of()) - INTERVAL {recent - 1} MONTH)::DATE AS month"
    return pd.Timestamp(query(con, sql)["month"][0])


def drifting_vendors(con) -> pd.DataFrame:
    """Vendor months above the p chart upper limit, this calendar month or the two before."""
    chart = defect_p_chart(con)
    recent = chart["month"] >= first_drift_month(con)
    return chart[chart["drift"] & recent].reset_index(drop=True)


# -------------------------------------------------------------------- stock


def stock_cover_days(con) -> pd.DataFrame:
    """One row per part needed in the next 30 days, the shortest cover first."""
    days = int(param("stock_cover_days", "horizon_days"))
    return query(
        con,
        f"""
        WITH needs AS (
            SELECT MATNR, sum(BDMNG) / {days} AS daily_need FROM clean_RESB
            WHERE BDTER >= as_of() AND BDTER < as_of() + {days} GROUP BY MATNR
        )
        SELECT n.MATNR, m.MAKTX AS material_name, m.MATKL, coalesce(s.LABST, 0) AS stock,
            n.daily_need, coalesce(s.LABST, 0) / n.daily_need AS stock_cover_days
        FROM needs n JOIN clean_MARA m USING (MATNR) LEFT JOIN clean_MARD s USING (MATNR)
        ORDER BY stock_cover_days, n.MATNR
    """,
    )


def safety_stock(con) -> pd.DataFrame:
    """One row per part with demand and receipts, the largest shortfall first."""
    z = param("safety_stock", "z")
    return query(
        con,
        f"""
        WITH days AS (
            SELECT unnest(generate_series(as_of() - INTERVAL 12 MONTH + INTERVAL 1 DAY,
                as_of(), INTERVAL 1 DAY))::DATE AS day
        ), needs AS (
            SELECT MATNR, BDTER AS day, sum(BDMNG) AS need FROM clean_RESB
            WHERE BDTER > as_of() - INTERVAL 12 MONTH AND BDTER <= as_of() GROUP BY ALL
        ), demand AS (
            SELECT p.MATNR, avg(coalesce(n.need, 0)) AS mean_demand,
                stddev_samp(coalesce(n.need, 0)) AS sd_demand
            FROM (SELECT DISTINCT MATNR FROM needs) p CROSS JOIN days d
            LEFT JOIN needs n ON n.MATNR = p.MATNR AND n.day = d.day GROUP BY p.MATNR
        ), lead AS (
            SELECT MATNR, avg(lead_time) AS mean_lead_time,
                coalesce(stddev_samp(lead_time), 0) AS sd_lead_time
            FROM delivery_lines WHERE lead_time IS NOT NULL
                AND BUDAT > as_of() - INTERVAL 12 MONTH AND BUDAT <= as_of() GROUP BY MATNR
        )
        SELECT d.MATNR, m.MAKTX AS material_name, m.MATKL, coalesce(s.LABST, 0) AS stock,
            {z} * sqrt(mean_lead_time * sd_demand ** 2 + mean_demand ** 2 * sd_lead_time ** 2)
                AS safety_stock,
            coalesce(s.LABST, 0) < safety_stock AS below_safety_stock
        FROM demand d JOIN lead l USING (MATNR) JOIN clean_MARA m USING (MATNR)
        LEFT JOIN clean_MARD s USING (MATNR)
        ORDER BY coalesce(s.LABST, 0) - safety_stock, d.MATNR
    """,
    )


# -------------------------------------------------------------------- contracts


def contract_status(con, by: str = "vendor") -> pd.DataFrame:
    """none, active or expiring, today. by='vendor', or by='material' for vendor and material."""
    if by not in ("material", "vendor"):
        raise ValueError("contract_status is by 'material' or 'vendor'")
    keys = "LIFNR, MATNR" if by == "material" else "LIFNR"
    items = "SELECT k.LIFNR, c.MATNR, k.* EXCLUDE (LIFNR) FROM clean_EKKO k JOIN clean_EKPO c"
    everyone = {
        "vendor": "SELECT LIFNR FROM clean_vendors",
        "material": "SELECT LIFNR, MATNR FROM po_lines UNION SELECT LIFNR, MATNR FROM contracts",
    }[by]
    return query(
        con,
        f"""
        WITH contracts AS ({items} USING (EBELN) WHERE k.BSTYP = 'K'),
        running AS (
            SELECT {keys}, arg_max(EBELN, KDATE) AS contract, max(KDATE) AS KDATE
            FROM contracts WHERE as_of() BETWEEN KDATB AND KDATE GROUP BY ALL
        )
        SELECT {keys}, v.NAME1 AS vendor_name,
            CASE WHEN r.KDATE IS NULL THEN 'none'
                WHEN r.KDATE - as_of() <= {param("contract_status", "expiring_days")}
                THEN 'expiring' ELSE 'active' END AS contract_status,
            r.contract, r.KDATE, r.KDATE - as_of() AS days_left
        FROM ({everyone}) e LEFT JOIN running r USING ({keys}) JOIN clean_vendors v USING (LIFNR)
        ORDER BY {keys}
    """,
    )
