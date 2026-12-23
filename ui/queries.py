"""Data for every page: plain functions of a connection and filters, without Streamlit.

Numbers come from the engine. This module only picks, joins and words them.
"""

import math
from dataclasses import dataclass

import pandas as pd

from ai import brief
from engine import metrics, quality, risk, scenario, scores
from engine.config import param
from engine.sql import query
from ui import text


@dataclass(frozen=True)
class Filters:
    buyer: tuple[str, ...] = ()
    category: tuple[str, ...] = ()
    vendor: tuple[str, ...] = ()
    months: int = 12

    @property
    def only(self) -> dict[str, tuple[str, ...]]:
        return {"buyer": self.buyer, "category": self.category, "vendor": self.vendor}

    def keep(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Filter rows by whichever of EKGRP, MATKL and LIFNR the frame has."""
        for column, keys in (
            ("EKGRP", self.buyer),
            ("MATKL", self.category),
            ("LIFNR", self.vendor),
        ):
            if keys and column in frame:
                frame = frame[frame[column].isin(keys)]
        return frame.reset_index(drop=True)


def page_totals(con) -> dict:
    """The page totals an analyst answer must match to be verified (ui/verify.py)."""
    from ui import verify

    return verify.page_totals(con)


def health_card(con) -> dict:
    """The sidebar card on every page: the data health score and the data date."""
    return {
        "score": quality.data_health_score(con)["score"],
        "as_of": con.execute("SELECT as_of()").fetchall()[0][0],
    }


def options(con) -> dict:
    """Choices for the filter bar: key -> name. Only what Kestrova buys."""

    def names(sql):
        return dict(con.execute(sql).fetchall())

    return {
        "as_of": con.execute("SELECT as_of()").fetchall()[0][0],
        "buyer": names("SELECT EKGRP, EKNAM FROM clean_T024 ORDER BY EKNAM"),
        "category": names("""
            SELECT MATKL, WGBEZ FROM clean_T023T
            WHERE MATKL IN (SELECT MATKL FROM po_lines) ORDER BY WGBEZ
        """),
        "vendor": names("SELECT LIFNR, NAME1 FROM clean_vendors ORDER BY upper(NAME1)"),
    }


def _owner(con, key: str) -> pd.DataFrame:
    """Category and usual buyer of each purchased part (MATNR) or supplier (LIFNR)."""
    return query(
        con,
        f"SELECT {key}, mode(MATKL) AS MATKL, mode(EKGRP) AS EKGRP FROM po_lines GROUP BY {key}",
    )


# ------------------------------------------------------------------ data health


def _issue(check: str, row) -> tuple[str, str]:
    """What is wrong with a flagged record and how to fix it, in one line each."""
    if check == "duplicate_vendor":
        if row.is_golden:
            return "Entered twice", "Keep this record"
        return f"Same supplier as {row.golden_LIFNR}", f"Merge into {row.golden_LIFNR}"
    if check == "price_unit_error":
        usual = text.price(row.median_price)
        if not (math.isfinite(row.times_median) and row.times_median > 0):  # a usual price of 0
            return f"{text.price(row.NETPR)} each, usually {usual}", "Check the price"
        unit = 10 ** round(math.log10(row.times_median))
        return (
            f"{text.price(row.NETPR)} each, usually {usual}",
            f"Price unit to {unit:,}",
        )
    if check == "gr_before_po":
        days = text.count(int(row.days_before_po), "day")
        return f"Received {days} early", "Fix receipt date"
    return "No promised delivery date", "Add promised date"


def fix_list(con, checks: dict[str, quality.CheckResult]) -> pd.DataFrame:
    """One row per flagged record, largest spend first."""
    parts, vendors = (
        _owner(con, "MATNR").set_index("MATNR"),
        _owner(con, "LIFNR").set_index("LIFNR"),
    )
    buyers = options(con)["buyer"]
    golden = dict(con.execute("SELECT LIFNR, golden_LIFNR FROM dq_vendor_map").fetchall())
    duplicates = set(checks["duplicate_vendor"].rows["LIFNR"])
    year_ago = con.execute("SELECT (as_of() - INTERVAL 12 MONTH)::DATE").fetchall()[0][0]
    rows = []
    for name, result in checks.items():
        for row in result.rows.itertuples():
            issue, fix = _issue(name, row)
            is_vendor = name == "duplicate_vendor"
            supplier = golden[row.LIFNR]
            buyer = vendors["EKGRP"].get(supplier) if is_vendor else row.EKGRP
            rows.append(
                {
                    "check": name,
                    "record": f"Supplier {row.LIFNR}"
                    if is_vendor
                    else f"{row.EBELN} / {row.EBELP}",
                    "EBELN": None if is_vendor else row.EBELN,
                    "EBELP": None if is_vendor else int(row.EBELP),
                    "LIFNR": supplier,
                    "vendor_name": row.NAME1,
                    "MATNR": None if is_vendor else row.MATNR,
                    "material_name": "All parts" if is_vendor else row.MAKTX,
                    "MATKL": vendors["MATKL"].get(supplier)
                    if is_vendor
                    else parts["MATKL"].get(row.MATNR),
                    "EKGRP": buyer,
                    "buyer_name": buyers.get(buyer, ""),
                    "BEDAT": None if is_vendor else row.BEDAT,
                    "issue": issue,
                    "fix": fix,
                    "spend": float(row.spend),
                    "expected_spend": float(getattr(row, "expected_spend", row.spend)),
                    # This line is already part of the 12 month spend of a duplicate record.
                    "in_duplicate": not is_vendor
                    and row.LIFNR in duplicates
                    and row.BEDAT.date() > year_ago,
                }
            )
    frame = pd.DataFrame(rows)
    return frame.sort_values(["spend", "record"], ascending=[False, True], ignore_index=True)


def fix_list_totals(fixes: pd.DataFrame) -> tuple[float, float]:
    """Spend as keyed and at normal prices, each PO line counted once, like spend_at_stake."""
    once = fixes
    if (fixes["check"] == "duplicate_vendor").any():
        once = fixes[~fixes["in_duplicate"]]
    return float(once["spend"].sum()), float(once["expected_spend"].sum())


def data_health(con, filters: Filters) -> dict:
    checks = quality.run_all_checks(con)
    score, stake = quality.data_health_score(con), quality.spend_at_stake(con)
    fixes = fix_list(con, checks)
    lines = fixes[fixes["check"] != "duplicate_vendor"]
    by_buyer = (
        lines.groupby(["buyer_name", "check"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=[c for c in checks if c != "duplicate_vendor"], fill_value=0)
    )
    return {
        "score": score | {"duplicate_lines": quality.duplicate_record_lines(con)},
        "stake": stake,
        "checks": {
            name: {
                "count": c.count,
                "spend_at_stake": c.spend_at_stake,
                "expected_spend": c.expected_spend,
            }
            for name, c in checks.items()
        },
        "rank": quality.duplicate_vendor_rank(con),
        "fixes": filters.keep(fixes),
        "by_buyer": by_buyer.loc[by_buyer.sum(axis=1).sort_values().index],
        "sql": {"data_health_score": score["sql"], "spend_at_stake": stake["sql"]}
        | {name: c.rows.attrs["sql"] for name, c in checks.items()},
    }


def flagged_record(con, check: str, ebeln: str | None, ebelp: int | None) -> dict:
    """Everything the drawer shows for one flagged PO line, or for the duplicate supplier."""
    sql = quality.run_check(con, check).rows.attrs["sql"]
    if check == "duplicate_vendor":
        rank = quality.duplicate_vendor_rank(con)
        return {"rank": rank, "golden": rank["golden_LIFNR"][0], "sql": sql}
    line = con.execute(
        """
        SELECT p.EBELN, p.EBELP, k.BEDAT, k.LIFNR, v.NAME1 AS vendor_name, p.MATNR,
            m.MAKTX AS material_name, b.EKNAM AS buyer_name, p.MENGE, p.NETPR, p.PEINH,
            p.NETPR * p.MENGE / p.PEINH AS spend, s.EINDT, r.BUDAT, r.MENGE AS received_qty,
            e.median_price, e.median_price * p.MENGE AS expected_spend, d.golden_LIFNR
        FROM EKPO p JOIN EKKO k USING (EBELN) JOIN LFA1 v USING (LIFNR) JOIN MARA m USING (MATNR)
        JOIN T024 b USING (EKGRP) JOIN dq_vendor_map d USING (LIFNR)
        LEFT JOIN EKET s ON s.EBELN = p.EBELN AND s.EBELP = p.EBELP
        LEFT JOIN EKBE r ON r.EBELN = p.EBELN AND r.EBELP = p.EBELP
        LEFT JOIN dq_price_unit_error e ON e.EBELN = p.EBELN AND e.EBELP = p.EBELP
        WHERE p.EBELN = ? AND p.EBELP = ?
        """,
        [ebeln, ebelp],
    ).df()
    others = con.execute(
        """
        SELECT p.EBELN, p.EBELP, k.BEDAT, v.NAME1 AS vendor_name, p.MENGE, p.NETPR, s.EINDT, r.BUDAT
        FROM EKPO p JOIN EKKO k USING (EBELN) JOIN LFA1 v USING (LIFNR)
        LEFT JOIN EKET s ON s.EBELN = p.EBELN AND s.EBELP = p.EBELP
        LEFT JOIN EKBE r ON r.EBELN = p.EBELN AND r.EBELP = p.EBELP
        WHERE k.BSTYP = 'F' AND p.MATNR = ? AND p.EBELN <> ? ORDER BY k.BEDAT DESC LIMIT 8
        """,
        [line["MATNR"][0], ebeln],
    ).df()
    line = line.iloc[0]
    return {"line": line, "others": others, "golden": line["golden_LIFNR"], "sql": sql}


# ------------------------------------------------------------------ supply risk


def supplier_delivery(con, filters: Filters) -> pd.DataFrame:
    """One row per supplier: on time and lead time now against before, steepest rise first."""
    only = filters.only
    on_time = metrics.on_time_trend(con, only)
    lead = metrics.lead_time_trend(con, only)
    spread = metrics.lead_time_variability(con, only=only)[["LIFNR", "lead_time_variability"]]
    monthly = metrics.on_time(con, by=["vendor", "month"], only=only)
    lines = monthly.groupby("LIFNR")["on_time"].agg(list).rename("on_time_by_month")
    country = query(con, "SELECT LIFNR, LAND1 FROM clean_vendors")
    drifting = set(metrics.drifting_vendors(con)["LIFNR"])
    frame = (
        lead.drop(columns=["recent_lines"])
        .merge(on_time.drop(columns=["vendor_name"]), on="LIFNR", how="left")
        .merge(spread, on="LIFNR", how="left")
        .merge(country, on="LIFNR", how="left")
        .merge(lines, on="LIFNR", how="left")
    )
    late = frame["on_time_recent"] < param("production_order_risk", "late_supplier_below")
    rising = frame["lead_time_trend"] > param("production_order_risk", "lead_time_rising_above")
    drift = frame["LIFNR"].isin(drifting)
    frame["quality_drift"] = drift
    # Suppliers are never "At risk": that word is kept for production orders (docs/BRAND.md).
    frame["status"] = [
        text.NEEDS_REVIEW if a or b or c else text.OK
        for a, b, c in zip(late, rising, drift, strict=True)
    ]
    frame["why"] = [
        text.REASONS["late_supplier"] if a
        else text.REASONS["quality_drift"] if c
        else text.REASONS["lead_time_rising"] if b
        else text.OK
        for a, b, c in zip(late, rising, drift, strict=True)
    ]  # fmt: skip
    urgency = [0 if a or c else 1 if b else 2 for a, b, c in zip(late, rising, drift, strict=True)]
    order = frame.assign(urgency=urgency).sort_values(
        ["urgency", "lead_time_trend"], ascending=[True, False]
    )
    order = order.drop(columns="urgency").reset_index(drop=True)
    order.attrs["sql"] = {
        "on_time_trend": on_time.attrs["sql"],
        "lead_time_trend": lead.attrs["sql"],
        "lead_time_variability": spread.attrs["sql"],
    }
    return order


def supply_risk(con, filters: Filters) -> dict:
    risky = risk.production_order_risk(con)
    details = risky.merge(_owner(con, "MATNR"), on="MATNR", how="left")
    summary = risk.risk_summary(con, risky)
    # The filters choose the orders. Each chosen order then shows all its parts and reasons.
    chosen = set(filters.keep(details)["AUFNR"])
    kept = details[details["AUFNR"].isin(chosen)]
    suppliers = kept.groupby("AUFNR")["vendor_name"].agg(lambda x: sorted(set(x)))
    summary["suppliers"] = [suppliers.get(a, []) for a in summary["AUFNR"]]
    orders = summary[summary["AUFNR"].isin(chosen)]
    delivery = supplier_delivery(con, filters)
    return {
        "orders": orders.reset_index(drop=True),
        "covered": summary[~summary["at_risk"]].reset_index(drop=True),
        "orders_in_horizon": len(summary),
        "value_at_risk": float(orders["value_at_risk"].sum()),
        "short_components": kept["MATNR"].nunique(),
        "suppliers_involved": sorted(set(kept["LIFNR"])),
        "active_suppliers": len(delivery),
        "delivery": delivery,
        "sql": {"production_order_risk": risky.attrs["sql"]} | delivery.attrs["sql"],
    }


def what_if_options(con) -> dict:
    """What the what-if panel offers, all from the baseline run: who to delay, which open PO
    lines to expedite, which drifting suppliers to set back to normal, which part to stock."""
    details = risk.production_order_risk(con)
    summary = risk.risk_summary(con, details)
    value = details.merge(summary[["AUFNR", "value_at_risk"]], on="AUFNR")
    by_vendor = value.groupby(["LIFNR", "vendor_name"])["value_at_risk"].sum()
    vendors = by_vendor.sort_values(ascending=False).reset_index()
    by_part = value.groupby(["MATNR", "component"])["value_at_risk"].sum()
    components = by_part.sort_values(ascending=False).reset_index()
    needed = details.groupby("MATNR")["need_date"].min()
    lines = risk.unreceived_lines(con, sorted(details["MATNR"].unique()))
    lines = lines[lines["state"] == "open"].reset_index(drop=True) if len(lines) else lines
    if len(lines):
        lines["needed_by"] = lines["MATNR"].map(needed)
    drift = metrics.drifting_vendors(con)
    drift = drift[drift["LIFNR"].isin(set(details["LIFNR"]))]
    latest = drift.sort_values("month").groupby(["LIFNR", "vendor_name"]).last().reset_index()
    names = con.sql("SELECT LIFNR, NAME1 FROM clean_vendors").df()
    return {
        "as_of": con.execute("SELECT as_of()").fetchone()[0],
        "vendors": vendors,  # at risk suppliers, most value first
        "names": dict(zip(names["LIFNR"], names["NAME1"], strict=True)),
        "components": components,
        "lines": lines,
        "drifting": latest[["LIFNR", "vendor_name", "defect_share", "pbar"]],
        "baseline": summary,
    }


def what_if(con, scenario_text: str) -> scenario.Result:
    """A scenario against the baseline, cached by its URL text."""
    return scenario.run(con, scenario.Scenario.from_text(scenario_text))


def orders_with_details(con) -> list[str]:
    """Production orders the order drawer can open: those starting in the next 30 days."""
    return risk.risk_summary(con)["AUFNR"].tolist()


def order_detail(con, aufnr: str) -> dict:
    """One at risk production order: header, short parts with evidence, PO lines on the way."""
    details = risk.production_order_risk(con)
    summary = risk.risk_summary(con, details)
    parts = details[details["AUFNR"] == aufnr].reset_index(drop=True)
    suppliers = {
        lifnr: {
            "on_time": metrics.on_time_trend(con, {"vendor": [lifnr]}).iloc[0].to_dict(),
            "lead_time": metrics.lead_time_trend(con, {"vendor": [lifnr]}).iloc[0].to_dict(),
        }
        for lifnr in parts["LIFNR"].unique()
    }
    drift = metrics.drifting_vendors(con)
    return {
        "order": summary[summary["AUFNR"] == aufnr].iloc[0],
        "parts": parts,
        "suppliers": suppliers,
        "drift": drift[drift["LIFNR"].isin(suppliers)].reset_index(drop=True),
        "incoming": risk.unreceived_lines(con, sorted(parts["MATNR"].unique())),
        "sql": details.attrs["sql"],
    }


def lead_time_history(con, vendors: tuple[str, ...], months: int) -> dict:
    """Monthly lead time and on time share per supplier, with the normal lead time range."""
    only = {"vendor": vendors}
    return {
        "lead_time": metrics.lead_time(con, by=["vendor", "month"], months=months, only=only),
        "on_time": metrics.on_time(con, by=["vendor", "month"], months=months, only=only),
        "normal": metrics.lead_time_trend(con, only).set_index("LIFNR"),
        "on_time_trend": metrics.on_time_trend(con, only).set_index("LIFNR"),
    }


# ------------------------------------------------------------------ spend and savings


def contract_actions(con, filters: Filters) -> pd.DataFrame:
    """Suppliers whose agreement needs a decision: none, expiring, or parts bought around it."""
    only, months = filters.only, filters.months
    addressable = metrics.addressable_spend(con, by="vendor", months=months, only=only)
    managed = metrics.spend_under_management(con, by="vendor", months=months, only=only)
    maverick = metrics.maverick_spend(con, by="vendor", months=months, only=only)
    contracts = metrics.contract_status(con)
    trend = metrics.price_trend_12m(con, by="vendor")
    frame = (
        addressable.drop(columns="po_lines")
        .merge(managed[["LIFNR", "spend_under_management"]], on="LIFNR", how="left")
        .merge(maverick[["LIFNR", "maverick_spend", "paid_above_contract"]], on="LIFNR", how="left")
        .merge(contracts.drop(columns="vendor_name"), on="LIFNR", how="left")
        .merge(trend[["LIFNR", "price_trend_12m"]], on="LIFNR", how="left")
        .fillna({"maverick_spend": 0.0, "paid_above_contract": 0.0})
    )
    no_agreement = (frame["contract_status"] == "none") & (frame["spend_under_management"] == 0)
    expiring = frame["contract_status"] == "expiring"
    frame["problem"] = [
        "No contract or info record"
        if a
        else f"Contract ends in {int(days)} days"
        if b
        else "Bought around a contract"
        if m
        else ""
        for a, b, m, days in zip(
            no_agreement, expiring, frame["maverick_spend"] > 0, frame["days_left"], strict=True
        )
    ]
    return frame[frame["problem"] != ""].reset_index(drop=True)


def whole_months(con, frame: pd.DataFrame, months: int) -> pd.DataFrame:
    """Rows of the months that lie fully inside the period. A partial month looks like a drop."""
    as_of = pd.Timestamp(con.execute("SELECT as_of()").fetchall()[0][0])
    first = frame["month"] > as_of - pd.DateOffset(months=months)
    last = frame["month"] + pd.offsets.MonthEnd(0) <= as_of
    return frame[first & last]


def spend_and_savings(con, filters: Filters) -> dict:
    only, months = filters.only, filters.months
    pareto = metrics.pareto_curve(con, months, only)
    trend = metrics.spend(con, by=["vendor", "month"], months=months, only=only)
    trend = whole_months(con, trend, months)
    # Every month of the window gets a point, also the ones without an order.
    trend = trend.pivot_table(index="LIFNR", columns="month", values="spend", fill_value=0)
    trend = pd.Series(trend.to_numpy().tolist(), index=trend.index, name="spend_by_month")
    pareto = pareto.merge(trend, on="LIFNR", how="left").merge(
        metrics.contract_status(con)[["LIFNR", "contract_status"]], on="LIFNR", how="left"
    )
    hard = metrics.hard_savings(con, by="buyer", months=months, only=only)
    avoided = metrics.cost_avoidance(con, by="buyer", months=months, only=only)
    savings = hard[["EKGRP", "buyer_name", "hard_savings"]].merge(
        avoided[["EKGRP", "buyer_name", "cost_avoidance"]], on=["EKGRP", "buyer_name"], how="outer"
    )
    savings[["hard_savings", "cost_avoidance"]] = savings[
        ["hard_savings", "cost_avoidance"]
    ].fillna(0.0)
    totals = {
        "spend": metrics.spend(con, months=months, only=only),
        "hard_savings": metrics.hard_savings(con, months=months, only=only),
        "cost_avoidance": metrics.cost_avoidance(con, months=months, only=only),
        "spend_under_management": metrics.spend_under_management(con, months=months, only=only),
        "maverick_spend": metrics.maverick_spend(con, months=months, only=only),
        "supplier_concentration": metrics.supplier_concentration(con, months, only),
    }
    return {
        "spend": float(totals["spend"]["spend"].fillna(0)[0]),
        "hard_savings": float(totals["hard_savings"]["hard_savings"][0]),
        "cost_avoidance": float(totals["cost_avoidance"]["cost_avoidance"][0]),
        "maverick_spend": float(totals["maverick_spend"]["maverick_spend"][0]),
        "paid_above_contract": float(totals["maverick_spend"]["paid_above_contract"][0]),
        "spend_under_management": totals["spend_under_management"]["spend_under_management"][0],
        "managed_spend": float(totals["spend_under_management"]["managed_spend"][0]),
        "addressable_spend": float(totals["spend_under_management"]["addressable_spend"][0]),
        "concentration": totals["supplier_concentration"].iloc[0].to_dict() if len(pareto) else {},
        "pareto": pareto,
        "by": {
            name: metrics.spend(con, by=name, months=months, only=only)
            for name in ("category", "buyer", "month")
        },
        "savings": savings.sort_values("hard_savings", ascending=False, ignore_index=True),
        "actions": contract_actions(con, filters),
        "trends": {
            name: whole_months(
                con, getattr(metrics, name)(con, by="month", months=months, only=only), months
            )[name]
            .fillna(0)
            .tolist()
            for name in ("spend", "hard_savings", "cost_avoidance", "spend_under_management")
        },
        "sql": {name: frame.attrs.get("sql", "") for name, frame in totals.items()},
    }


# ------------------------------------------------------------------ supplier drawer


Weights = tuple[tuple[str, float], ...]  # (factor, weight), so a cached result can be found by it


def negotiation(con, weights: Weights) -> pd.DataFrame:
    """Every supplier with its score, the main reasons in words, category and usual buyer."""
    ranked = scores.negotiation_priority(con, dict(weights))
    sql = ranked.attrs["sql"]
    factors = [name for name, _ in weights]
    ranked["reasons"] = [scores.reason_words(row) for row in ranked.to_dict("records")]
    ranked["factors"] = [
        [(name, scores.factor_words(row, name), row[f"points_{name}"]) for name in factors]
        for row in ranked.to_dict("records")
    ]
    names = dict(con.execute("SELECT MATKL, WGBEZ FROM clean_T023T").fetchall())
    ranked = ranked.merge(_owner(con, "LIFNR"), on="LIFNR", how="left")
    ranked["category_name"] = ranked["MATKL"].map(names)
    ranked.attrs["sql"] = sql
    return ranked


def suppliers(con, filters: Filters, weights: Weights) -> dict:
    """Who to talk to first, and the Kraljic quadrant of every category."""
    ranked = negotiation(con, weights)
    sql = ranked.attrs["sql"]
    shown = filters.keep(ranked)
    quadrants = scores.kraljic_quadrant(con)
    no_agreement = shown[(shown["contract_status"] == "none") & (shown["has_info_record"] == False)]  # noqa: E712
    expiring = shown[shown["contract_status"] == "expiring"]
    return {
        "ranked": shown,
        "suppliers": len(ranked),
        "no_agreement": (len(no_agreement), float(no_agreement["annual_spend"].sum())),
        "expiring": (len(expiring), float(expiring["annual_spend"].sum())),
        "no_agreement_rows": no_agreement,
        "expiring_rows": expiring,
        "quadrants": quadrants,
        "sql": {"negotiation_priority": sql, "kraljic_quadrant": quadrants.attrs["sql"]},
    }


def brief_facts(con, lifnr: str) -> list[brief.Fact]:
    return brief.facts(con, lifnr)


def supplier_profile(con, lifnr: str) -> dict:
    """Facts for the supplier object page."""
    only = {"vendor": [lifnr]}
    vendor = con.execute("SELECT * FROM clean_vendors WHERE LIFNR = ?", [lifnr]).df().iloc[0]
    spend = metrics.pareto_curve(con)
    spend = spend[spend["LIFNR"] == lifnr]
    contract = metrics.contract_status(con).set_index("LIFNR").loc[lifnr]
    chart = metrics.defect_p_chart(con)
    prices = metrics.price_trend_12m(con)
    trend = metrics.price_trend_12m(con, by="vendor").set_index("LIFNR")["price_trend_12m"]
    risky = risk.production_order_risk(con)
    lines = con.execute(
        """
        SELECT l.EBELN, l.EBELP, l.BEDAT, m.MAKTX AS material_name, l.MENGE, l.price, l.spend,
            s.EINDT, d.BUDAT, d.days_late
        FROM po_lines l JOIN clean_MARA m USING (MATNR)
        LEFT JOIN clean_EKET s ON s.EBELN = l.EBELN AND s.EBELP = l.EBELP
        LEFT JOIN delivery_lines d ON d.EBELN = l.EBELN AND d.EBELP = l.EBELP
        WHERE l.LIFNR = ? ORDER BY l.BEDAT DESC, l.EBELN DESC, l.EBELP LIMIT 50
        """,
        [lifnr],
    ).df()

    def first(frame, column):
        return frame[column].iloc[0] if len(frame) else None

    otif = metrics.otif(con, only=only)
    ppm = metrics.defect_ppm(con, only=only)
    return {
        "vendor": vendor,
        "categories": list(metrics.spend(con, by="category", only=only)["category_name"]),
        "spend": first(spend, "spend"),
        "spend_rank": first(spend, "rank"),
        "contract": contract,
        "on_time": metrics.on_time_trend(con, only),
        "lead_time": metrics.lead_time_trend(con, only),
        "otif": first(otif, "otif"),
        "defect_ppm": first(ppm, "defect_ppm"),
        "price_trend": trend.get(lifnr),
        "history": lead_time_history(con, (lifnr,), 12),
        "p_chart": chart[chart["LIFNR"] == lifnr].tail(12).reset_index(drop=True),
        "prices": prices[prices["LIFNR"] == lifnr].reset_index(drop=True),
        "at_risk_orders": sorted(set(risky[risky["LIFNR"] == lifnr]["AUFNR"])),
        "lines": lines,
    }


def jump(con) -> pd.DataFrame:
    """Everything "Jump to anything" finds: production orders of the risk horizon, open PO lines
    and suppliers, each with the drawer it opens and its status word: At risk or OK for an order,
    Open for a PO line, and the supplier's reason from Suppliers."""
    summary = risk.risk_summary(con)
    orders = pd.DataFrame(
        {
            "group": "Order",
            "id": summary["AUFNR"].astype(str),
            "words": [
                f"{text.short_product(p)} · starts {text.day(d)}"
                for p, d in zip(summary["product"], summary["GSTRP"], strict=True)
            ],
            "status": [text.AT_RISK if r else text.OK for r in summary["at_risk"]],
            "target": [("order", str(a)) for a in summary["AUFNR"]],
        }
    )
    lines = con.execute(
        """
        SELECT p.EBELN, p.EBELP, k.LIFNR, m.MAKTX, p.MENGE, e.EINDT
        FROM clean_EKPO p JOIN clean_EKKO k USING (EBELN) JOIN clean_EKET e USING (EBELN, EBELP)
        JOIN clean_MARA m USING (MATNR)
        WHERE k.BSTYP = 'F' AND e.EINDT > as_of() AND NOT EXISTS (
            SELECT 1 FROM clean_EKBE b WHERE b.EBELN = p.EBELN AND b.EBELP = p.EBELP)
        ORDER BY e.EINDT, p.EBELN, p.EBELP
        """
    ).df()
    pos = pd.DataFrame(
        {
            "group": "PO",
            "id": [f"{n}/{i}" for n, i in zip(lines["EBELN"], lines["EBELP"], strict=True)],
            "words": [
                f"{name} · {qty:,.0f} · due {text.day(due)}"
                for name, qty, due in zip(
                    lines["MAKTX"], lines["MENGE"], lines["EINDT"], strict=True
                )
            ],  # fmt: skip
            "status": "Open",
            "target": [("supplier", str(v), "PO lines") for v in lines["LIFNR"]],
        }
    )
    delivery = supplier_delivery(con, Filters())
    vendors = pd.DataFrame(
        {
            "group": "Supplier",
            "id": delivery["vendor_name"],
            "words": [
                f"{country} · on time {text.percent(share, 0)}"
                for country, share in zip(
                    delivery["LAND1"], delivery["on_time_recent"], strict=True
                )
            ],  # fmt: skip
            "status": delivery["why"],
            "target": [("supplier", str(v)) for v in delivery["LIFNR"]],
        }
    )
    return pd.concat([orders, pos, vendors], ignore_index=True)
