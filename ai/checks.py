"""Checks on the LLM's plan: before its SQL runs, and on the rows that come back.

Every failed check raises Problem with words the LLM can act on. The point is that a number which
looks verified is verified: read from a defined metric, over the stated period, counted once.
"""

import re
from collections.abc import Iterable

import pandas as pd
from sqlglot import exp
from sqlglot.errors import SqlglotError

from ai import grounding, guard
from ai.entities import entity
from ai.joins import repeats
from ai.lineage import Lineage, branches
from ai.plan import Headline, NoRows, Plan, Problem, UnknownMetric, units
from engine.config import METRICS_FILE, definitions, param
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
    try:
        lineage = Lineage(checked.tree)
    except SqlglotError as error:
        raise Problem("Give every subquery and every table in FROM its own name.") from error
    _constants(checked.tree, lineage)
    if not with_definitions:
        if hidden := checked.tables & HIDDEN:
            raise Problem(f"There is no table {min(hidden)}.")
        return checked
    _metrics(plan, checked, lineage)
    _period_on_tables(plan, checked)
    _fixed_windows(plan, checked, lineage)
    _totals(plan, checked, lineage)
    _changes_over_time(checked.tree, lineage)
    _terms_as_names(checked.tree, lineage)
    return checked


# -------------------------------------------------------------------- numbers typed into the SQL

SAFE_PLACES = (exp.Predicate, exp.Interval, exp.Where, exp.Join, exp.Order, exp.Ntile,
               exp.PercentileCont, exp.Substring, exp.SplitPart, exp.DataType,
               exp.WindowSpec)  # fmt: skip


def _constants(tree: exp.Query, lineage: Lineage) -> None:
    """A result must come from the data, so a number typed into a result column is refused.

    Allowed: 0 and 1 beside a column, 0 in one part of a UNION where another part has a column, 1e6
    for defects per million, dividing by the number of months or days that the query filters on,
    decimals of round(), and numbers in conditions. A text label may name a period or the top 20
    percent.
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
        if isinstance(literal.parent, exp.Round) and literal is literal.parent.args.get("decimals"):
            continue
        if literal.is_string:
            typed = bool(claims(literal.name, plain=in_conditions))
        else:
            value = float(literal.name)
            beside = column.find(exp.Column, exp.AggFunc) is not None
            defects = value == 1e6 and any("reject" in name for _, name in lineage.of(column))
            divides = isinstance(literal.parent, exp.Div) and value in in_conditions
            gap = value == 0 and _fills_a_gap(column, select)
            typed = not ((beside and value in (0, 1)) or defects or divides or gap)
        if typed:
            raise Problem(
                f"Do not type {literal.name} into a result column. Every number has to come from "
                "the data. Keep shares as fractions and money in dollars."
            )


def _fills_a_gap(column: exp.Expression, select: exp.Select) -> bool:
    """SELECT hard_savings, 0 ... UNION ALL SELECT 0, cost_avoidance ...: the 0 adds nothing."""
    whole = select
    while isinstance(whole.parent, exp.SetOperation):
        whole = whole.parent
    place = next(i for i, one in enumerate(select.selects) if one is column)
    return any(
        place < len(other.selects) and other.selects[place].find(exp.Column) is not None
        for other in branches(whole)
        if other is not select
    )


def claims(words: str, plain: Iterable[float] = ()) -> list[str]:
    """Numbers in a text written before any result exists.

    Only numbers from metrics.yaml may appear, and no money or percentage but the top 20 percent.
    """
    known = grounding.digits(METRICS_FILE.read_text(encoding="utf-8")) | set(plain)
    share = param("supplier_concentration", "top_vendor_share")
    return grounding.unsupported(words, values=[share], plain=known)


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


# For the other tables with more than one metric: what a query must read to show it.
LINE_COLUMNS = {
    "spend_lines": {"addressable_spend": ("addressable",)},
    "receipt_lines": {name: (name,) for name in ("on_time", "in_full", "otif", "lead_time")},
    "managed_lines": {"spend_under_management": ("managed",)},
}
# Ratios per supplier. Their plain average is not the ratio over all lines.
RATIOS = {
    "otif_12m": "avg(otif::INT) FROM receipt_lines",
    "on_time_recent": "avg(on_time::INT) FROM receipt_lines",
    "on_time_before": "avg(on_time::INT) FROM receipt_lines",
    "lead_time_12m": "avg(lead_time) FROM receipt_lines",
    "lead_time_recent": "avg(lead_time) FROM receipt_lines",
    "lead_time_before": "avg(lead_time) FROM receipt_lines",
    "defect_ppm_12m": "1e6 * sum(rejected_qty) / sum(LOSMENGE) FROM inspection_lots",
}


def synonyms() -> dict[str, str]:
    """Words people use -> name in metrics.yaml."""
    entries = {**definitions()["metrics"], **definitions()["data_quality_checks"]}
    words = {w.lower(): name for name, e in entries.items() for w in e.get("synonyms", [])}
    return {**words, **{name.replace("_", " "): name for name in entries}}


def quality_source(question: str) -> str:
    """Where the answer to a question about errors in the data stands, or nothing for others.

    Without it, a plan that looks for a missing date in the receipts is told to list a delivery
    metric, and never finds the results of the data quality checks.
    """
    asked = set(re.findall(r"[a-z]+", question.lower()))
    named = definitions()["data_quality_checks"]
    found = [
        name
        for words, name in synonyms().items()
        if name in named and name != "data_health_score" and set(words.split()) <= asked
    ]
    if found:
        name = found[0]
        return (
            f"This question is about a data quality check. Read flagged_records with check_name = "
            f"'{name}', one row per flagged record, and list {name} in metrics."
        )
    if "data" in asked and asked & {"quality", "health", "error", "errors", "wrong"}:
        return (
            "This question is about data quality. Read data_health for the score, or "
            "flagged_records for the records that each check found."
        )
    return ""


def terms() -> dict[str, str]:
    """Defined words that belong to no single metric, and what they mean."""
    return definitions()["defaults"]["terms"]


def _not_read(name: str, checked: guard.Checked, read: set) -> str:
    """Why the SQL does not show this metric, or nothing if it does."""
    homes = [table for table, entry in TABLES.items() if name in entry.metrics]
    found = checked.tables.intersection(homes)
    if not found:
        return f"Read {name} from {' or '.join(homes)}, where it is ready made."
    needed = {
        (table, column)
        for table in found
        for column in (
            VENDOR_COLUMNS if table == "vendor_facts" else LINE_COLUMNS.get(table, {})
        ).get(name, ())
    }
    everywhere = all(
        name in (VENDOR_COLUMNS if table == "vendor_facts" else LINE_COLUMNS.get(table, {}))
        for table in found
    )
    if everywhere and not needed & read:
        columns = " or ".join(sorted({column for _, column in needed}))
        return f"The SQL does not read {name}: use {columns}."
    return ""


def _metrics(plan: Plan, checked: guard.Checked, lineage: Lineage) -> None:
    """Every metric is defined and read as defined, and every metric read is listed."""
    document = definitions()
    defined = {**document["metrics"], **document["data_quality_checks"]}
    known = synonyms()
    plan.metrics = list(dict.fromkeys(known.get(m.lower(), m) for m in plan.metrics))
    read = {origin for node in checked.tree.find_all(exp.Column) for origin in lineage.of(node)}
    used = {column for table, column in read if table == "vendor_facts"}
    for name in plan.metrics:
        if name not in defined:
            raise UnknownMetric(f'"{name}" is not defined in metrics.yaml.')
    missing = {name: words for name in plan.metrics if (words := _not_read(name, checked, read))}
    if missing and len(missing) == len(plan.metrics):
        raise Problem(next(iter(missing.values())))
    # A plan may name more than it shows, such as the drivers behind a score. Only what it reads
    # stands above the answer.
    plan.metrics = [name for name in plan.metrics if name not in missing]

    for table in sorted(checked.tables & guard.METRIC):
        offers = TABLES[table].metrics
        if table == "vendor_facts":
            shown = [name for name, columns in VENDOR_COLUMNS.items() if used & set(columns)]
            # A column can belong to two metrics (on_time_recent). One of them is enough.
            plan.metrics += [
                name for name in shown
                if name not in plan.metrics
                and not used & set(VENDOR_COLUMNS[name])
                <= {c for m in plan.metrics for c in VENDOR_COLUMNS.get(m, ())}
            ]  # fmt: skip
        elif not set(offers) & set(plan.metrics):
            if len(offers) > 1:
                raise Problem(f"The SQL reads {table}, so list its metric: {', '.join(offers)}.")
            plan.metrics.append(offers[0])
    _known_deliveries(checked.tree, lineage)
    measured = [c.name for c in plan.columns if c.unit not in PLAIN_UNITS]
    if measured and not plan.metrics:
        raise Problem(f"List the metrics.yaml key behind {', '.join(measured)} in metrics.")

    raw = checked.tables & guard.RAW
    if raw and not set(plan.metrics) & set(document["data_quality_checks"]):
        clean = "clean_vendors" if min(raw) == "LFA1" else f"clean_{min(raw)}"
        raise Problem(f"{min(raw)} holds known errors. Use {clean} or a ready made table.")


def _known_deliveries(tree: exp.Query, lineage: Lineage) -> None:
    """on_time and otif are empty when a date is missing. Such a line is no late delivery."""
    for column in tree.find_all(exp.Column):
        flags = {("receipt_lines", name) for name in ("on_time", "in_full", "otif")}
        select = column.find_ancestor(exp.Select)
        if select is None or not lineage.of(column) & flags:
            continue
        where = select.args.get("where")
        if where and column.name.lower() in {c.name.lower() for c in where.find_all(exp.Column)}:
            continue
        parents = _between(column, select)
        mean = next((i for i, one in enumerate(parents) if isinstance(one, exp.Avg)), None)
        filled = mean is not None and any(
            isinstance(one, exp.Coalesce) or (isinstance(one, exp.Case) and one.args.get("default"))
            for one in parents[:mean]
        )
        divided = any(
            isinstance(one, exp.Div)
            and any(c.this is None or c.this.is_star or isinstance(c.this, exp.Literal)
                    for c in one.right.find_all(exp.Count))
            for one in parents
        )  # fmt: skip
        if filled or divided:
            name = column.name
            raise Problem(
                f"{name} is NULL when a date is not known, and such a line must not count as a "
                f"failure. Write avg({name}::INT)."
            )


# -------------------------------------------------------------------- periods

ALL_DATA = re.compile(r"\ball (the )?(data|time|history|years)\b|\b(full|whole) history\b")
CALENDAR_PARTS = (exp.DateTrunc, exp.TimestampTrunc, exp.Year, exp.Quarter, exp.Extract)
COMPARISONS = (exp.GT, exp.GTE, exp.LT, exp.LTE, exp.EQ, exp.Between, exp.In)
DATES = {name: entry.date for name, entry in TABLES.items() if entry.date} | {
    "po_lines": "BEDAT",
    "delivery_lines": "BUDAT",
}
DATE_COLUMNS = {"bedat", "budat", "received_on", "eindt", "month", "kdate", "kdatb", "gstrp",
                "bdter", "recent", "contract_end", "days_left"}  # fmt: skip
LOOKUPS = {"clean_vendors", "clean_T024", "clean_T023T", "clean_MARA"}  # without any dates
DAYS = {"day": 1, "week": 7, "month": 30.4, "quarter": 91, "year": 365}


CALENDAR = re.compile(
    r"\b(this|last|previous|current) (full )?(calendar )?(quarter|year|month|week)\b"
    r"|\b20\d\d\b|\byear to date\b|\bytd\b|\bq[1-4]\b"
)


def period_days(period: str) -> float | None:
    """How long the stated period is. -1 for a calendar period, None when it is open ("today",
    "next 30 days") or compares two periods."""
    words = period.lower()
    if re.search(r"\bnext\b|\bvs\b|versus|against|compared|\bthan\b", words) or not words.strip():
        return None
    if re.search(r"\b(last|over the last|past) (12 months|year)\b", words):
        return 365
    if found := re.search(r"\b(\d+) (day|week|month|quarter|year)s?\b", words):
        return int(found[1]) * DAYS[found[2]]
    return -1 if CALENDAR.search(words) else None  # no fixed window can hold a calendar period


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
        if checked.tables <= LOOKUPS:
            plan.period = ""  # master data has no dates, so the answer states no period
            return
        raise Problem(f'The SQL has no filter for the period "{plan.period}".')
    if checked.tables & DATES.keys():
        _length_of_period(plan, checked.tree)


def _length_of_period(plan: Plan, tree: exp.Query) -> None:
    """The dates in the SQL have to fit the period above the answer.

    "last 12 months" goes back 12 months, not 24, and "last quarter" starts where a quarter starts.
    A year written into the SQL is left alone.
    """
    stated = period_days(plan.period)
    if stated is None or (stated < 0 and re.search("month|week", plan.period.lower())):
        return
    back, calendar = set(), False
    if any("recent" in _filters(select) for select in tree.find_all(exp.Select)):
        back.add(3 * DAYS["month"])  # defect_months marks its last 3 months
    for condition in tree.find_all(*COMPARISONS):
        if not {c.name.lower() for c in condition.find_all(exp.Column)} & DATE_COLUMNS:
            continue
        if any(re.search(r"20\d\d", one.name) for one in condition.find_all(exp.Literal)):
            return
        for interval in condition.find_all(exp.Interval):
            unit = str(interval.args.get("unit") or "").lower().rstrip("s")
            if interval.this is not None and unit in DAYS and interval.this.name.isdigit():
                back.add(int(interval.this.name) * DAYS[unit])
        for minus in condition.find_all(exp.Sub):
            if isinstance(minus.expression, exp.Literal) and minus.expression.name.isdigit():
                back.add(int(minus.expression.name))
        calendar |= condition.find(*CALENDAR_PARTS) is not None
    if stated < 0:
        if not calendar:
            raise Problem(
                f'"{plan.period}" is a calendar period, but the SQL counts back from today. Use '
                "date_trunc('quarter', as_of()) or date_trunc('year', as_of()), as in metrics.yaml."
            )
        return
    # Whole months may start up to a month later: 11 months back from the first of this month.
    spare = max(0.05 * stated, 31 if calendar else 0)
    if not any(abs(days - stated) <= spare for days in back):
        raise Problem(
            f'The answer says "{plan.period}", but no date filter in the SQL starts then. Write '
            "date > as_of() - INTERVAL n MONTH, or state the period the SQL covers."
        )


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


def _changes_over_time(tree: exp.Query, lineage: Lineage) -> None:
    """LAG and LEAD compare a row with another one: a change only if the rows follow in time."""
    for step in tree.find_all(exp.Lag, exp.Lead):
        window = step.find_ancestor(exp.Window)
        order = window.args.get("order") if window is not None else None
        read = {c for one in order.expressions for _, c in lineage.of(one)} if order else set()
        if not read & (DATE_COLUMNS | {"year"}):
            raise Problem(
                "LAG and LEAD compare different rows here, not one thing over time. Order the "
                "window by a date, or read a ready made change, such as on_time_change."
            )


# -------------------------------------------------------------------- names

NAME_COLUMNS = {"vendor_name", "name1", "suppliers", "material_name", "maktx", "component",
                "short_components", "product", "buyer_name", "eknam"}  # fmt: skip


def _terms_as_names(tree: exp.Query, lineage: Lineage) -> None:
    """A search for a supplier called "late supplier" finds nothing, which looks like an answer."""
    defined = {**terms(), **definitions()["metrics"]["production_order_risk"]["reasons"]}
    defined = {name.replace("_", " "): meaning for name, meaning in defined.items()}
    for literal in tree.find_all(exp.Literal):
        words = literal.name.strip("% ").lower().replace("_", " ")
        compared = literal.find_ancestor(exp.Predicate)
        if words in defined and compared is not None:
            if NAME_COLUMNS & {column for _, column in lineage.of(compared)}:
                raise Problem(
                    f'"{words}" is a definition, not a name in the data: {defined[words]}. Filter '
                    "on a column that holds it."
                )


# -------------------------------------------------------------------- totals

SAVED = {("savings_lines", "hard_savings"), ("savings_lines", "baseline_price")}
AVOIDED = {("avoidance_lines", "cost_avoidance"), ("avoidance_lines", "announced_price")}


def _totals(plan: Plan, checked: guard.Checked, lineage: Lineage) -> None:
    """Hard savings and cost avoidance are never added, and nothing is counted twice."""
    tree = checked.tree
    headlines = [lineage.output(h.column) for h in plan.headlines if h.how == "sum"]
    for origins in [lineage.of(node) for node in tree.find_all(exp.Add, exp.Sum)] + headlines:
        if origins & SAVED and origins & AVOIDED:
            raise Problem(
                "hard_savings and cost_avoidance must never be added. Put them in two columns, "
                "each from its own subquery."
            )
    for average in tree.find_all(exp.Avg):
        for table, column in sorted(lineage.of(average)):
            if column == "price_trend_12m":
                raise Problem(
                    "Price changes have to be weighted by spend. Read vendor_facts for a supplier, "
                    "or use sum(price_trend_12m * recent_spend) / sum(recent_spend) FROM "
                    "price_trends."
                )
            if table == "vendor_facts" and column in RATIOS:
                raise Problem(
                    f"An average of supplier averages is not the metric. Use {RATIOS[column]}."
                )
    for total in tree.find_all(exp.Sum):
        select = total.find_ancestor(exp.Select)
        if select is not None and (reason := repeats(total, select, lineage, after=False)):
            raise Problem(reason)
    top = tree.unnest()
    if isinstance(top, exp.Select) and not top.args.get("group"):
        added = {h.column.lower() for h in plan.headlines if h.how == "sum"}
        for column in top.selects:
            if column.alias_or_name.lower() in added and column.find(exp.AggFunc) is None:
                if reason := repeats(column, top, lineage, after=True):
                    raise Problem(reason)
    _one_check(plan, tree, lineage, headlines)


def _one_check(plan: Plan, tree: exp.Query, lineage: Lineage, headlines: list) -> None:
    """A PO line flagged by two checks has two rows, so totals stay within one check."""
    stake = ("flagged_records", "spend_at_stake")
    sums = [node for node in tree.find_all(exp.Sum) if stake in lineage.of(node)]
    if not sums and not any(stake in origins for origins in headlines):
        return
    grouped = bool(sums) and all(_names_check(node.find_ancestor(exp.Select)) for node in sums)
    if grouped and not any(stake in origins for origins in headlines):
        return
    filtered = any("check_name" in _filters(select) for select in tree.find_all(exp.Select))
    if not filtered or len(set(plan.metrics) & set(TABLES["flagged_records"].metrics)) != 1:
        raise Problem(
            "A PO line flagged by two checks would count twice. Read spend_at_stake from "
            "data_health for all checks, group by check_name, or filter check_name to one check "
            "and list it in metrics."
        )


def _names_check(select: exp.Select) -> bool:
    """The SELECT has a row per check: GROUP BY check_name, its position, or ALL."""
    group = select.args.get("group")
    if group is None:
        return False
    keys = list(select.selects) if group.args.get("all") else []
    for key in group.expressions:
        place = int(key.name) - 1 if isinstance(key, exp.Literal) and key.name.isdigit() else -1
        keys.append(select.selects[place] if 0 <= place < len(select.selects) else key)
    return any(column.name.lower() == "check_name" for key in keys
               for column in key.find_all(exp.Column))  # fmt: skip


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
    _match_names(plan, rows)
    if missing := [name for name in rows if name not in units(plan)]:
        raise Problem(f"Describe every result column under columns. Missing: {', '.join(missing)}.")
    for column in plan.columns:  # "Q4 2026" is a text, whatever the plan calls it
        if column.unit != "text" and not _fits(rows.get(column.name), column.unit):
            column.unit = "text"
    _headlines(plan, checked, rows)
    for name in rows:
        numeric = pd.api.types.is_numeric_dtype(rows[name])
        if units(plan)[name] == "percent" and numeric and rows[name].abs().max() > 20:
            raise Problem(f"Return {name} as a share (0.25), not as a percentage (25).")
    plan._points = point_changes(plan, checked)
    plan._out_of_100 = out_of_100(plan, checked)


# Shares of lines, from 0 to 1, in the ready made tables (engine/metric_tables.py), and the one
# column that is already a change between two of them.
RATES = {"on_time", "otif", "in_full", "on_time_recent", "on_time_before", "otif_12m",
         "late_supplier"}  # fmt: skip
RATE_CHANGES = {"on_time_change"}
WRAPPERS = (exp.Paren, exp.Round, exp.Neg, exp.Cast, exp.Abs, exp.Coalesce)


def point_changes(plan: Plan, checked: guard.Checked) -> set[str]:
    """Percent columns that are a change between two rates, so they read in percentage points:
    on time 95% to 70% is -25 points, not -25 percent. Such a column is on_time_change, or one rate
    minus another, as in on_time_recent - on_time_before. A percent change of one amount, such as
    price_trend_12m, is a ratio and stays a percent."""
    try:
        lineage = Lineage(checked.tree)
        percents = [column.name for column in plan.columns if column.unit == "percent"]
        return {name for name in percents if _rate_change(name, checked, lineage)}
    except Exception:  # a query the tracer cannot follow keeps its percents
        return set()


def scores_out_of_100() -> set[str]:
    """The metrics data/metrics.yaml defines as a score from 0 to 100: negotiation_priority."""
    return {
        name for name, entry in definitions()["metrics"].items()
        if str(entry.get("unit", "")).endswith("0 to 100")
    }  # fmt: skip


def out_of_100(plan: Plan, checked: guard.Checked) -> set[str]:
    """Number columns that hold such a score as it is, or its highest, lowest or average, so they
    can say their scale: "74.6 of 100". A sum or a difference of scores is no longer one."""
    scores = scores_out_of_100()
    try:
        lineage = Lineage(checked.tree)
        found = set()
        for column in [c for c in plan.columns if c.unit in ("points", "number")]:
            fields = {field for _, field in lineage.output(column.name)}
            made = _made_by(checked, column.name)
            node = made.this if isinstance(made, exp.Alias) else made
            while isinstance(node, (exp.Paren, exp.Round, exp.Cast, exp.Max, exp.Min, exp.Avg)):
                node = node.this
            if fields and fields <= scores and isinstance(node, exp.Column):
                found.add(column.name)
        return found
    except Exception:  # a query the tracer cannot follow shows its numbers as they are
        return set()


def _rate_change(name: str, checked: guard.Checked, lineage: Lineage) -> bool:
    fields = {field for _, field in lineage.output(name)}
    made = _made_by(checked, name)
    node = made.this if isinstance(made, exp.Alias) else made
    while isinstance(node, WRAPPERS):
        node = node.this
    if fields and fields <= RATE_CHANGES and not isinstance(node, exp.Div):
        return True
    if isinstance(node, exp.Sub):
        sides = [{field for _, field in lineage.of(side)} for side in (node.left, node.right)]
        return all(side and side <= RATES | RATE_CHANGES for side in sides)
    return False


def _fits(values: pd.Series | None, unit: str) -> bool:
    if values is None or values.dropna().empty:
        return True
    dates = all(hasattr(value, "year") for value in values.dropna())
    return dates if unit == "date" else dates or pd.api.types.is_numeric_dtype(values)


def _match_names(plan: Plan, rows: pd.DataFrame) -> None:
    """DuckDB answers with the table's spelling: LIFNR for a query that says lifnr."""
    spelling = {name.lower(): name for name in rows}
    for column in plan.columns:
        column.name = spelling.get(column.name.lower(), column.name)
    for headline in plan.headlines:
        headline.column = spelling.get(headline.column.lower(), headline.column)


def _made_by(checked: guard.Checked, column: str) -> exp.Expression | None:
    """The expression of the query's last SELECT that makes this result column."""
    tree = checked.tree
    selects = tree.selects if isinstance(tree, exp.Select) else []
    return next((s for s in selects if s.alias_or_name.lower() == column.lower()), None)


def _counted(plan: Plan, checked: guard.Checked, column: str) -> bool:
    """Does the column already hold a count or another total: its unit says so, or the query's
    last SELECT makes it with an aggregate such as COUNT(*)?"""
    if units(plan).get(column) == "count":
        return True
    made = _made_by(checked, column)
    return made is not None and made.find(exp.AggFunc) is not None


def yes_no(values: pd.Series) -> bool:
    """A column of True and False, maybe with blanks: a flag such as no_agreement."""
    if pd.api.types.is_bool_dtype(values):
        return True
    kept = values.dropna()
    return values.dtype == object and len(kept) > 0 and all(isinstance(v, bool) for v in kept)


def fit_to_rows(plan: Plan, checked: guard.Checked, rows: pd.DataFrame) -> None:
    """Headlines follow the shape of the result. "count" counts different values, which fits a
    list of names or codes. On one row of a column that already holds a count, such as
    COUNT(*) AS orders, it would always say 1, so the headline reads the value instead (h05).
    On several rows, trust() runs after the duplicate check in _headlines."""
    plan._rows_are = _rows_are(plan, checked)
    for headline in plan.headlines:
        if headline.how == "count" and headline.column in rows and yes_no(rows[headline.column]):
            headline._key = _key(plan, headline)
    if len(rows) != 1:
        return
    for headline in plan.headlines:
        column = headline.column
        if (headline.how == "count" and column in rows and not yes_no(rows[column])
                and pd.api.types.is_numeric_dtype(rows[column])
                and _counted(plan, checked, column)):  # fmt: skip
            _read_the_count(plan, checked, headline)


def _read_the_count(plan: Plan, checked: guard.Checked, headline: Headline) -> None:
    """The column holds the count already: show its value, as a whole number for COUNT(*)."""
    headline.how = "first"
    made = _made_by(checked, headline.column)
    for described in plan.columns:  # COUNT(*) shows as 27, not 27.0
        if (described.name == headline.column and described.unit == "number"
                and made is not None and made.find(exp.Count) is not None):  # fmt: skip
            described.unit = "count"


def trust(plan: Plan, checked: guard.Checked, rows: pd.DataFrame) -> None:
    """On several rows, keep only the headlines the rows support; a missing headline is better
    than a wrong one. The rows are shown either way, and the sentence says how many there are.

    - first: one row stands for all only when the SQL sorts the rows by what is ranked: a number
      by itself, or by a key that keeps it in order, such as its rank (q22), never by a name (q17:
      two regions sorted by name); a name by a number or a date. Without ORDER BY the first row
      is any row; sorted by another number it is not the top; a rank read from a list is always
      the first place.
    - count or sum of a column that already holds counts: see _count_of_counts.
    """
    unit = {name.lower(): kind for name, kind in units(plan).items()}
    keys = _sorted_by(checked)
    kept = []
    for headline in plan.headlines:
        column = headline.column
        why = ""
        if column not in rows:
            pass
        elif headline.how == "first" and rows[column].nunique() > 1:
            why = _unranked(plan, checked, rows, column, keys, unit)
        elif (headline.how in ("count", "sum") and not yes_no(rows[column])
              and pd.api.types.is_numeric_dtype(rows[column])
              and _is_count(plan, checked, column)):  # fmt: skip
            why = _count_of_counts(plan, checked, rows, headline)
        if why:
            plan._dropped.append(headline.model_dump() | {"why": why})
        else:
            kept.append(headline)
    plan.headlines = kept


def _count_of_counts(plan: Plan, checked: guard.Checked, rows: pd.DataFrame,
                     headline: Headline) -> str:  # fmt: skip
    """A count or sum headline on a column of counts, made right or dropped with why.

    Counts of separate rows made by COUNT(*) add up, even when they are equal. One value in every
    row is the count when COUNT(...) OVER () put it beside each row, or when the query does not
    count it itself. Counts of different things, such as different suppliers per part, add up to
    nothing, as a count or as a sum. The sum of a ready made count column is the plan's choice."""
    column = headline.column
    made = _made_by(checked, column)
    counted = made is not None and made.find(exp.Count) is not None
    if headline.how == "sum" and not counted:
        return ""
    if _adds_up(checked, column):
        _read_the_count(plan, checked, headline)
        headline.how = "sum"
        return ""
    if rows[column].nunique() == 1 and (not counted or made.find(exp.Window) is not None):
        _read_the_count(plan, checked, headline)
        return ""
    return "the rows hold counts of different things, which do not add up"


def _unranked(plan, checked, rows, column: str, keys: list[str], unit: dict) -> str:
    """Why the first row does not stand for the list, or "" when it does."""
    if not keys:
        return "the rows are in no order, so the first row is any row"
    key = keys[0]
    if unit.get(column.lower()) == "text":
        if key == column.lower() or unit.get(key) == "text":
            return "the rows are sorted by a name, so the first row is not the top"
        return ""
    if _is_rank(plan, checked, column):
        return "a rank read from a list is always the first place"
    if unit.get(key) == "text":  # two values are always in order, so the order says nothing
        return "the rows are sorted by a name, so the first row is not the top"
    values = rows[column]
    if key == column.lower() or values.is_monotonic_decreasing or values.is_monotonic_increasing:
        return ""
    return "the rows are sorted by another column, so the first row is not the top"


def _is_count(plan: Plan, checked: guard.Checked, column: str) -> bool:
    """The column holds counts by what it means, not by its name: the plan says its unit is
    count, or the query makes it with COUNT."""
    made = _made_by(checked, column)
    return units(plan).get(column) == "count" or (
        made is not None and made.find(exp.Count) is not None
    )


def _adds_up(checked: guard.Checked, column: str) -> bool:
    """Counts of separate rows, made by COUNT(*) or COUNT(x) without DISTINCT, add up."""
    made = _made_by(checked, column)
    counts = list(made.find_all(exp.Count)) if made is not None else []
    return (
        bool(counts)
        and not any(count.find(exp.Distinct) for count in counts)
        and made.find(exp.Window) is None
    )


def _key(plan: Plan, headline: Headline) -> str:
    """The key column of what a yes or no count is about: "Drifting suppliers" over rows that
    repeat a supplier per month counts each supplier once. "" when no column names that thing."""
    wanted = entity(headline.label)
    if wanted == "row":
        return ""
    found = [c.name for c in plan.columns
             if c.unit == "text" and c.name != headline.column
             and entity(c.name, c.label) == wanted]  # fmt: skip
    return found[0] if found else ""


def _rows_are(plan: Plan, checked: guard.Checked) -> str:
    """What one row of the result is: the plan's grouping when it is one thing, else the ready
    made table the rows come from ("part" for price_trends), else ""."""
    by = plan.group_by.strip().lower()
    if by and entity(by) != "row":
        return entity(by)
    if by and len(by.split()) == 1 and not by.endswith("s"):  # "status" has no plural to add
        return by
    tree = checked.tree
    source = tree.args.get("from_") if isinstance(tree, exp.Select) else None
    table = source.this if source is not None else None
    if isinstance(table, exp.Table) and table.name in TABLES and not tree.args.get("group"):
        return TABLES[table.name].row
    return ""


def _sorted_by(checked: guard.Checked) -> list[str]:
    """The result columns the rows are sorted by, first key first, in lower case. "" for a key
    that is no result column, such as ORDER BY a column the query does not return."""
    tree = checked.tree
    order = tree.args.get("order") if isinstance(tree, exp.Query) else None
    if order is None:
        return []
    selects = list(tree.selects)
    keys = []
    for ordered in order.expressions:
        key = ordered.this
        if isinstance(key, exp.Literal) and key.is_int and 0 < int(key.name) <= len(selects):
            keys.append(selects[int(key.name) - 1].alias_or_name.lower())  # ORDER BY 2
            continue
        same = next((s for s in selects if s.unalias() == key), None)  # ORDER BY sum(x)
        if same is None and isinstance(key, exp.Column):  # ORDER BY spend, an alias
            same = next((s for s in selects if s.alias_or_name.lower() == key.name.lower()), None)
        keys.append(same.alias_or_name.lower() if same is not None else "")
    return keys


RANKS = (exp.Rank, exp.DenseRank, exp.RowNumber)


def _is_rank(plan: Plan, checked: guard.Checked, column: str) -> bool:
    """A place in a ranking, such as spend_rank, not a measure: its name says rank, or the query
    makes it with rank(), dense_rank() or row_number()."""
    made = _made_by(checked, column)
    if made is not None and any(made.find(kind) for kind in RANKS):
        return True
    labels = [c.label for c in plan.columns if c.name.lower() == column.lower()]
    origins = []
    if made is not None:
        try:
            origins = [field for _, field in Lineage(checked.tree).output(column)]
        except Exception:  # a query the tracer cannot follow: the names still tell
            origins = []
    words = " ".join([column, *labels, *origins]).lower()
    return re.search(r"(^|[\s_])rank", words) is not None


def _headlines(plan: Plan, checked: guard.Checked, rows: pd.DataFrame) -> None:
    if not plan.headlines:
        raise Problem("Add at least one headline.")
    fit_to_rows(plan, checked, rows)
    plan.headlines = [h for i, h in enumerate(plan.headlines) if h not in plan.headlines[:i]]
    if len({(headline.column, headline.how) for headline in plan.headlines}) < len(plan.headlines):
        raise Problem(
            "Both headlines show the same value, because first always reads the first row. Keep "
            "one, or give each group a column of its own, such as avg(x) FILTER (region = 'Asia')."
        )
    if len(rows) > 1:  # after the check above, which sends two first headlines back (q17)
        trust(plan, checked, rows)
    for headline in plan.headlines[:2]:
        if headline.column not in rows:
            raise Problem(f"The headline column {headline.column} is not in the result.")
        if headline.how == "sum":
            if not pd.api.types.is_numeric_dtype(rows[headline.column]):
                raise Problem(f"{headline.column} is not a number, so it cannot be added up.")
            if units(plan)[headline.column] in ("percent", "ppm", "days", "price", "points"):
                raise Problem(f"{headline.column} cannot be added up. Calculate the total in SQL.")
        if claims(headline.label, plain=grounding.digits(checked.sql)):
            raise Problem("Write headline labels without numbers.")
