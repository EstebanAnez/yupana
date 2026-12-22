"""Ready made tables for the AI analyst, written once by the metric engine.

The analyst writes plain SELECTs over these tables instead of rebuilding a metric in SQL, so its
answers always match the pages. `metrics` names the definitions in data/metrics.yaml that a table
answers; the analyst's checks use it (ai/checks.py).
"""

from dataclasses import dataclass, field

import pandas as pd
from duckdb import DuckDBPyConnection

from engine import metrics, quality, risk, scores
from engine.config import checks


@dataclass(frozen=True)
class MetricTable:
    description: str
    metrics: tuple[str, ...]
    columns: dict[str, str]  # notes on columns whose name does not say enough
    date: str = ""  # set when the table holds two years, so a question needs a period on it
    windows: dict[str, int] = field(default_factory=dict)  # columns with a fixed period, in days
    row: str = ""  # what one row is, for a sentence about a list of them ("" when no one word fits)


TABLES = {
    "vendor_facts": MetricTable(
        "One row per supplier with every supplier level metric, as of today. Start here for "
        "questions that compare or rank suppliers.",
        ("spend", "contract_status", "price_trend_12m", "on_time", "on_time_trend", "otif",
         "lead_time", "lead_time_trend", "lead_time_variability", "defect_ppm", "defect_p_chart",
         "negotiation_priority", "supplier_concentration", "production_order_risk"),
        {
            "region": "domestic (US), Mexico or Asia",
            "category": "material group name; category_code is MATKL. Each supplier has one",
            "spend_12m": "USD, last 12 months; spend_rank 1 is the largest",
            "top_20_percent": "true for the suppliers behind supplier_concentration = "
            "sum(spend_12m) FILTER (top_20_percent) / sum(spend_12m)",
            "no_agreement": "true when there is neither a contract nor a valid info record",
            "contract_status": "none, active or expiring (ends within 90 days)",
            "contract_end": "KDATE of the contract that ends last; days_left until then",
            "on_time_recent": "share of lines on time, last 90 days; on_time_before is 15 to 6 "
            "months ago; on_time_change is recent minus before",
            "lead_time_recent": "mean days, last 90 days; lead_time_before is the 12 months before",
            "lead_time_trend": "lead_time_recent / lead_time_before - 1",
            "quality_drift": "true when above the p chart limit in the last 3 months",
            "orders_at_risk": "production orders at risk in the next 30 days with this supplier",
            "negotiation_priority": "0 to 100 score; negotiation_rank 1 is first to talk to",
        },
        windows={"spend_12m": 365, "spend_rank": 365, "top_20_percent": 365,
                 "otif_12m": 365, "defect_ppm_12m": 365, "lead_time_12m": 365,
                 "lead_time_variability": 365, "price_trend_12m": 365, "on_time_recent": 90,
                 "on_time_change": 90, "lead_time_recent": 90, "lead_time_trend": 90},
        row="supplier",
    ),
    "spend_lines": MetricTable(
        "Every PO line with its supplier, part, category and buyer. Sum spend.",
        ("spend", "addressable_spend", "supplier_concentration"),
        {"spend": "USD, NULL for a price unit error",
         "addressable": "false for MRO and IT. addressable_spend = sum(spend) FILTER (addressable)",
         "preferred": "false for non preferred suppliers"},
        "BEDAT",
        row="PO line",
    ),
    "receipt_lines": MetricTable(
        "Every received PO line with its delivery result.",
        ("on_time", "in_full", "otif", "lead_time", "lead_time_variability"),
        {"on_time": "NULL when the promised or receipt date is not known",
         "otif": "on time and in full. Share = avg(otif::INT)",
         "lead_time": "days per line. Mean = avg(lead_time)",
         "region": "domestic (US), Mexico or Asia",
         "EINDT": "promised date", "BUDAT": "receipt date, NULL when it is an error",
         "received_on": "BUDAT, or the promised date when BUDAT is NULL. Use it for periods"},
        "received_on",
        row="received PO line",
    ),
    "category_facts": MetricTable(
        "One row per addressable category with its Kraljic quadrant.",
        ("kraljic_quadrant", "addressable_spend"),
        {"quadrant": "strategic, leverage, bottleneck or non_critical",
         "profit_impact": "share of addressable spend"},
        windows={"addressable_spend": 365, "profit_impact": 365, "lead_time": 365},
        row="category",
    ),
    "order_risk": MetricTable(
        "One row per production order starting in the next 30 days.",
        ("production_order_risk",),
        {"at_risk": "true when a component is not covered in time",
         "suppliers": "suppliers of the short components",
         "evidence": "the numbers behind the reasons, per supplier. Show it when asked why",
         "reasons": "comma separated: late_supplier, lead_time_rising, quality_drift, no_contract",
         "value_at_risk": "USD, 0 when not at risk"},
        row="production order",
    ),
    "order_risk_parts": MetricTable(
        "Only orders at risk: one row per order, short component and responsible supplier, with "
        "the numbers behind each reason. For the value of an order read order_risk.",
        ("production_order_risk",),
        {"short_qty": "units missing", "reasons": "reasons that apply to this supplier",
         "on_time": "share on time, last 90 days"},
    ),
    "order_open_supply": MetricTable(
        "Production orders starting in the next 30 days: one row per order, part it needs and "
        "supplier with an open purchase order line for that part, whether or not stock covers the "
        "part. Use it for which orders depend on a supplier.",
        ("production_order_risk", "on_time"),
        {"open_qty": "units on open PO lines", "next_promised": "earliest promised date",
         "on_time_recent": "the supplier's share on time, last 90 days",
         "late_supplier": "true when on_time_recent is below the limit for a late supplier"},
        windows={"on_time_recent": 90, "late_supplier": 90},
    ),
    "savings_lines": MetricTable(
        "PO lines bought below the previous price. Sum hard_savings.",
        ("hard_savings",), {"hard_savings": "USD per line. Never add to cost_avoidance"},
        "BEDAT",
        row="PO line",
    ),
    "avoidance_lines": MetricTable(
        "PO lines bought after a price increase notice. Sum cost_avoidance. "
        "EKGRP is the buyer who handled the notice.",
        ("cost_avoidance",), {"cost_avoidance": "USD per line. Never add to hard_savings"},
        "BEDAT",
        row="PO line",
    ),
    "maverick_lines": MetricTable(
        "PO lines that skipped an active contract. Sum spend for maverick_spend.",
        ("maverick_spend",),
        {"paid_above_contract": "USD per line", "preferred": "false for non preferred suppliers"},
        "BEDAT",
        row="PO line",
    ),
    "managed_lines": MetricTable(
        "Addressable PO lines (without MRO and ITSW).",
        ("spend_under_management", "addressable_spend"),
        {"managed": "true when on a contract or a valid info record. "
         "spend_under_management = sum(spend) FILTER (managed) / sum(spend)"},
        "BEDAT",
        row="PO line",
    ),
    "ppv_lines": MetricTable(
        "PO lines with their standard cost. Sum ppv.",
        ("ppv",), {"ppv": "USD per line, positive is unfavorable"},
        "BEDAT",
        row="PO line",
    ),
    "price_trends": MetricTable(
        "One row per supplier and part bought in both periods.",
        ("price_trend_12m",),
        {"price_trend_12m": "share, 0.06 is +6 percent",
         "price_recent": "average of the last 3 months; price_year_ago of the same 3 months a year "
         "earlier"},
        row="part",
    ),
    "price_spreads": MetricTable(
        "One row per part bought from at least two suppliers in the last 12 months.",
        ("price_spread",), {"price_spread": "share, 0.35 is 35 percent",
                            "cheapest_vendor": "supplier name, as is dearest_vendor"},
        windows={"price_spread": 365, "min_price": 365, "max_price": 365},
        row="part",
    ),
    "contracts_by_part": MetricTable(
        "Contract status per supplier and part.", ("contract_status",),
        {"contract_status": "none, active or expiring", "contract": "EBELN of the contract"},
        row="part",
    ),
    "defect_months": MetricTable(
        "Monthly p chart per supplier.", ("defect_p_chart", "defect_ppm"),
        {"drift": "true when defect_share is above upper_limit",
         "recent": "true for the last 3 months. A quality problem right now is drift AND recent"},
        "month",
        row="supplier month",
    ),
    "inspection_lots": MetricTable(
        "Inspection lots with their receipt date BUDAT.", ("defect_ppm",),
        {"rejected_qty": "defect_ppm = sum(rejected_qty) / sum(LOSMENGE) * 1e6"},
        "BUDAT",
        row="inspection lot",
    ),
    "stock_facts": MetricTable(
        "One row per part with demand.", ("safety_stock", "stock_cover_days"),
        {"stock_cover_days": "NULL when nothing is needed in the next 30 days"},
        row="part",
    ),
    "data_health": MetricTable(
        "One row: the overall data quality score.",
        ("data_health_score", "spend_at_stake"),
        {"score": "share of PO lines of the last 12 months that pass every check",
         "spend_at_stake": "USD on all flagged lines, each counted once",
         "expected_spend": "the same with price unit errors at the usual price"},
    ),
    "flagged_records": MetricTable(
        "One row per record flagged by a data quality check, from the raw data. A PO line flagged "
        "by two checks has two rows: for the total over all checks read data_health.",
        tuple(checks()),
        {"check_name": ", ".join(checks()),
         "spend_at_stake": "USD as keyed; expected_spend uses the median price for price errors",
         "EBELN": "NULL for duplicate_vendor, where LIFNR is the record",
         "golden_LIFNR": "the record to keep, for duplicate_vendor only"},
        row="flagged record",
    ),
}  # fmt: skip

REGION = "CASE v.LAND1 WHEN 'US' THEN 'domestic' WHEN 'MX' THEN 'Mexico' ELSE 'Asia' END"


def create(con: DuckDBPyConnection) -> None:
    """Write every table into the open DuckDB file."""
    names = """v.NAME1 AS vendor_name, m.MAKTX AS material_name, c.WGBEZ AS category_name,
        b.EKNAM AS buyer_name"""
    joins = """LEFT JOIN clean_vendors v ON v.LIFNR = l.LIFNR
        LEFT JOIN clean_MARA m ON m.MATNR = l.MATNR
        LEFT JOIN clean_T023T c ON c.MATKL = l.MATKL LEFT JOIN clean_T024 b ON b.EKGRP = l.EKGRP"""
    lines = {
        "spend_lines": (
            "po_lines",
            f"{metrics.addressable_condition()} AS addressable, v.preferred_flag AS preferred",
            "true",
        ),
        "savings_lines": (
            metrics.SAVINGS_LINES,
            "l.baseline_price, (l.baseline_price - l.price) * l.MENGE AS hard_savings",
            "true",
        ),
        "avoidance_lines": (
            metrics.AVOIDANCE_LINES,
            """l.announced_price, l.negotiated_price,
            (l.announced_price - l.negotiated_price) * l.MENGE AS cost_avoidance""",
            "true",
        ),
        "maverick_lines": (
            metrics.MAVERICK_LINES,
            """v.preferred_flag AS preferred, l.contract, l.contract_price,
            (l.price - l.contract_price) * l.MENGE AS paid_above_contract""",
            "true",
        ),
        "managed_lines": (metrics.MANAGED_LINES, "l.managed", metrics.addressable_condition()),
        "ppv_lines": (
            metrics.PPV_LINES,
            "l.std_price, (l.price - l.std_price) * l.MENGE AS ppv",
            "true",
        ),
    }
    for name, (source, extra, where) in lines.items():
        con.execute(f"""
            CREATE TABLE {name} AS
            SELECT l.EBELN, l.EBELP, l.BEDAT, l.LIFNR, l.MATNR, l.MATKL, l.EKGRP, {names},
                l.MENGE, l.price, l.spend, {extra}
            FROM {source} l {joins} WHERE {where} ORDER BY l.BEDAT, l.EBELN, l.EBELP
        """)
    con.execute(f"""
        CREATE TABLE receipt_lines AS
        SELECT l.EBELN, l.EBELP, l.BEDAT, l.EINDT, l.BUDAT, l.LIFNR, l.MATNR, l.MATKL, l.EKGRP,
            coalesce(l.BUDAT, l.EINDT, l.BEDAT) AS received_on,
            {names}, {REGION} AS region, l.MENGE, l.received_qty::BIGINT AS received_qty,
            l.on_time, l.in_full,
            CASE WHEN l.on_time IS NOT NULL THEN l.on_time AND l.in_full END AS otif,
            l.lead_time, l.days_late
        FROM delivery_lines l {joins} ORDER BY l.BUDAT, l.EBELN, l.EBELP
    """)
    con.execute(f"""
        CREATE TABLE inspection_lots AS
        SELECT l.PRUEFLOS, l.EBELN, l.EBELP, l.BUDAT, l.LIFNR, l.MATNR, l.MATKL, l.EKGRP, {names},
            l.LOSMENGE, l.rejected_qty, l.VCODE
        FROM {metrics.INSPECTION_LOTS} l {joins}
    """)

    vendor_names = dict(con.execute("SELECT LIFNR, NAME1 FROM clean_vendors").fetchall())
    parts = risk.production_order_risk(con)
    orders = risk.risk_summary(con, parts)
    drifting = metrics.drifting_vendors(con)
    chart = metrics.defect_p_chart(con)
    chart["recent"] = chart["month"] >= metrics.first_drift_month(con)
    frames = {
        "order_risk": orders.assign(
            reasons=orders["reasons"].map(", ".join),
            short_components=orders["short_components"].map(", ".join),
            suppliers=orders["AUFNR"].map(parts.groupby("AUFNR")["vendor_name"].agg(_join)),
            evidence=orders["AUFNR"].map(_evidence(con, parts)),
        ),
        "order_risk_parts": parts.assign(reasons=parts["reasons"].map(", ".join)),
        "order_open_supply": risk.open_supply(con),
        "price_trends": metrics.price_trend_12m(con),
        "price_spreads": _named(metrics.price_spread(con), vendor_names),
        "contracts_by_part": metrics.contract_status(con, by="material"),
        "defect_months": chart,
        "stock_facts": metrics.safety_stock(con).merge(
            metrics.stock_cover_days(con),
            on=["MATNR", "material_name", "MATKL", "stock"],
            how="outer",
        ),
        "category_facts": scores.kraljic_quadrant(con),
        "vendor_facts": vendor_facts(con, parts, drifting),
        "data_health": _data_health(con),
        "flagged_records": _flagged_records(con),
    }
    for name, frame in frames.items():
        con.register("frame", frame)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM frame")
        con.unregister("frame")


def _named(spreads: pd.DataFrame, names: dict[str, str]) -> pd.DataFrame:
    return spreads.assign(
        **{side: spreads[side].map(names) for side in ("cheapest_vendor", "dearest_vendor")}
    )


def _join(names: pd.Series) -> str:
    return ", ".join(names.drop_duplicates())


def _evidence(con, parts: pd.DataFrame) -> dict[str, str]:
    """Per order at risk, the numbers behind each supplier's reasons in words."""
    on_time = metrics.on_time_trend(con)[["LIFNR", "on_time_before"]]
    lead = metrics.lead_time_trend(con)[["LIFNR", "lead_time_before", "lead_time_recent"]]
    drift = metrics.drifting_vendors(con).sort_values("defect_share")
    drift = drift.drop_duplicates("LIFNR", keep="last")[["LIFNR", "defect_share", "upper_limit"]]
    rows = parts.drop_duplicates(["AUFNR", "LIFNR"])
    for numbers in (on_time, lead, drift):
        rows = rows.merge(numbers, on="LIFNR", how="left")
    found: dict[str, list[str]] = {}
    for row in rows.itertuples():
        words = []
        if "late_supplier" in row.reasons:
            before = "" if pd.isna(row.on_time_before) else f"{row.on_time_before:.0%} to "
            words.append(f"on time {before}{row.on_time:.0%}")
        if "lead_time_rising" in row.reasons:
            words.append(f"lead time {row.lead_time_before:.0f} to {row.lead_time_recent:.0f} days")
        if "quality_drift" in row.reasons:
            words.append(f"defects {row.defect_share:.2%} with a limit of {row.upper_limit:.2%}")
        if "no_contract" in row.reasons:
            words.append("no contract")
        line = f"{row.vendor_name}: {', '.join(words) or 'not enough on order'}"
        found.setdefault(row.AUFNR, []).append(line)
    return {order: "; ".join(lines) for order, lines in found.items()}


def vendor_facts(con, risky_parts: pd.DataFrame, drifting: pd.DataFrame) -> pd.DataFrame:
    vendors = con.execute(f"""
        SELECT v.LIFNR, v.NAME1 AS vendor_name, v.LAND1 AS country,
            {REGION} AS region,
            v.preferred_flag AS preferred, c.WGBEZ AS category, p.MATKL AS category_code
        FROM clean_vendors v
        LEFT JOIN (SELECT LIFNR, mode(MATKL) AS MATKL FROM po_lines GROUP BY LIFNR) p USING (LIFNR)
        LEFT JOIN clean_T023T c USING (MATKL)
    """).df()  # fmt: skip
    ranked = scores.negotiation_priority(con)
    ranked["negotiation_reasons"] = [scores.reason_words(row) for row in ranked.to_dict("records")]
    top = metrics.supplier_concentration(con)["top_vendors"].iloc[0]
    ranked["top_20_percent"] = ranked["annual_spend"].rank(ascending=False, method="first") <= top
    trend = metrics.price_trend_12m(con, by="vendor")[["LIFNR", "price_trend_12m"]]
    contracts = metrics.contract_status(con)
    on_time = metrics.on_time_trend(con)
    on_time["on_time_change"] = on_time["on_time_recent"] - on_time["on_time_before"]
    lead = metrics.lead_time_trend(con)
    spread = metrics.lead_time_variability(con)
    orders = risky_parts.groupby("LIFNR")["AUFNR"].nunique().rename("orders_at_risk")
    frame = vendors
    for part in (
        trend,
        ranked[["LIFNR", "annual_spend", "spend_rank", "top_20_percent", "otif", "defect_ppm",
                "has_info_record", "score", "rank", "negotiation_reasons"]],
        contracts[["LIFNR", "contract_status", "KDATE", "days_left"]],
        on_time[["LIFNR", "on_time_before", "on_time_recent", "on_time_change"]],
        lead[["LIFNR", "lead_time_before", "lead_time_recent", "lead_time_trend"]],
        spread[["LIFNR", "lead_time", "lead_time_variability"]],
        orders.reset_index(),
    ):  # fmt: skip
        frame = frame.merge(part, on="LIFNR", how="left")
    frame["no_agreement"] = (frame["contract_status"] == "none") & (
        frame.pop("has_info_record") != True  # noqa: E712  a vendor without orders has no value
    )
    frame["orders_at_risk"] = frame["orders_at_risk"].fillna(0).astype(int)
    frame["quality_drift"] = frame["LIFNR"].isin(drifting["LIFNR"])
    return frame.rename(
        columns={
            "annual_spend": "spend_12m",
            "otif": "otif_12m",
            "defect_ppm": "defect_ppm_12m",
            "lead_time": "lead_time_12m",
            "KDATE": "contract_end",
            "score": "negotiation_priority",
            "rank": "negotiation_rank",
        }
    )


def _data_health(con) -> pd.DataFrame:
    row = {**quality.data_health_score(con), **quality.spend_at_stake(con)}
    row.pop("sql")
    return pd.DataFrame([row])


def _flagged_records(con) -> pd.DataFrame:
    columns = {"NAME1": "vendor_name", "MAKTX": "material_name", "spend": "spend_at_stake"}
    frames = []
    for name, result in quality.run_all_checks(con).items():
        rows = result.rows.rename(columns=columns).assign(check_name=name)
        if "expected_spend" not in rows:
            rows["expected_spend"] = rows["spend_at_stake"]
        wanted = ["check_name", "EBELN", "EBELP", "BEDAT", "LIFNR", "vendor_name", "MATNR",
                  "material_name", "EKGRP", "spend_at_stake", "expected_spend",
                  "golden_LIFNR"]  # fmt: skip
        frames.append(rows.reindex(columns=wanted))
    return pd.concat(frames, ignore_index=True)
