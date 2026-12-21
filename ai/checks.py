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
from ai.lineage import Lineage
from ai.plan import NoRows, Plan, Problem, UnknownMetric, units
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
    return checked


# -------------------------------------------------------------------- numbers typed into the SQL

SAFE_PLACES = (exp.Predicate, exp.Interval, exp.Where, exp.Join, exp.Order, exp.Ntile,
               exp.PercentileCont, exp.Substring, exp.SplitPart, exp.DataType,
               exp.WindowSpec)  # fmt: skip


def _constants(tree: exp.Query, lineage: Lineage) -> None:
    """A result must come from the data, so a number typed into a result column is refused.

    Allowed: 0 and 1 beside a column, 1e6 for defects per million, dividing by the number of months
    or days that the query filters on, decimals of round(), and numbers in conditions. A text label
    may name a period or the top 20 percent.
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
            typed = not ((beside and value in (0, 1)) or defects or divides)
        if typed:
            raise Problem(
                f"Do not type {literal.name} into a result column. Every number has to come from "
                "the data. Keep shares as fractions and money in dollars."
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
    entries = definitions()["metrics"]
    words = {w.lower(): name for name, e in entries.items() for w in e.get("synonyms", [])}
    return {**words, **{name.replace("_", " "): name for name in entries}}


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


CALENDAR = re.compile(
    r"\b(this|last) (calendar )?(quarter|year|month|week)\b|\b20\d\d\b|\byear to date\b|\bytd\b"
    r"|\bq[1-4]\b"
)


def period_days(period: str) -> int | None:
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
        if checked.tables <= LOOKUPS.keys():
            plan.period = ""  # master data has no dates, so the answer states no period
            return
        raise Problem(f'The SQL has no filter for the period "{plan.period}".')
    if checked.tables & DATES.keys():
        _length_of_period(plan, checked.tree)


def _length_of_period(plan: Plan, tree: exp.Query) -> None:
    """An answer that says "last 12 months" has to go back 12 months, not 24."""
    stated = period_days(plan.period)
    if stated is None or stated < 0:
        return
    back, fixed = set(), False
    if any("recent" in _filters(select) for select in tree.find_all(exp.Select)):
        back.add(3 * DAYS["month"])  # defect_months marks its last 3 months
    for condition in tree.find_all(*COMPARISONS):
        if not {c.name.lower() for c in condition.find_all(exp.Column)} & DATE_COLUMNS:
            continue
        for interval in condition.find_all(exp.Interval):
            unit = str(interval.args.get("unit") or "").lower().rstrip("s")
            if interval.this is not None and unit in DAYS and interval.this.name.isdigit():
                back.add(int(interval.this.name) * DAYS[unit])
        for minus in condition.find_all(exp.Sub):
            if isinstance(minus.expression, exp.Literal) and minus.expression.name.isdigit():
                back.add(int(minus.expression.name))
        fixed |= any(literal.is_string and "-" in literal.name
                     for literal in condition.find_all(exp.Literal))  # fmt: skip
        fixed |= (
            condition.find(exp.DateTrunc, exp.TimestampTrunc, exp.Year, exp.Extract) is not None
        )
    if not fixed and not any(abs(days - stated) <= 0.05 * stated for days in back):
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


# -------------------------------------------------------------------- totals

SAVED = {("savings_lines", "hard_savings"), ("savings_lines", "baseline_price")}
AVOIDED = {("avoidance_lines", "cost_avoidance"), ("avoidance_lines", "announced_price")}
# Tables with one row per key: joining them repeats nothing.
LOOKUPS = {"clean_vendors": "LIFNR", "clean_T024": "EKGRP", "clean_T023T": "MATKL",
           "clean_MARA": "MATNR"}  # fmt: skip
ONE_ROW_EACH = {name.lower() for name in LOOKUPS} | {
    "vendor_facts", "order_risk", "category_facts", "stock_facts", "price_spreads", "data_health",
}  # fmt: skip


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
            if table == "vendor_facts" and column in RATIOS:
                raise Problem(
                    f"An average of supplier averages is not the metric. Use {RATIOS[column]}."
                )
    for total in tree.find_all(exp.Sum):
        if total.find_ancestor(exp.Select) is not None:
            _no_repeats(total, total.find_ancestor(exp.Select), lineage)
    top = tree.unnest()
    if isinstance(top, exp.Select) and not top.args.get("group"):
        for headline in plan.headlines:
            column = next(
                (c for c in top.selects if c.alias_or_name.lower() == headline.column.lower()), None
            )
            if headline.how == "sum" and column is not None and column.find(exp.AggFunc) is None:
                _no_repeats(column, top, lineage)
    _one_check(plan, tree, lineage, headlines)


def _no_repeats(total: exp.Expression, select: exp.Select, lineage: Lineage) -> None:
    """Refuse a total over a join that can repeat the rows it adds up."""
    sources = lineage.sources.get(id(select), {})
    if len(sources) < 2:
        return
    many = {name for name, source in sources.items() if not _one_row_each(source)}
    columns = list(total.find_all(exp.Column))
    if not many or not columns:
        return
    if any(not column.table for column in columns):
        raise Problem("With a join, write the table name before every column that is added up.")
    if many - {column.table.lower() for column in columns}:
        raise Problem(
            "This join can repeat rows, so the total would count twice. Add up each table in its "
            "own subquery first, then join. For orders, order_risk alone already lists the value, "
            "components, suppliers, reasons and evidence."
        )


def _one_row_each(source) -> bool:
    if isinstance(source, exp.Table):
        return source.name.lower() in ONE_ROW_EACH
    query = source.expression
    if not isinstance(query, exp.Select):
        return False
    if query.args.get("group") or query.args.get("distinct"):
        return True
    if query.selects and all(column.find(exp.AggFunc) for column in query.selects):
        return True
    inner = query.find_all(exp.Table)
    return not query.args.get("joins") and all(t.name.lower() in ONE_ROW_EACH for t in inner)


def _one_check(plan: Plan, tree: exp.Query, lineage: Lineage, headlines: list) -> None:
    """A PO line flagged by two checks has two rows, so totals stay within one check."""
    stake = ("flagged_records", "spend_at_stake")
    sums = [node for node in tree.find_all(exp.Sum) if stake in lineage.of(node)]
    if not sums and not any(stake in origins for origins in headlines):
        return
    grouped = bool(sums) and all(
        _names_check(node.find_ancestor(exp.Select).args.get("group")) for node in sums
    )
    if grouped and not any(stake in origins for origins in headlines):
        return
    filtered = any("check_name" in _filters(select) for select in tree.find_all(exp.Select))
    if not filtered or len(set(plan.metrics) & set(TABLES["flagged_records"].metrics)) != 1:
        raise Problem(
            "A PO line flagged by two checks would count twice. Read spend_at_stake from "
            "data_health for all checks, group by check_name, or filter check_name to one check "
            "and list it in metrics."
        )


def _names_check(group: exp.Expression | None) -> bool:
    if group is None:
        return False
    names = {column.name.lower() for column in group.find_all(exp.Column)}
    position = any(isinstance(key, exp.Literal) for key in group.expressions)
    return "check_name" in names or position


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
    _headlines(plan, checked, rows)
    for name in rows:
        numeric = pd.api.types.is_numeric_dtype(rows[name])
        if units(plan)[name] == "percent" and numeric and rows[name].abs().max() > 20:
            raise Problem(f"Return {name} as a share (0.25), not as a percentage (25).")


def _match_names(plan: Plan, rows: pd.DataFrame) -> None:
    """DuckDB answers with the table's spelling: LIFNR for a query that says lifnr."""
    spelling = {name.lower(): name for name in rows}
    for column in plan.columns:
        column.name = spelling.get(column.name.lower(), column.name)
    for headline in plan.headlines:
        headline.column = spelling.get(headline.column.lower(), headline.column)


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
        if claims(headline.label, plain=grounding.digits(checked.sql)):
            raise Problem("Write headline labels without numbers.")
