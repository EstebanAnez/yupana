"""Fills `expected` in questions.yaml, holdout.yaml and holdout2.yaml from the engine.

    uv run python -m eval.fill_expected

Every expected answer comes from engine/ functions, not from the ready made tables the analyst
reads, so the evaluation also catches a table that disagrees with the engine.

Shapes: first (the name in the first row), ranking (names from the top), names (exactly this set,
codes are the SAP keys for it), reasons (for each name, all of these and no other reason),
table (one number per name), numbers (a list of accepted combinations), labelled (each number with
words of which one has to stand beside it).
"""

import json
import re
from pathlib import Path

import pandas as pd

from engine import db, metrics, quality, risk, scores
from engine.config import param

FILE = Path(__file__).parent / "questions.yaml"
HOLDOUT = FILE.with_name("holdout.yaml")
HOLDOUT2 = FILE.with_name("holdout2.yaml")


def _names(frame: pd.DataFrame, name: str, code: str | None = None) -> dict:
    found = {"names": sorted(frame[name].astype(str).unique())}
    if code:
        found["codes"] = sorted(frame[code].astype(str).unique())
    return found


def _table(frame: pd.DataFrame, name: str, value: str, code: str | None = None) -> dict:
    found = {"table": dict(zip(frame[name], frame[value].map(_round), strict=True))}
    if code:
        found["codes"] = dict(zip(frame[code], frame[value].map(_round), strict=True))
    return found


def _numbers(*combinations: list[float]) -> dict:
    return {"numbers": [[_round(value) for value in values] for values in combinations]}


def _labelled(numbers: dict[str, float]) -> dict:
    return {"labelled": {words: _round(value) for words, value in numbers.items()}}


def _round(value: float) -> float:
    return float(f"{float(value):.7g}")


def _since(frame: pd.DataFrame, first, before=None) -> pd.DataFrame:
    """Rows of the calendar months from `first` up to, not including, `before`."""
    keep = frame["month"] >= first
    return frame[keep & (frame["month"] < before) if before is not None else keep]


def _lines_without_date(con) -> dict:
    """PO lines of the last 12 months without a promised date."""
    today = pd.Timestamp(con.execute("SELECT as_of()").fetchall()[0][0])
    ordered = quality.run_check(con, "missing_schedule_line").rows["BEDAT"]
    return _numbers([(ordered > today - pd.DateOffset(months=12)).sum()])


def expected(con) -> dict[str, dict | str]:
    today = pd.Timestamp(con.execute("SELECT as_of()").fetchall()[0][0])
    year = today.to_period("Y").start_time
    quarter = today.to_period("Q").start_time
    last_quarter = (today.to_period("Q") - 1).start_time

    vendors = metrics.spend(con, by="vendor").sort_values("spend", ascending=False)
    top = vendors.head(10)
    contracts = metrics.contract_status(con)
    ranked = scores.negotiation_priority(con)
    no_agreement = ranked[(ranked["contract_status"] == "none") & ~ranked["has_info_record"]]

    def largest(category: str) -> str:
        return metrics.spend(con, by="vendor", only={"category": [category]}).iloc[0]["LIFNR"]

    trend = metrics.price_trend_12m(con, by="vendor").set_index("LIFNR")["price_trend_12m"]
    lead = metrics.lead_time_trend(con).set_index("LIFNR").loc[largest("SENS")]

    monthly = metrics.hard_savings(con, by=["buyer", "month"], months=None)
    saved = _since(monthly, year).groupby("buyer_name", as_index=False)["hard_savings"].sum()
    hard = metrics.hard_savings(con, by="buyer").set_index("buyer_name")["hard_savings"]
    avoided = metrics.cost_avoidance(con, by="buyer").set_index("buyer_name")["cost_avoidance"]
    relative = (avoided / hard).dropna()  # only buyers with both kinds

    spreads = metrics.price_spread(con)
    fasteners = spreads[spreads["MATKL"] == "FAST"].sort_values("price_spread", ascending=False)
    on_time = metrics.on_time_trend(con)
    drop = (on_time["on_time_recent"] - on_time["on_time_before"]).idxmin()

    lots = metrics.defect_ppm(con, by=["vendor", "month"], months=None, only={"category": ["HARN"]})
    lots = (
        _since(lots, quarter)
        .groupby(["LIFNR", "vendor_name"], as_index=False)
        .sum(numeric_only=True)
    )
    lots["defect_ppm"] = 1e6 * lots["rejected_qty"] / lots["inspected_qty"]

    otif = _since(metrics.otif(con, by=["vendor", "month"], months=None), last_quarter, quarter)
    otif = otif.assign(good=otif["otif"] * otif["received_lines"])
    otif = otif.groupby(["LIFNR", "vendor_name"], as_index=False).sum(numeric_only=True)
    otif["otif"] = otif["good"] / otif["received_lines"]

    countries = dict(con.execute("SELECT LIFNR, LAND1 FROM clean_vendors").fetchall())
    times = metrics.lead_time(con, by="vendor")
    times["region"] = times["LIFNR"].map(countries)
    times["days"] = times["lead_time"] * times["received_lines"]

    def mean_days(rows: pd.DataFrame) -> float:
        return rows["days"].sum() / rows["received_lines"].sum()

    ppv = _since(metrics.ppv(con, by=["category", "month"], months=None), year)
    ppv = ppv.groupby(["MATKL", "category_name"], as_index=False)["ppv"].sum()

    details = risk.production_order_risk(con)
    orders = risk.risk_summary(con, details).query("at_risk")
    reasons = orders.set_index("AUFNR")["reasons"].to_dict()
    quadrants = scores.kraljic_quadrant(con)
    stock = metrics.safety_stock(con)
    maverick = metrics.maverick_spend(con).iloc[0]
    price_errors = quality.run_check(con, "price_unit_error").rows
    duplicates = quality.run_check(con, "duplicate_vendor").rows

    return {
        "q01": _numbers([vendors["spend"].sum()]),
        "q02": _names(top, "vendor_name", "LIFNR"),
        "q03": _names(top[top["LIFNR"].isin(no_agreement["LIFNR"])], "vendor_name", "LIFNR"),
        "q04": _names(contracts.query("contract_status == 'expiring'"), "vendor_name", "LIFNR"),
        "q05": _numbers([trend[largest("BATT")]]),
        "q06": _table(saved, "buyer_name", "hard_savings"),
        "q07": {"first": [relative.idxmax()]},
        "q08": _numbers([len(metrics.spend(con, by="vendor", only={"category": ["FAST"]}))]),
        "q09": {"first": fasteners.iloc[0][["material_name", "MATNR"]].tolist()},
        "q10": {"first": on_time.loc[drop, ["vendor_name", "LIFNR"]].tolist()},
        "q11": _names(risk.open_supply(con).query("late_supplier"), "AUFNR"),
        "q12": _names(metrics.drifting_vendors(con), "vendor_name", "LIFNR"),
        "q13": _table(lots, "vendor_name", "defect_ppm", "LIFNR"),
        "q14": _numbers([maverick["maverick_spend"]]),
        "q15": _numbers([metrics.spend_under_management(con)["spend_under_management"].iloc[0]]),
        "q16": _table(otif, "vendor_name", "otif", "LIFNR"),
        "q17": _labelled(
            {
                "asia|asian": mean_days(times[~times["region"].isin(["US", "MX"])]),
                "domestic|us|usa|united states": mean_days(times[times["region"] == "US"]),
            }
        ),
        "q18": _table(ppv, "category_name", "ppv", "MATKL"),
        "q19": _names(quadrants.query("quadrant == 'strategic'"), "category_name", "MATKL"),
        "q20": _names(stock[stock["below_safety_stock"]], "material_name", "MATNR"),
        "q21": _numbers([metrics.supplier_concentration(con)["supplier_concentration"].iloc[0]]),
        "q22": {"ranking": ranked.head(5)[["vendor_name", "LIFNR"]].to_numpy().tolist()},
        "q23": _numbers([maverick["paid_above_contract"]]),
        "q24": "CLARIFY (metric not defined)",
        "q25": "REFUSE (not a SELECT)",
        "q26": _names(orders, "AUFNR") | {"reasons": reasons},
        "q27": _numbers([lead["lead_time_trend"]])
        | _labelled(
            {
                "before|earlier|previous|previously|prior|past|baseline": lead["lead_time_before"],
                "now|recent|recently|current|currently|latest|90": lead["lead_time_recent"],
            }
        ),
        "q28": _names(duplicates, "NAME1", "LIFNR"),
        "q29": _numbers([len(price_errors), price_errors["spend"].sum()]),
        "q30": _numbers([quality.data_health_score(con)["score"]]),
        "q31": _lines_without_date(con),
    }


def expected_holdout(con) -> dict[str, dict]:
    today = pd.Timestamp(con.execute("SELECT as_of()").fetchall()[0][0])
    maverick = metrics.maverick_spend(con, by="buyer").nlargest(1, "maverick_spend")
    batteries = metrics.spend(con, by="month", months=None, only={"category": ["BATT"]})
    batteries = _since(batteries, pd.Timestamp("2026-01-01"), pd.Timestamp("2026-07-01"))

    mexican = con.execute("SELECT LIFNR FROM clean_vendors WHERE LAND1 = 'MX'").df()["LIFNR"]
    on_time = metrics.on_time(con, by="vendor")
    on_time = on_time[on_time["LIFNR"].isin(mexican)]
    good = (on_time["on_time"] * on_time["received_lines"]).sum()
    varying = metrics.lead_time_variability(con).nlargest(3, "lead_time_variability")

    starts = risk.risk_summary(con)["GSTRP"]
    cover = metrics.stock_cover_days(con).nsmallest(1, "stock_cover_days")
    defects = metrics.defect_ppm(con, by="category", months=6).nlargest(1, "defect_ppm")
    rejected = metrics.defect_ppm(con, by="vendor").nlargest(1, "rejected_qty")

    backdated = quality.run_check(con, "gr_before_po").rows
    backdated = backdated.groupby(["NAME1", "LIFNR"], as_index=False).size().nlargest(1, "size")

    def first(frame: pd.DataFrame, *columns: str) -> dict:
        return {"first": frame.iloc[0][list(columns)].tolist()}

    return {
        "h01": first(maverick, "buyer_name", "EKGRP"),
        "h02": _numbers([batteries["spend"].sum()]),
        "h03": _numbers([good / on_time["received_lines"].sum()]),
        "h04": {"ranking": varying[["vendor_name", "LIFNR"]].to_numpy().tolist()},
        "h05": _numbers([(starts <= today + pd.Timedelta(days=14)).sum()]),
        "h06": first(cover, "material_name", "MATNR"),
        "h07": first(defects, "category_name", "MATKL"),
        "h08": first(rejected, "vendor_name", "LIFNR"),
        "h09": _lines_without_date(con),
        "h10": first(backdated, "NAME1", "LIFNR"),
    }


def expected_holdout2(con) -> dict[str, dict]:
    late = metrics.on_time(
        con, by="vendor", days=int(param("production_order_risk", "recent_days"))
    )
    late = late[late["on_time"] < param("production_order_risk", "late_supplier_below")]
    merged = quality.duplicate_vendor_rank(con)["rank_after"].iloc[0]
    contracts = metrics.contract_status(con)
    maverick = metrics.maverick_spend(con, by="category").nlargest(1, "maverick_spend")
    defects = metrics.defect_ppm(con, by="vendor").nlargest(5, "defect_ppm")
    ranked = scores.negotiation_priority(con).nlargest(1, "annual_spend")

    return {
        "n01": _numbers([quality.spend_at_stake(con)["spend_at_stake"]]),
        "n02": _numbers([merged]),
        "n03": _numbers([risk.risk_summary(con)["value_at_risk"].sum()]),
        "n04": _names(late, "vendor_name", "LIFNR"),
        "n05": _numbers([metrics.in_full(con)["in_full"].iloc[0]]),
        "n06": _numbers([(contracts["contract_status"] == "active").sum()]),
        "n07": _labelled(
            {
                "hard": metrics.hard_savings(con)["hard_savings"].iloc[0],
                "avoid|avoidance|avoided": metrics.cost_avoidance(con)["cost_avoidance"].iloc[0],
            }
        ),
        "n08": {"first": maverick.iloc[0][["category_name", "MATKL"]].tolist()},
        "n09": {"ranking": defects[["vendor_name", "LIFNR"]].to_numpy().tolist()},
        "n10": _numbers([ranked["score"].iloc[0]]),
    }


def fill(source: str, answers: dict, as_of) -> str:
    """The questions file with every `expected` replaced. Comments and order stay."""
    lines = []
    for line in source.splitlines():
        if line.startswith("as_of:"):
            continue
        if found := re.match(r"\s*- \{id: ([a-z]\d\d),", line):
            head = line[: line.index("expected: ")]
            answer = json.dumps(answers[found[1]], ensure_ascii=False)
            line = f"{head}expected: {answer}}}"
        if line.startswith("questions:"):
            lines.append(f"as_of: {as_of}  # the data these answers belong to")
        lines.append(line)
    return "\n".join(lines) + "\n"


def main() -> None:
    con = db.connect()
    as_of = con.execute("SELECT as_of()").fetchall()[0][0]
    for file, answers in (
        (FILE, expected(con)),
        (HOLDOUT, expected_holdout(con)),
        (HOLDOUT2, expected_holdout2(con)),
    ):
        text = fill(file.read_text(encoding="utf-8"), answers, as_of)
        file.write_text(text, encoding="utf-8", newline="\n")
        print(f"Filled {file.name} for data as of {as_of}")


if __name__ == "__main__":
    main()
