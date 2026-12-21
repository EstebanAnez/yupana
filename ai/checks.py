"""Checks on the LLM's plan: before its SQL runs, and on the rows that come back.

Every failed check raises Problem with words the LLM can act on. The point is that a number which
looks verified is verified: read from a defined metric, over the stated period, counted once.
"""

import re

import pandas as pd
from sqlglot import exp

from ai import grounding, guard
from ai.lineage import Lineage
from ai.plan import NoRows, Plan, Problem, UnknownMetric, units
from engine.config import definitions
from engine.metric_tables import TABLES

MAX_ROWS = 2_000
MAX_COLUMNS = 10
PLAIN_UNITS = {"count", "date", "text"}
HIDDEN = guard.METRIC | guard.CLEAN  # made from metrics.yaml


def before_running(plan: Plan, with_definitions: bool) -> guard.Checked:
    plan.headlines = plan.headlines[:2]  # more than two do not fit above the answer
    checked = guard.check(plan.sql)
    if not checked.tables:
        raise Problem("The SQL reads no table.")
    _constants(checked.tree)
    if not with_definitions:
        if hidden := checked.tables & HIDDEN:
            raise Problem(f"There is no table {min(hidden)}.")
        return checked
    lineage = Lineage(checked.tree)
    _metrics(plan, checked, lineage)
    _period_on_tables(plan, checked)
    _fixed_windows(plan, checked, lineage)
    _totals(plan, checked, lineage)
    return checked


# -------------------------------------------------------------------- numbers typed into the SQL

SAFE_PLACES = (exp.Predicate, exp.Interval, exp.Round, exp.Filter, exp.Window, exp.Where, exp.Count,
               exp.Ntile, exp.PercentileCont, exp.Substring, exp.SplitPart, exp.Join,
               exp.Order)  # fmt: skip


def _constants(tree: exp.Query) -> None:
    """A result must come from the data, so a number typed into a result column is refused.

    Allowed: 0 and 1 beside a column, 1e6 for defects per million, dividing by the number of months
    or days that the query filters on, and numbers in conditions.
    """
    literals = list(tree.find_all(exp.Literal))
    in_conditions = {
        number
        for literal in literals
        if literal.find_ancestor(exp.Predicate, exp.Interval)
        for number in grounding.digits(literal.name)
    }
    for literal in literals:
        select = literal.find_ancestor(exp.Select)
        column = _result_column(literal, select)
        if column is None or literal.find_ancestor(exp.Exists):
            continue
        if any(isinstance(node, SAFE_PLACES) for node in _between(literal, column)):
            continue
        if literal.is_string:
            typed = grounding.digits(literal.name) - in_conditions
        else:
            value = float(literal.name)
            beside = column.find(exp.Column, exp.AggFunc) is not None
            defects = value == 1e6 and "rejected" in column.sql().lower()
            divides = isinstance(literal.parent, exp.Div) and value in in_conditions
            typed = set() if (beside and value in (0, 1)) or defects or divides else {value}
        if typed:
            raise Problem(
                f"Do not type {literal.name} into a result column. Every number has to come from "
                "the data. Keep shares as fractions and money in dollars."
            )


def _result_column(node: exp.Expression, select: exp.Select | None) -> exp.Expression | None:
    """The result column of this SELECT that holds the node, if any."""
    if select is None:
        return None
    parents = [node, *_between(node, select)]
    return next((column for column in select.expressions if column in _Same(parents)), None)


class _Same(list):
    """Membership by identity: sqlglot compares expressions by their text."""

    def __contains__(self, wanted) -> bool:
        return any(item is wanted for item in self)


def _between(node: exp.Expression, outer: exp.Expression) -> list[exp.Expression]:
    """The parents of a node, up to and including `outer`."""
    found = []
    while node is not outer and node.parent is not None:
        node = node.parent
        found.append(node)
    return found


# -------------------------------------------------------------------- metrics

VENDOR_COLUMNS = {
    "spend": ("spend_12m", "spend_rank"),
    "supplier_concentration": ("top_20_percent",),
    "contract_status": ("contract_status", "contract_end", "days_left", "no_agreement"),
    "price_trend_12m": ("price_trend_12m",),
    "on_time": ("on_time_recent",),
    "on_time_trend": ("on_time_before", "on_time_change", "on_time_recent"),
    "otif": ("otif_12m",),
    "lead_time": ("lead_time_12m", "lead_time_recent"),
    "lead_time_trend": ("lead_time_trend", "lead_time_before", "lead_time_recent"),
    "lead_time_variability": ("lead_time_variability",),
    "defect_ppm": ("defect_ppm_12m",),
    "defect_p_chart": ("quality_drift",),
    "negotiation_priority": ("negotiation_priority", "negotiation_rank", "negotiation_reasons"),
    "production_order_risk": ("orders_at_risk",),
}


def synonyms() -> dict[str, str]:
    """Words people use -> name in metrics.yaml."""
    entries = definitions()["metrics"]
    words = {w.lower(): name for name, e in entries.items() for w in e.get("synonyms", [])}
    return {**words, **{name.replace("_", " "): name for name in entries}}


def _metrics(plan: Plan, checked: guard.Checked, lineage: Lineage) -> None:
    """Every metric is defined and read as defined, and every metric read is listed."""
    document = definitions()
    defined = {**document["metrics"], **document["data_quality_checks"]}
    known = synonyms()
    plan.metrics = list(dict.fromkeys(known.get(m.lower(), m) for m in plan.metrics))
    used = {
        column
        for node in checked.tree.find_all(exp.Column)
        for table, column in lineage.of(node)
        if table == "vendor_facts"
    }
    for name in plan.metrics:
        if name not in defined:
            raise UnknownMetric(f'"{name}" is not defined in metrics.yaml.')
        homes = [table for table, entry in TABLES.items() if name in entry.metrics]
        found = checked.tables.intersection(homes)
        if not found:
            raise Problem(f"Read {name} from {' or '.join(homes)}, where it is ready made.")
        if found == {"vendor_facts"} and not used & set(VENDOR_COLUMNS[name]):
            raise Problem(f"The SQL does not read {name}: use {' or '.join(VENDOR_COLUMNS[name])}.")

    for table in sorted(checked.tables & guard.METRIC):
        offers = TABLES[table].metrics
        if table == "vendor_facts":
            read = [name for name, columns in VENDOR_COLUMNS.items() if used & set(columns)]
            # A column can belong to two metrics (on_time_recent). One of them is enough.
            plan.metrics += [
                name for name in read
                if name not in plan.metrics
                and not used & set(VENDOR_COLUMNS[name])
                <= {c for m in plan.metrics for c in VENDOR_COLUMNS.get(m, ())}
            ]  # fmt: skip
        elif not set(offers) & set(plan.metrics):
            if len(offers) > 1:
                raise Problem(f"The SQL reads {table}, so list its metric: {', '.join(offers)}.")
            plan.metrics.append(offers[0])
    measured = [c.name for c in plan.columns if c.unit not in PLAIN_UNITS]
    if measured and not plan.metrics:
        raise Problem(f"List the metrics.yaml key behind {', '.join(measured)} in metrics.")

    raw = checked.tables & guard.RAW
    if raw and not set(plan.metrics) & set(document["data_quality_checks"]):
        clean = "clean_vendors" if min(raw) == "LFA1" else f"clean_{min(raw)}"
        raise Problem(f"{min(raw)} holds known errors. Use {clean} or a ready made table.")


# -------------------------------------------------------------------- periods

ALL_DATA = re.compile(r"\ball (the )?(data|time|history|years)\b|\b(full|whole) history\b")
COMPARISONS = (exp.GT, exp.GTE, exp.LT, exp.LTE, exp.EQ, exp.Between, exp.In)
DATES = {name: entry.date for name, entry in TABLES.items() if entry.date} | {
    "po_lines": "BEDAT",
    "delivery_lines": "BUDAT",
}
DATE_COLUMNS = {"bedat", "budat", "received_on", "eindt", "month", "kdate", "kdatb", "gstrp",
                "bdter", "recent", "contract_end", "days_left"}  # fmt: skip
DAYS = {"day": 1, "week": 7, "month": 30, "quarter": 91, "year": 365}


def period_days(period: str) -> int | None:
    """How long the stated period is, None when it is open ("today", "next 30 days")."""
    words = period.lower()
    if "next" in words or not words.strip():
        return None
    if re.search(r"\b(last|over the last|past) (12 months|year)\b", words):
        return 365
    if found := re.search(r"\b(\d+) (day|week|month|quarter|year)s?\b", words):
        return int(found[1]) * DAYS[found[2]]
    if re.search(r"\b(this|last) (quarter|year|month|week)\b", words):
        return -1  # a calendar period: no fixed window can hold it
    return None


def _period_on_tables(plan: Plan, checked: guard.Checked) -> None:
    """Each table with two years of data gets its own period, or the answer says "all data"."""
    if ALL_DATA.search(plan.period.lower()):
        return
    for table in checked.tree.find_all(exp.Table):
        name = table.name.lower()
        select = table.find_ancestor(exp.Select)
        if name not in DATES or select is None:
            continue
        date = DATES[name]
        wanted = {date.lower()} | ({"recent"} if name == "defect_months" else set())
        if not (_filters(select) & wanted or _filtered_outside(checked.tree, select, wanted)):
            raise Problem(
                f"{table.name} holds two years. Filter its {date}, or set period to 'all data'."
            )
    dated = {column for select in checked.tree.find_all(exp.Select) for column in _filters(select)}
    if period_days(plan.period) and not dated & DATE_COLUMNS and not checked.tables & guard.METRIC:
        raise Problem(f'The SQL has no filter for the period "{plan.period}".')


def _filters(select: exp.Select) -> set[str]:
    """Columns this SELECT compares with something, not counting its subqueries."""
    found = set()
    for clause in select.find_all(exp.Where, exp.Filter, exp.Having, exp.If, exp.Join, exp.Qualify):
        for column in clause.find_all(exp.Column):
            if column.find_ancestor(exp.Select) is not select:
                continue
            compared = column.find_ancestor(*COMPARISONS)
            if compared is not None or column.name.lower() == "recent":
                found.add(column.name.lower())
    return found


def _filtered_outside(tree: exp.Query, select: exp.Select, dates: set[str]) -> bool:
    """The date is passed on by a subquery or WITH part, and filtered by the SELECT around it."""
    if select is tree:
        return False
    passed = set(dates) if any(column.is_star for column in select.selects) else set()
    for column in select.selects:
        if {c.name.lower() for c in column.find_all(exp.Column)} & dates:
            passed.add(column.alias_or_name.lower())
    return any(
        _filters(other) & passed for other in tree.find_all(exp.Select) if other is not select
    )


def _fixed_windows(plan: Plan, checked: guard.Checked, lineage: Lineage) -> None:
    """Columns like spend_12m cover one period only. The stated period has to be that one."""
    stated = period_days(plan.period)
    if stated is None:
        return
    windows = {}
    for select in checked.tree.find_all(exp.Select):
        for column in select.selects:
            for table, name in lineage.of(column):
                known = {t.lower(): entry.windows for t, entry in TABLES.items()}.get(table, {})
                if name in known:
                    windows[name] = known[name]
    if windows and all(abs(stated - days) > 10 for days in windows.values()):
        name, days = next(iter(windows.items()))
        covers = "12 months" if days == 365 else f"{days} days"
        raise Problem(
            f"{name} always covers the last {covers}, not {plan.period}. State that period, or "
            "calculate the metric from the table with one row per line."
        )


# -------------------------------------------------------------------- totals

SAVED = {("savings_lines", "hard_savings"), ("savings_lines", "baseline_price")}
AVOIDED = {("avoidance_lines", "cost_avoidance"), ("avoidance_lines", "announced_price")}
PER_ORDER = {("order_risk", "value_at_risk"), ("order_risk", "order_value")}


def _totals(plan: Plan, checked: guard.Checked, lineage: Lineage) -> None:
    """Hard savings and cost avoidance are never added, and nothing is counted twice."""
    sums = [lineage.of(node) for node in checked.tree.find_all(exp.Add, exp.Sum)]
    sums += [lineage.output(h.column) for h in plan.headlines if h.how == "sum"]
    joined = checked.tree.find(exp.Join) is not None
    for origins in sums:
        if origins & SAVED and origins & AVOIDED:
            raise Problem(
                "hard_savings and cost_avoidance must never be added. Put them in two columns, "
                "each from its own subquery."
            )
        if origins & PER_ORDER and joined:
            raise Problem(
                "A join can repeat an order, so its value would count twice. Use order_risk alone "
                "for values: it already lists the components, suppliers, reasons and evidence."
            )
        if ("flagged_records", "spend_at_stake") in origins and len(
            set(plan.metrics) & set(TABLES["flagged_records"].metrics)
        ) != 1:
            raise Problem(
                "A PO line flagged by two checks would count twice. Read spend_at_stake from "
                "data_health for all checks, or filter and list one check."
            )


# -------------------------------------------------------------------- the rows


def tidy(rows: pd.DataFrame) -> pd.DataFrame:
    """Lists become text and time spans become days, so every value can be shown and compared."""
    for name in rows:
        if pd.api.types.is_timedelta64_dtype(rows[name]):
            rows[name] = rows[name] / pd.Timedelta(days=1)
        elif rows[name].dtype == object:
            rows[name] = [
                ", ".join(map(str, v)) if hasattr(v, "__iter__") and not isinstance(v, str) else v
                for v in rows[name]
            ]
    return rows


def after_running(plan: Plan, checked: guard.Checked, rows: pd.DataFrame) -> None:
    if rows.empty or rows.isna().all(axis=None):
        raise NoRows(
            "The query returned nothing. Compare the filter values with the names listed. If they "
            "are right, send the same plan again: nothing is then the answer."
        )
    if len(rows) > MAX_ROWS:
        raise Problem(f"The query returned more than {MAX_ROWS} rows. Group them or use LIMIT.")
    if len(rows.columns) > MAX_COLUMNS:
        raise Problem(f"{len(rows.columns)} columns are too many to read. Return at most 8.")
    if missing := [name for name in rows if name not in units(plan)]:
        raise Problem(f"Describe every result column under columns. Missing: {', '.join(missing)}.")
    _headlines(plan, checked, rows)
    for name in rows:
        numeric = pd.api.types.is_numeric_dtype(rows[name])
        if units(plan)[name] == "percent" and numeric and rows[name].abs().max() > 20:
            raise Problem(f"Return {name} as a share (0.25), not as a percentage (25).")


def _headlines(plan: Plan, checked: guard.Checked, rows: pd.DataFrame) -> None:
    if not plan.headlines:
        raise Problem("Add at least one headline.")
    for headline in plan.headlines[:2]:
        if headline.column not in rows:
            raise Problem(f"The headline column {headline.column} is not in the result.")
        if headline.how == "sum":
            if not pd.api.types.is_numeric_dtype(rows[headline.column]):
                raise Problem(f"{headline.column} is not a number, so it cannot be added up.")
            if units(plan)[headline.column] in ("percent", "ppm", "days", "price", "points"):
                raise Problem(f"{headline.column} cannot be added up. Calculate the total in SQL.")
        if grounding.unsupported(headline.label, plain=grounding.digits(checked.sql)):
            raise Problem("Write headline labels without numbers.")
