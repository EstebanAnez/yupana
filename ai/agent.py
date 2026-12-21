"""The AI analyst: question in, checked answer out.

The LLM plans, writes one SELECT and explains the result. Python does everything that decides
whether the answer is right: it guards and runs the SQL, checks it against data/metrics.yaml,
computes and formats the headline, and rejects an explanation with a number that is not in the
result. A plan that fails a check goes back to the LLM with the reason, at most twice.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Timer
from typing import Literal

import duckdb
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from sqlglot import exp

from ai import grounding, guard
from ai.llm import LLM, LLMError
from engine.config import METRICS_FILE, definitions
from engine.metric_tables import TABLES
from ui import text

RETRIES = 2
SECONDS = 10  # a query that takes longer is stopped
MAX_ROWS = 2_000
MAX_COLUMNS = 10
ROWS_TO_EXPLAIN = 20
STEPS = ("Reading definitions", "Writing SQL", "Checking", "Running", "Explaining")

Unit = Literal[
    "usd", "price", "percent", "days", "ppm", "points", "count", "number", "date", "text"
]
PLAIN_UNITS = {"count", "date", "text"}


class Column(BaseModel):
    name: str = Field(description="Column name exactly as the SQL returns it")
    label: str = Field(description="Plain English header, such as 'Spend, 12 months'")
    unit: Unit = Field(description="percent means the SQL returns a share, 0.25 for 25 percent")


class Headline(BaseModel):
    label: str = Field(description="What the number is, two to five words, without any number")
    column: str = Field(description="The result column it comes from")
    how: Literal["first", "sum", "count"] = Field(
        description="first: value in the first row. sum: total of the column. "
        "count: how many different values the column has"
    )


class Plan(BaseModel):
    action: Literal["answer", "clarify", "refuse"]
    metrics: list[str] = Field(
        description="Keys from metrics.yaml. Empty for a plain count or list"
    )
    filters: list[str] = Field(
        description="Plain words, one per filter, such as 'category Sensors'"
    )
    group_by: str = Field(description="Plain words, such as 'supplier'. Empty for one number")
    period: str = Field(description="Plain words, such as 'last 12 months'")
    sql: str = Field(description="One DuckDB SELECT. Empty unless action is answer")
    columns: list[Column] = Field(description="One entry per column of the SQL result, in order")
    headlines: list[Headline] = Field(description="One or two numbers that answer the question")
    message: str = Field(description="The clarifying question or the refusal. Empty for an answer")
    follow_ups: list[str] = Field(description="Two or three short next questions")


class Explanation(BaseModel):
    text: str = Field(description="Two sentences")


@dataclass
class Answer:
    question: str
    kind: Literal["answer", "clarify", "refuse", "failed"]
    message: str = ""  # what to say when there is no result
    plan: Plan | None = None
    sql: str = ""
    rows: pd.DataFrame = field(default_factory=pd.DataFrame)
    headlines: list[tuple[str, str]] = field(default_factory=list)  # label, formatted value
    explanation: str = ""
    changed: list[str] = field(default_factory=list)
    attempts: int = 1
    problems: list[str] = field(default_factory=list)  # why earlier attempts were sent back


class Problem(Exception):
    """The plan failed a check. The message tells the LLM what to change."""


class UnknownMetric(Problem):
    pass


class NoRows(Problem):
    pass


# -------------------------------------------------------------------- what the LLM reads

RULES = """You are the analyst inside Yupana, a tool for supply chain analysts, buyers and planners
at Kestrova Motors, a fictional electric vehicle maker. You turn one question into one DuckDB
SELECT. You never state a result: Python runs the SQL and shows the numbers.

Choose an action:
- answer: the question can be answered with the metrics and tables below.
- clarify: the question names a measure that is not defined below, even under another name, or it is
  too vague to choose one. Ask one short question and offer the closest defined metrics. Never guess
  and never invent a definition.
- refuse: the question asks to change, delete or send something, or has nothing to do with this
  data. Say in one calm sentence what you can do instead.

SQL rules:
- One SELECT. WITH parts at the start are fine. Only the tables listed below, without a schema name.
- Use as_of() for today, never CURRENT_DATE or now().
- Keep shares as fractions (0.25, not 25).
- Compare text with ILIKE '%word%', or use the codes and names listed below.
- Round nothing. Order the rows by what matters most, and add LIMIT only when a number is asked for.
- Return 2 to 8 columns: only what a person needs to check the answer. Leave out a column that has
  the same value in every row because of a filter, and a code when its name is there. But keep
  LIFNR when a row is a supplier, and AUFNR when a row is a production order.
- Never add hard_savings and cost_avoidance together. Show them side by side.
- Give each column a simple name, and list each one under columns with a plain label and unit.

A question may follow an earlier one. Then keep its metric, filters and period, and change only what
the new question asks for. Follow up questions must be answerable with the tables below."""

METRIC_RULES = """The ready made tables hold every metric exactly as metrics.yaml defines it. Always
answer a metric from them and never rebuild it from other tables. In metrics, list the metrics.yaml
keys the answer shows. People use other words: see synonyms. Tables marked with "two years of data"
need a period on the named date column; use the periods in metrics.yaml. The clean tables are for
plain lists and lookups. The raw SAP tables contain known errors: use them only for a question about
data errors that flagged_records cannot answer."""

PLAIN_RULES = (
    """No metric definitions are available. Use your own judgment and leave metrics empty."""
)

EXPLAIN = """You explain a result to a buyer or planner in exactly two sentences. The first
answers the question. The second says what stands out or what to look at next. Use plain words, no
SQL and no table or column names. The reader sees the table too, so name at most three rows and
never list a value for every row. Copy numbers exactly as they are written in the result. Do not
calculate, add, compare or estimate new numbers, and never add hard savings and cost avoidance
together."""


def system_prompt(con, with_definitions: bool = True) -> str:
    """Everything the LLM needs to know. It stays the same until the data changes."""
    clean = sorted(guard.CLEAN - {"clean_STD_COST", "clean_PRICE_EVENTS"})
    sections = [RULES, f"Today, as_of(), is {_one(con, 'SELECT as_of()')}."]
    if with_definitions:
        sections += [
            METRIC_RULES,
            "# metrics.yaml\n" + METRICS_FILE.read_text(encoding="utf-8"),
            "# Ready made tables\n" + "\n\n".join(_describe(con, name) for name in TABLES),
        ]
    else:
        clean = sorted(guard.CLEAN - {"po_lines", "delivery_lines"})
        sections.append(PLAIN_RULES)
    sections.append("# Clean tables\n" + "\n".join(f"{t}: {_columns(con, t)}" for t in clean))
    if with_definitions:
        sections.append(f"# Raw SAP tables, only for data errors\n{', '.join(sorted(guard.RAW))}")
    sections.append("# Names in the data\n" + _names(con))
    return "\n\n".join(sections)


def _one(con, sql: str):
    return con.execute(sql).fetchall()[0][0]


def _columns(con, table: str) -> str:
    described = con.execute(f"DESCRIBE {table}").fetchall()
    return ", ".join(f"{name} {kind}" for name, kind, *_ in described)


def _describe(con, name: str) -> str:
    table = TABLES[name]
    period = f" Two years of data: put a period on {table.date}." if table.date else ""
    notes = "".join(f"\n  {column}: {note}" for column, note in table.columns.items())
    return (
        f"{name}: {table.description}{period}\n  metrics: {', '.join(table.metrics)}\n"
        f"  columns: {_columns(con, name)}{notes}"
    )


def _names(con) -> str:
    def pairs(sql):
        return ", ".join(f"{code} {name}" for code, name in con.execute(sql).fetchall())

    return "\n".join(
        [
            "Categories (MATKL): " + pairs("SELECT MATKL, WGBEZ FROM clean_T023T ORDER BY MATKL"),
            "Buyers (EKGRP): " + pairs("SELECT EKGRP, EKNAM FROM clean_T024 ORDER BY EKGRP"),
            "Suppliers (LIFNR): " + pairs("SELECT LIFNR, NAME1 FROM clean_vendors ORDER BY LIFNR"),
            "Supplier countries (LAND1): US is domestic, MX is Mexico, all others are Asia",
        ]
    )


# -------------------------------------------------------------------- the loop


def answer(
    question: str,
    con: duckdb.DuckDBPyConnection,
    llm: LLM,
    previous: Answer | None = None,
    on_step: Callable[[str], None] = lambda step: None,
    with_definitions: bool = True,
    explain: bool = True,
) -> Answer:
    """Answer one question. `previous` is the answer a follow up builds on.

    `with_definitions=False` hides metrics.yaml and everything built from it: the evaluation uses it
    to measure what the definitions are worth.
    """
    on_step("Reading definitions")
    system = system_prompt(con, with_definitions)
    messages = [*_history(previous), {"role": "user", "content": question}]
    result = Answer(question, "failed")
    problem = None
    for attempt in range(1, RETRIES + 2):
        result.attempts = attempt
        on_step("Writing SQL")
        try:
            plan = llm.ask(system, messages, Plan)
        except LLMError as error:
            result.message = str(error)
            return result
        result.plan = plan
        try:
            on_step("Checking")
            if plan.action != "answer":
                if attempt == 1 and with_definitions:
                    _check_words(plan, question)
                result.kind, result.message = plan.action, _message(plan, question)
                return result
            checked = _check(plan, with_definitions)
            result.sql = checked.sql
            on_step("Running")
            result.rows = _run(con, checked.sql)
            _check_result(plan, checked, result.rows)
            result.headlines = [_headline(h, plan, result.rows) for h in plan.headlines[:2]]
        except guard.NotReadOnly as error:
            result.kind, result.sql = "refuse", ""
            result.message = f"{error} Ask me a question about the data instead."
            return result
        except (guard.GuardError, Problem) as error:
            problem = error
            result.problems.append(str(error))
            messages += [
                {"role": "assistant", "content": plan.model_dump_json()},
                {"role": "user", "content": f"That plan failed a check: {error}\nSend a new plan."},
            ]
            continue
        result.kind = "answer"
        result.changed = _changed(previous, plan)
        if explain:
            on_step("Explaining")
            result.explanation = _explain(result, llm)
        return result

    if isinstance(problem, NoRows):
        result.kind = "answer"
        result.headlines = []
        result.explanation = "Nothing in the data matches this. The SQL shows what I looked for."
    elif isinstance(problem, UnknownMetric):
        result.kind, result.sql = "clarify", ""
        result.message = f"{problem} Which defined metric is closest to what you need?"
    else:
        result.message = (
            "I could not answer this reliably, so I am not showing a number. "
            "Try naming the metric, the supplier or category, and the period."
        )
    return result


def _history(previous: Answer | None) -> list[dict]:
    """The last question, how it was read, and the first rows, so a follow up can build on it."""
    if previous is None or previous.plan is None:
        return []
    reply = previous.plan.model_dump_json()
    messages = [
        {"role": "user", "content": previous.question},
        {"role": "assistant", "content": reply},
    ]
    if len(previous.rows):
        rows = previous.rows.head(5).to_csv(index=False)
        messages[1]["content"] += f"\n\nFirst rows of the result:\n{rows}"
    return messages


# -------------------------------------------------------------------- checks before running


def _synonyms() -> dict[str, str]:
    entries = definitions()["metrics"]
    words = {w.lower(): name for name, e in entries.items() for w in e.get("synonyms", [])}
    return {**words, **{name.replace("_", " "): name for name in entries}}


def _check_words(plan: Plan, question: str) -> None:
    """A question that uses a known word for a metric needs an answer, not a clarification."""
    if plan.action != "clarify":
        return
    asked = f" {' '.join(question.lower().replace('?', ' ').replace(',', ' ').split())} "
    for word, name in _synonyms().items():
        if f" {word} " in asked:
            raise Problem(
                f'"{word}" means the metric {name}. Answer the question with it, unless another '
                "word in the question names a measure that is not defined."
            )


def _message(plan: Plan, question: str) -> str:
    """The LLM's clarifying question or refusal. It may repeat numbers, never bring new ones."""
    known = grounding.digits(question) | grounding.digits(METRICS_FILE.read_text(encoding="utf-8"))
    if plan.message and not grounding.unsupported(plan.message, known):
        return plan.message
    if plan.action == "refuse":
        return "I can only read this data, not change it. Ask me a question about it instead."
    return "I do not have a definition for that. Which metric do you mean?"


def _check(plan: Plan, with_definitions: bool) -> guard.Checked:
    checked = guard.check(plan.sql)
    if not checked.tables:
        raise Problem("The SQL reads no table.")
    if not with_definitions:
        if hidden := checked.tables & (guard.METRIC | guard.RAW | {"po_lines", "delivery_lines"}):
            raise Problem(f"There is no table {min(hidden)}.")
        return checked
    _check_metrics(plan, checked)
    _check_period(plan, checked)
    _check_sums(plan, checked)
    return checked


def _check_metrics(plan: Plan, checked: guard.Checked) -> None:
    """Every metric is defined, and read from a table that holds it as defined."""
    document = definitions()
    defined = {**document["metrics"], **document["data_quality_checks"]}
    synonyms = _synonyms()
    plan.metrics = list(dict.fromkeys(synonyms.get(m.lower(), m) for m in plan.metrics))
    for name in plan.metrics:
        if name not in defined:
            raise UnknownMetric(f'"{name}" is not defined in metrics.yaml.')
        homes = [table for table, entry in TABLES.items() if name in entry.metrics]
        if not checked.tables.intersection(homes):
            raise Problem(f"Read {name} from {' or '.join(homes)}, where it is ready made.")
    if not plan.metrics:
        measured = [c.name for c in plan.columns if c.unit not in PLAIN_UNITS]
        if measured:
            raise Problem(f"List the metrics.yaml key behind {', '.join(measured)} in metrics.")
    else:
        for table in sorted(checked.tables & guard.METRIC - {"vendor_facts"}):
            if not set(TABLES[table].metrics) & set(plan.metrics):
                options = ", ".join(TABLES[table].metrics)
                raise Problem(f"The SQL reads {table}, so list its metric too: {options}.")
    raw = checked.tables & guard.RAW
    if raw and not set(plan.metrics) & set(document["data_quality_checks"]):
        raise Problem(f"{min(raw)} holds known errors. Use clean_{min(raw)} or a ready made table.")


def _check_period(plan: Plan, checked: guard.Checked) -> None:
    """Tables with two years of data need a period, or the answer covers more than it says."""
    if "all" in plan.period.lower().split():
        return
    used = {column.name.lower() for column in _conditions(checked.tree)}
    for table in sorted(checked.tables & guard.METRIC):
        date = TABLES[table].date
        wanted = {date.lower(), "recent"} if table == "defect_months" else {date.lower()}
        if date and not used & wanted:
            raise Problem(f"{table} holds two years. Filter {date}, or set period to 'all data'.")


def _conditions(tree: exp.Query):
    for clause in tree.find_all(exp.Where, exp.Filter, exp.Having, exp.Case, exp.Join, exp.Qualify):
        yield from clause.find_all(exp.Column)


SAVINGS = {"hard_savings": "hard", "baseline_price": "hard",
           "cost_avoidance": "avoided", "announced_price": "avoided"}  # fmt: skip


def _savings_in(tree: exp.Query) -> dict[str, set[str]]:
    """Which column names carry hard savings, cost avoidance or both, followed through aliases."""
    carries = {name: {kind} for name, kind in SAVINGS.items()}

    def kinds(node: exp.Expression) -> set[str]:
        return set().union(*(carries.get(c.name.lower(), ()) for c in node.find_all(exp.Column)))

    for _ in range(5):  # deep enough for WITH parts that build on each other
        for alias in tree.find_all(exp.Alias):
            carries.setdefault(alias.alias.lower(), set()).update(kinds(alias.this))
        for union in tree.find_all(exp.SetOperation):
            for first, second in zip(union.left.selects, union.right.selects, strict=False):
                carries.setdefault(first.alias_or_name.lower(), set()).update(kinds(second))
    return carries


def _check_sums(plan: Plan, checked: guard.Checked) -> None:
    """Hard savings and cost avoidance are never added, and order values are not counted twice."""
    carries = _savings_in(checked.tree)
    summed = [h.column.lower() for h in plan.headlines if h.how == "sum"]
    totals = [
        {c.name.lower() for c in node.find_all(exp.Column)}
        for node in checked.tree.find_all(exp.Add, exp.Sum)
    ] + [{name} for name in summed]
    for names in totals:
        if len(set().union(*(carries.get(name, set()) for name in names))) > 1:
            raise Problem(
                "hard_savings and cost_avoidance must never be added. Put them in two columns, "
                "each from its own subquery."
            )
        if names & {"value_at_risk", "order_value"} and "order_risk_parts" in checked.tables:
            raise Problem(
                "An order repeats once per short component in order_risk_parts, so its value would "
                "count twice. Use order_risk alone for values; it lists suppliers and evidence."
            )


# -------------------------------------------------------------------- running, then checking


def _run(con, sql: str) -> pd.DataFrame:
    timer = Timer(SECONDS, con.interrupt)
    timer.start()
    try:
        return con.execute(sql).df()
    except duckdb.InterruptException as error:
        raise Problem(f"The query took longer than {SECONDS} seconds. Make it simpler.") from error
    except duckdb.Error as error:
        raise Problem(f"DuckDB said: {str(error)[:600]}") from error
    finally:
        timer.cancel()


def _check_result(plan: Plan, checked: guard.Checked, rows: pd.DataFrame) -> None:
    if rows.empty or rows.isna().all(axis=None):
        raise NoRows(
            "The query returned nothing. Check the filter values against the names listed."
        )
    if len(rows) > MAX_ROWS:
        raise Problem(f"The query returned more than {MAX_ROWS} rows. Group them or use LIMIT.")
    if len(rows.columns) > MAX_COLUMNS:
        raise Problem(f"{len(rows.columns)} columns are too many to read. Return at most 8.")
    if not plan.headlines:
        raise Problem("Add at least one headline.")
    units = _units(plan)
    for name in rows:
        numeric = pd.api.types.is_numeric_dtype(rows[name])
        if units.get(name) == "percent" and numeric and rows[name].abs().max() > 20:
            raise Problem(f"Return {name} as a share (0.25), not as a percentage (25).")
    for headline in plan.headlines[:2]:
        if headline.column not in rows:
            raise Problem(f"The headline column {headline.column} is not in the result.")
        if headline.how == "sum":
            if not pd.api.types.is_numeric_dtype(rows[headline.column]):
                raise Problem(f"{headline.column} is not a number, so it cannot be added up.")
            if units.get(headline.column) in ("percent", "ppm", "days", "price", "points"):
                raise Problem(f"{headline.column} cannot be added up. Calculate the total in SQL.")
        if grounding.unsupported(headline.label, grounding.digits(checked.sql)):
            raise Problem("Write headline labels without numbers.")


def _units(plan: Plan) -> dict[str, str]:
    return {column.name: column.unit for column in plan.columns}


# -------------------------------------------------------------------- words around the result


def show(value, unit: str) -> str:
    """One value in the format of its unit."""
    if value is None or pd.isna(value):
        return "–"
    if isinstance(value, (bool, np.bool_)):
        return "Yes" if value else "No"
    if unit == "date" or hasattr(value, "year"):
        return text.day(value)
    if isinstance(value, str) or unit == "text":
        return str(value)
    if unit == "usd":
        return text.money(value)
    if unit == "price":
        return text.price(value)
    if unit == "percent":
        return text.percent(value)
    if unit in ("ppm", "count"):
        return f"{value:,.0f}"
    return f"{value:,.1f}{' days' if unit == 'days' else ''}"


def headline_value(headline: Headline, rows: pd.DataFrame):
    column = rows[headline.column]
    if headline.how == "count":
        return column.nunique()
    return column.sum() if headline.how == "sum" else column.iloc[0]


def _headline(headline: Headline, plan: Plan, rows: pd.DataFrame) -> tuple[str, str]:
    unit = "count" if headline.how == "count" else _units(plan).get(headline.column, "number")
    return headline.label, show(headline_value(headline, rows), unit)


def _explain(result: Answer, llm: LLM) -> str:
    """Two sentences from the LLM, or one from Python if it keeps adding numbers."""
    rows = result.rows.head(ROWS_TO_EXPLAIN)
    units = _units(result.plan)
    labels = {c.name: c.label for c in result.plan.columns}
    shown = pd.DataFrame(
        {labels.get(n, n): [show(v, units.get(n, "number")) for v in rows[n]] for n in rows}
    )
    headlines = "\n".join(f"{label}: {value}" for label, value in result.headlines)
    facts = (
        f"Question: {result.question}\nPeriod: {result.plan.period}\n{headlines}\n"
        f"Rows in the result: {len(result.rows)}\n{shown.to_csv(index=False)}"
    )
    allowed = grounding.allowed_from(rows) | grounding.digits(facts) | {float(len(result.rows))}
    messages = [{"role": "user", "content": facts}]
    for _ in range(2):
        try:
            words = llm.ask(EXPLAIN, messages, Explanation).text.strip()
        except LLMError:
            break
        wrong = grounding.unsupported(words, allowed)
        if words and not wrong:
            return words
        messages += [
            {"role": "assistant", "content": words or "(empty)"},
            {"role": "user", "content": f"Not in the result: {', '.join(wrong)}. Write it again "
             "with only numbers from the result."},
        ]  # fmt: skip
    label, value = result.headlines[0]
    return f"{label}: {value}. The table shows the {text.count(len(result.rows), 'row')} behind it."


def _changed(previous: Answer | None, plan: Plan) -> list[str]:
    """What a follow up changed compared with the question before it, in plain words."""
    if previous is None or previous.kind != "answer" or previous.plan is None:
        return []
    before, now = reading(previous.plan), reading(plan)
    changes = [
        f"{part} {before[part] or 'none'} → {now[part] or 'none'}"
        for part in now
        if before[part].lower() != now[part].lower()
    ]
    return changes if len(changes) < len(now) else []  # everything new means a new question


def reading(plan: Plan) -> dict[str, str]:
    """How the question was read, for the interpretation line above an answer."""
    return {
        "metric": ", ".join(name.replace("_", " ") for name in plan.metrics) or "list of records",
        "filters": ", ".join(plan.filters),
        "by": plan.group_by,
        "period": plan.period,
    }
