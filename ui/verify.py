"""Does an analyst answer agree with a page? Decides the gold Verified badge (docs/UI_DESIGN.md).

An answer is verified when it uses exactly one metric that a page also shows, has no filters and
no LIMIT, covers the page's window, and every total it reports equals the page engine's total for
that metric. Anything else gets no badge:
a filtered or partial answer may be right, but nothing on a page confirms it.
"""

import re
from dataclasses import dataclass, field

import pandas as pd

from engine import metrics, risk

TOLERANCE = 0.5  # dollars: sums of the same rows in two orders may differ in the last cent
# The window each page shows, as the plan's period may name it. Another window gets no comparison.
WINDOWS = {"Supply risk": ("30 days", "next month"), "Spend and savings": ("12 months",)}
LIMIT = re.compile(r"\blimit\b", re.IGNORECASE)  # a top N answer is not the page's total


@dataclass
class Check:
    what: str
    answer: float
    page: float

    @property
    def matches(self) -> bool:
        return abs(self.answer - self.page) <= TOLERANCE


@dataclass
class Result:
    page: str = ""
    checks: list[Check] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return bool(self.page and self.checks) and all(c.matches for c in self.checks)

    @property
    def detail(self) -> str:
        return f"matches {self.page}"


def page_totals(con) -> dict[str, dict]:
    """The totals each page shows, straight from the engine, unfiltered and over its default window.

    For each metric: the page, the key column whose distinct values are counted (or None), and the
    value columns whose sum is the page total.
    """
    summary = risk.risk_summary(con)
    at_risk = summary[summary["at_risk"]]
    spend_page = "Spend and savings"
    return {
        "production_order_risk": {
            "page": "Supply risk",
            "count": ("AUFNR", "orders at risk", len(at_risk)),
            "sum": ("value at risk", float(at_risk["value_at_risk"].sum())),
        },
        "hard_savings": {
            "page": spend_page,
            "sum": ("hard savings", float(metrics.hard_savings(con)["hard_savings"].iloc[0])),
        },
        "cost_avoidance": {
            "page": spend_page,
            "sum": ("cost avoidance", float(metrics.cost_avoidance(con)["cost_avoidance"].iloc[0])),
        },
        "spend": {
            "page": spend_page,
            "sum": ("spend", float(metrics.spend(con)["spend"].fillna(0).iloc[0])),
        },
    }


def _money_column(answer, columns: list[str]) -> str | None:
    """The answer's one money column that a headline totals, if there is exactly one.

    A "first" headline totals its column only when the answer has one row.
    """
    units = {c.name: c.unit for c in answer.plan.columns}
    one_row = len(answer.rows) == 1
    summed = {h.column for h in answer.plan.headlines if h.how == "sum" or one_row}
    found = [c for c in columns if units.get(c) == "usd" and c in summed]
    return found[0] if len(found) == 1 else None


def check(answer, totals: dict[str, dict]) -> Result:
    """Compare an answer with the page totals. No badge unless every comparison matches."""
    plan, rows = answer.plan, answer.rows
    if answer.kind != "answer" or plan is None or rows is None or rows.empty:
        return Result()
    if len(plan.metrics) != 1 or plan.filters or plan.metrics[0] not in totals:
        return Result()
    expected = totals[plan.metrics[0]]
    period = (plan.period or "").lower()
    if LIMIT.search(answer.sql or "") or not any(w in period for w in WINDOWS[expected["page"]]):
        return Result()
    checks = []
    if "count" in expected:
        key, what, number = expected["count"]
        if key not in rows:
            return Result()
        checks.append(Check(what, float(rows[key].nunique()), float(number)))
        if rows[key].duplicated().any():  # one row per key, or a sum would count a key twice
            return Result(expected["page"], [*checks, Check(f"rows per {what}", 2, 1)])
    what, number = expected["sum"]
    column = _money_column(answer, list(rows))
    if column is None:
        return Result()
    total = pd.to_numeric(rows[column], errors="coerce").sum()
    checks.append(Check(what, float(total), number))
    return Result(expected["page"], checks)
