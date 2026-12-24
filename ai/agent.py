"""The AI analyst: question in, checked answer out.

The LLM plans, writes one SELECT and explains the result. Python does everything that decides
whether the answer is right: it guards and runs the SQL, checks it against data/metrics.yaml,
computes and formats the headline, and rejects an explanation with a number that is not in the
result. A plan that fails a check goes back to the LLM with the reason, at most twice.
"""

import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from threading import Timer
from typing import Literal

import duckdb
import numpy as np
import pandas as pd

from ai import checks, entities, grounding, guard
from ai.lineage import Lineage
from ai.llm import LLM, LLMError, Meter, Spent
from ai.plan import Explanation, Headline, NoRows, Plan, Problem, UnknownMetric, units
from engine.config import METRICS_FILE
from engine.metric_tables import TABLES
from ui import text

RETRIES = 2
SECONDS = 10  # a query that takes longer is stopped
ROWS_TO_EXPLAIN = 20
STEPS = ("Reading definitions", "Writing SQL", "Checking", "Running", "Explaining")


@dataclass
class Answer:
    question: str
    kind: Literal["answer", "clarify", "refuse", "failed", "limit"]
    message: str = ""  # what to say when there is no result
    plan: Plan | None = None
    sql: str = ""
    rows: pd.DataFrame = field(default_factory=pd.DataFrame)
    headlines: list[tuple[str, str]] = field(default_factory=list)  # label, formatted value
    explanation: str = ""  # the lead sentence Python writes, then the model's why if it passed
    why: str = ""  # the model's sentence alone, kept so a saved answer can replay it
    changed: list[str] = field(default_factory=list)
    attempts: int = 1
    problems: list[str] = field(default_factory=list)  # why earlier attempts were sent back
    saved: str = ""  # the day the model wrote a saved answer, which was then run again
    spent: Spent | None = None  # time, model, tokens and cost of this answer's own calls
    names: dict[str, dict[str, str]] = field(default_factory=dict)  # code column: code -> name
    counted: set[float] = field(default_factory=set)  # counts the lead says that no cell holds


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
- Never type a number into a result column. To count, count rows of the thing the question asks
  about: count(*) over rows that are one each, such as PO lines or production orders. Use
  count(DISTINCT key) only when it asks how many different ones, such as different suppliers
  across many PO lines.
- A ranking or "top" question always sorts by the measure being ranked, so the first row is the
  top one.
- A question about the items of one supplier, part or order lists them sorted by the measure it
  asks about.
- Give every subquery in FROM a name. Never add up a column after a join that can repeat its rows.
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

WHY = """The reader already sees the lead sentence and the table of the result. Write the one
sentence that comes after the lead: why it is so, or what the rows have in common, from the result.
At most 20 words. No digits and no number words. No codes or ID numbers: use names. No SQL and no
table or column names. Do not repeat the lead sentence and do not add new facts."""
WHY_WORDS = 20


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
        sections.append(PLAIN_RULES)
    title, tables = ("Clean tables", clean) if with_definitions else ("SAP tables", guard.RAW)
    described = "\n".join(f"{name}: {_columns(con, name)}" for name in sorted(tables))
    sections.append(f"# {title}\n{described}")
    if with_definitions:
        sections.append(f"# Raw SAP tables, only for data errors\n{', '.join(sorted(guard.RAW))}")
    sections.append(
        "# Names in the data\n" + _names(con, "clean_vendors" if with_definitions else "LFA1")
    )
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


def _names(con, vendors: str) -> str:
    def pairs(sql):
        return ", ".join(f"{code} {name}" for code, name in con.execute(sql).fetchall())

    return "\n".join(
        [
            "Categories (MATKL): " + pairs("SELECT MATKL, WGBEZ FROM clean_T023T ORDER BY MATKL"),
            "Buyers (EKGRP): " + pairs("SELECT EKGRP, EKNAM FROM clean_T024 ORDER BY EKGRP"),
            "Suppliers (LIFNR): " + pairs(f"SELECT LIFNR, NAME1 FROM {vendors} ORDER BY LIFNR"),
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
    retries: int | None = None,
) -> Answer:
    """Answer one question. `previous` is the answer a follow up builds on. `retries` is how often
    a plan sent back may be written again: RETRIES in the app, fewer in the evaluation.

    `with_definitions=False` leaves only the raw SAP tables, without metrics.yaml and everything
    built from it: the evaluation uses it to measure what the definitions are worth.

    The answer keeps what it spent: seconds from question to answer, and the tokens of its own
    calls, measured, never estimated.
    """
    start, meter = time.perf_counter(), Meter(llm)
    retries = RETRIES if retries is None else retries
    result = _answer(question, con, meter, previous, on_step, with_definitions, explain, retries)
    result.spent = meter.spent(time.perf_counter() - start)
    return result


def _answer(
    question: str,
    con: duckdb.DuckDBPyConnection,
    llm: LLM,
    previous: Answer | None,
    on_step: Callable[[str], None],
    with_definitions: bool,
    explain: bool,
    retries: int = RETRIES,
) -> Answer:
    on_step("Reading definitions")
    system = system_prompt(con, with_definitions)
    messages = [*_history(previous), {"role": "user", "content": question}]
    result = Answer(question, "failed")
    problem = None
    for attempt in range(1, retries + 2):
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
            checked = checks.before_running(plan, with_definitions)
            result.sql = checked.sql
            on_step("Running")
            result.rows = checks.tidy(_run(con, checked.sql))
            checks.after_running(plan, checked, result.rows)
            result.rows, result.names = named(con, checked, plan, result.rows)
            plan._suppliers = suppliers_counted(con, plan, result.rows)
            result.headlines = [
                _headline(h, plan, result.rows, result.names) for h in plan.headlines[:2]
            ]
        except guard.NotReadOnly as error:
            result.kind, result.sql = "refuse", ""
            result.message = f"{error} Ask me a question about the data instead."
            return result
        except (guard.GuardError, Problem) as error:
            if isinstance(error, NoRows) and isinstance(problem, NoRows):
                break  # asked twice, nothing twice: that is the answer
            problem, reason = error, str(error)
            read = plan.sql.lower()
            if with_definitions and "flagged_records" not in read and "data_health" not in read:
                reason = f"{reason} {checks.quality_source(question)}".strip()
            result.problems.append(reason)
            messages += [
                {"role": "assistant", "content": plan.model_dump_json()},
                {
                    "role": "user",
                    "content": f"That plan failed a check: {reason}\nSend a new plan.",
                },
            ]
            continue
        result.kind = "answer"
        result.changed = _changed(previous, plan)
        plan.follow_ups = [
            chip
            for chip in plan.follow_ups  # "top 5" asks for something, "fell 14%" claims something
            if all(n.isdigit() or n.lower() in grounding.WORDS for n in _claims(chip, question))
        ]
        if explain:
            on_step("Explaining")
            sentence(result, llm, vendor_names(con))
        return result

    if isinstance(problem, NoRows):
        result.kind = "answer"
        result.headlines, result.rows = [], result.rows.iloc[:0]
        result.explanation = "Nothing in the data matches this. The SQL shows what I looked for."
    elif isinstance(problem, UnknownMetric):
        result.kind, result.sql = "clarify", ""
        result.message = f"{problem} Which defined metric is closest to what you need?"
    else:
        result.message = (
            "I can't answer that reliably from this data, so I show no number. "
            "Name the metric, the supplier or category, and the period, then ask again."
        )
    return result


def _history(previous: Answer | None) -> list[dict]:
    """The last question, how it was read, and the first rows, so a follow up can build on it."""
    if previous is None or previous.plan is None:
        return []
    if previous.kind == "clarify":  # what the user saw, not the plan behind it
        reply = previous.message
        if previous.plan.follow_ups:
            reply += "\nI offered: " + " | ".join(previous.plan.follow_ups)
    else:
        reply = previous.plan.model_dump_json()
    messages = [
        {"role": "user", "content": previous.question},
        {"role": "assistant", "content": reply},
    ]
    if len(previous.rows):
        rows = previous.rows.head(5).to_csv(index=False)
        messages[1]["content"] += f"\n\nFirst rows of the result:\n{rows}"
    return messages


# -------------------------------------------------------------------- questions back and refusals


ANSWER_WITH_IT = (
    "Answer the question with it, unless another word in the question names a measure that is not "
    "defined."
)


def _check_words(plan: Plan, question: str) -> None:
    """A question that uses a known word for a metric needs an answer, not a clarification."""
    if plan.action != "clarify":
        return
    known = checks.definitions()["metrics"]
    asked = f" {' '.join(question.lower().replace('?', ' ').replace(',', ' ').split())} "
    for word, name in checks.synonyms().items():
        if f" {word} " in asked:
            trend = f"{name}_trend"
            change = f" ({trend} when it asks for a change)" if trend in known else ""
            raise Problem(f'"{word}" means the metric {name}{change}. {ANSWER_WITH_IT}')
    for term, meaning in checks.terms().items():  # "main battery supplier" is a main supplier
        if all(f" {word}" in asked for word in term.split()):
            raise Problem(f'"{term}" is defined: {meaning}. {ANSWER_WITH_IT}')


def _message(plan: Plan, question: str) -> str:
    """The LLM's clarifying question or refusal, unless it brings a number of its own."""
    if plan.message and not _claims(plan.message, question):
        return plan.message
    if plan.action == "refuse":
        return "I can only read this data, not change it. Ask me a question about it instead."
    return "I do not have a definition for that. Which metric do you mean?"


def _claims(words: str, question: str) -> list[str]:
    return checks.claims(words, plain=grounding.digits(question))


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
    if unit == "pts":
        return text.points(value)
    if unit == "of 100":  # a 0 to 100 score says its scale
        return f"{value:,.1f} of 100"
    if unit == "ppm":  # a rate: "Worst defect rate 4,028" alone reads as a count
        return f"{value:,.0f} per million"
    if unit == "count":
        return f"{value:,.0f}"
    return f"{value:,.1f}{' days' if unit == 'days' else ''}"


def headline_value(headline: Headline, rows: pd.DataFrame):
    """The number a headline shows, from the rows. A count counts the different values of its
    key column. A count of a yes or no column counts the yes rows, or the different keys among
    them when checks.fit_to_rows found the key (one supplier flagged in 3 months is 1)."""
    column = rows[headline.column]
    if headline.how == "count":
        if checks.yes_no(column):
            yes = column.fillna(False).astype(bool).to_numpy()
            if headline._key and headline._key in rows:
                return int(rows.loc[yes, headline._key].nunique())
            return int(yes.sum())
        return column.nunique()
    return column.sum() if headline.how == "sum" else column.iloc[0]


def plan_record(plan: Plan | None) -> dict | None:
    """The plan as the analyst used it, for a run file: how each headline was read, the key a
    yes or no count counted, the headlines the rows could not support and why, and what a row
    is."""
    if plan is None:
        return None
    record = plan.model_dump()
    for kept, headline in zip(record["headlines"], plan.headlines, strict=True):
        if headline._key:
            kept["key"] = headline._key
    return record | {"dropped_headlines": plan._dropped, "rows_are": plan._rows_are}


def point_changes(plan: Plan | None) -> set[str]:
    """The result columns that are a change between two rates, shown in percentage points."""
    return set(plan._points) if plan is not None else set()


def shown_units(plan: Plan) -> dict[str, str]:
    """Each column's unit as shown: a change between two rates reads in points (pts), a 0 to 100
    score with its scale ("of 100")."""
    scores = {name: "of 100" for name in plan._out_of_100}
    return units(plan) | scores | {name: "pts" for name in point_changes(plan)}


def suppliers_counted(con, plan: Plan, rows: pd.DataFrame) -> dict[str, tuple[int, str]]:
    """For each count headline over supplier codes (LIFNR) that holds one supplier entered twice:
    how many suppliers the codes are, and "twice" or "more than once" when every code counted is
    such a record (the vendor master check). Records are not suppliers: "Duplicate suppliers 2"
    was one supplier with two records."""
    found = {}
    labels = {column.name: column.label for column in plan.columns}
    for headline in plan.headlines[:2]:
        column = headline.column
        if headline.how != "count" or column not in rows or checks.yes_no(rows[column]):
            continue
        codes = rows[column].dropna().astype(str).unique().tolist()
        if not codes or not all(code.isdigit() for code in codes):
            continue
        if _entity(column, labels.get(column, "")) != "supplier":
            continue
        marks = ", ".join("?" * len(codes))
        golden = dict(con.execute(
            f"SELECT LIFNR, golden_LIFNR FROM dq_vendor_map WHERE LIFNR IN ({marks})", codes
        ).fetchall())  # fmt: skip
        if set(codes) - set(golden) or len(set(golden.values())) == len(codes):
            continue  # not all supplier codes, or no supplier twice among them
        per_supplier = pd.Series(list(golden.values())).value_counts()
        how = ""
        if (per_supplier > 1).all():
            how = "twice" if (per_supplier == 2).all() else "more than once"
        found[column] = (len(per_supplier), how)
    return found


def _headline(
    headline: Headline, plan: Plan, rows: pd.DataFrame, names: dict | None = None
) -> tuple[str, str]:
    unit = "count" if headline.how == "count" else shown_units(plan)[headline.column]
    value = headline_value(headline, rows)
    if headline.how == "count" and headline.column in plan._suppliers:
        suppliers, how = plan._suppliers[headline.column]
        label = f"{'Supplier' if suppliers == 1 else 'Suppliers'} entered {how}"
        return label if how else headline.label, f"{suppliers} ({value} records)"
    name = (names or {}).get(headline.column, {}).get(value) if isinstance(value, str) else None
    return headline.label, f"{name} ({value})" if name else show(value, unit)


# Codes a person knows by name, and the clean table that names them.
NAMES = {
    "ekgrp": ("clean_T024", "EKGRP", "EKNAM"),
    "lifnr": ("clean_vendors", "LIFNR", "NAME1"),
    "matnr": ("clean_MARA", "MATNR", "MAKTX"),
    "matkl": ("clean_T023T", "MATKL", "WGBEZ"),
}


def named(con, checked: guard.Checked, plan: Plan, rows: pd.DataFrame):
    """Rows with a name column beside each column of buyer, supplier, part or category codes, and
    the names by code for the headlines. q07 showed "N02"; a person reads "Mateus Quillfeather".

    A column is a code column when its values come from EKGRP, LIFNR, MATNR or MATKL. Nothing is
    added when another column already holds the names, or when a code has no name."""
    try:
        lineage = Lineage(checked.tree)
    except Exception:  # a query the tracer cannot follow is shown as it is
        return rows, {}
    out, found = rows, {}
    for column in [c for c in plan.columns if c.unit == "text" and c.name in rows]:
        kinds = {field for _, field in lineage.output(column.name) if field in NAMES}
        codes = rows[column.name].dropna().astype(str).unique().tolist()
        if len(kinds) != 1 or not codes:
            continue
        table, key, field = NAMES[kinds.pop()]
        marks = ", ".join("?" * len(codes))
        known = dict(con.execute(
            f"SELECT {key}, {field} FROM {table} WHERE {key} IN ({marks})", codes
        ).fetchall())  # fmt: skip
        first = str(rows[column.name].iloc[0])
        texts = {str(v) for c in rows.columns if c != column.name for v in rows[c].head(1)}
        if first not in known or known[first] in texts:  # no name, or already shown
            continue
        found[column.name] = known
        place = list(out.columns).index(column.name) + 1
        out = out.copy()
        out.insert(place, f"{column.name}_name", rows[column.name].astype(str).map(known))
        at = plan.columns.index(column) + 1
        plan.columns.insert(at, column.model_copy(update={
            "name": f"{column.name}_name",
            "label": re.sub(r"\s+(code|id|number|no\.?)$", "", column.label, flags=re.I) + " name",
        }))  # fmt: skip
    return out, found


def sentence(result: Answer, llm: LLM, vendors: Iterable[str] = ()) -> str:
    """The engine's lead sentence, then at most one short why from the model.

    The model's sentence may hold no number at all, so every number shown comes from the lead. It
    gets one retry when it breaks a rule; after that the lead stands alone.
    """
    vendors = list(vendors)
    first = lead(result, vendors)
    rows = result.rows.head(ROWS_TO_EXPLAIN)
    unit = units(result.plan)
    labels = {c.name: c.label for c in result.plan.columns}
    shown = pd.DataFrame({labels.get(n, n): [show(v, unit[n]) for v in rows[n]] for n in rows})
    facts = (
        f"Question: {result.question}\nPeriod: {result.plan.period}\nLead sentence: {first}\n"
        f"Rows in the result: {len(result.rows)}\n{shown.to_csv(index=False)}"
    )
    messages = [{"role": "user", "content": facts}]
    result.why = ""
    for _ in range(2):
        try:
            words = llm.ask(WHY, messages, Explanation).text.strip()
        except LLMError:
            break
        broken = why_problems(words, vendors)
        if not broken:
            result.why = words
            break
        messages += [
            {"role": "assistant", "content": words or "(empty)"},
            {"role": "user", "content": f"That sentence breaks a rule: {'; '.join(broken)}. "
             "Write it again."},
        ]  # fmt: skip
    result.explanation = f"{first} {result.why}".strip()
    return result.explanation


# Words that are numbers, and names that belong to SAP rather than to the reader.
NUMBER_WORDS = re.compile(
    rf"\b({'|'.join(w for w in grounding.WORDS if w != 'one')}|thousand|million|billion|dozen"
    r"|half|twice|double|triple|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)s?\b",
    re.IGNORECASE,
)
SAP_TABLES = set(
    "EKKO EKPO EKET EKBE LFA1 MARA MARC MARD MBEW RESB AFKO AFPO QALS EINA EINE T024 T023T".split()
)
SAP_NAMES = {key for key in text.SAP_FIELDS if key.isupper()} | SAP_TABLES  # codes, not "buyer"
CAPS = re.compile(r"\b[A-Z][A-Z0-9]{3,}\b")  # EKPO, MATKL, FAST: codes, not words
SNAKE = re.compile(r"\b[A-Za-z]+_[A-Za-z_]+\b")  # value_at_risk: a column name
CAMEL = re.compile(r"\b[a-z]+[A-Z][A-Za-z]*\b")  # valueAtRisk: a column name too


def why_problems(words: str, vendors: Iterable[str] = ()) -> list[str]:
    """What keeps the model's why sentence off the screen. Empty means it may be shown."""
    if not words:
        return ["it is empty"]
    rest = words
    for name in sorted(vendors, key=len, reverse=True):  # names hold "Co., Ltd." and capitals
        rest = re.sub(re.escape(name), "Supplier", rest, flags=re.IGNORECASE)
    problems = []
    if re.search(r"\d", words):
        problems.append("it has a digit")
    if NUMBER_WORDS.search(rest):
        problems.append("it has a number word")
    if len(words.split()) > WHY_WORDS:
        problems.append(f"it is longer than {WHY_WORDS} words")
    if re.search(r"[.!?;][\"')\]]*\s+\S", rest.rstrip()):
        problems.append("it is more than one sentence")
    codes = [w for w in CAPS.findall(rest) if w not in ("OTIF",)] + SNAKE.findall(rest)
    codes += CAMEL.findall(rest)
    codes += [w for w in re.findall(r"\b\w+\b", rest) if w.upper() in SAP_NAMES]  # any case
    if codes:
        problems.append(f"it has a code or field name ({', '.join(dict.fromkeys(codes))})")
    return problems


def vendor_names(con) -> list[str]:
    """Supplier names, so a sentence can be checked and its main supplier found."""
    try:
        return [name for (name,) in con.sql("SELECT NAME1 FROM clean_vendors").fetchall()]
    except duckdb.Error:
        return []


# -------------------------------------------------------------------- the lead sentence

CODE = re.compile(r"^[A-Z0-9][A-Z0-9_-]*\d[A-Z0-9_-]*$")  # 1000453, FAST-0019: not a name
_entity = entities.entity


def _lower(label: str) -> str:
    """At-risk orders -> at-risk orders, but OTIF stays OTIF."""
    return label if label[:2].isupper() else label[:1].lower() + label[1:]


def _singular(label: str) -> str:
    """ "orders at risk" -> "order at risk", "at-risk orders" -> "at-risk order": the first plural
    word loses its s."""
    words = label.split(" ")
    for i, word in enumerate(words):
        if word.isalpha() and word.endswith("s") and not word.endswith("ss") and len(word) > 3:
            words[i] = word[:-1]
            break
    return " ".join(words)


def _rank_word(column) -> str:
    """ "led by" only when the first row holds the largest value, "lowest" when the smallest,
    otherwise "starting with": the rows' own order, with no claim about rank."""
    values = pd.to_numeric(column, errors="coerce")
    first = values.iloc[0]
    if pd.isna(first) or values.nunique() < 2:
        return "starting with"
    if first >= values.max():
        return "led by"
    return "lowest" if first <= values.min() else "starting with"


_plural = entities.plural


def _period(period: str, already: str) -> str:
    period = re.split(r" / |;", period)[0].strip()  # "last 12 months / trend uses ..." -> the first
    if not period or period.lower() in already.lower():
        return ""
    timed = period.lower().startswith(("last ", "past ", "next ", "this "))
    if timed and re.search(r"\d", period):
        return f" in the {period}"  # in the last 12 months, in the next 30 days
    return f" {period}" if timed else f", {period}"  # next month, this year


def _amount(value, unit: str) -> str:
    return text.money3(value) if unit == "usd" and pd.notna(value) else show(value, unit)


def _row_names(result: Answer, short: bool = True) -> pd.Series:
    """The column that names each row: a product, supplier or buyer, not a code or a date."""
    rows, plan = result.rows, result.plan
    for column in plan.columns:
        values = rows[column.name] if column.name in rows else None
        if column.unit != "text" or values is None or not len(values):
            continue
        first = values.iloc[0]
        if isinstance(first, str) and first and not CODE.match(first) and not SNAKE.match(first):
            if short and _entity(column.name, column.label) == "supplier":
                return values.fillna("").astype(str).map(text.short_name)
            return values.fillna("").astype(str)
    return pd.Series([""] * len(rows))


def _per(result: Answer, key: str) -> str:
    """What tells apart rows that share `key`: a one word date column ("month") that is
    different in each row of one key, so the rows are months of a supplier. "" if none is."""
    rows = result.rows
    for column in result.plan.columns:
        word = column.label.strip().lower()
        if column.unit != "date" or column.name not in rows or not word.isalpha():
            continue
        if not rows.duplicated([key, column.name]).any():
            return word
    return ""


def _supplier_rows(result: Answer, vendors: list[str]) -> dict[str, int]:
    """Each supplier named in the rows, and in how many, when rows are not suppliers."""
    columns = [c.name for c in result.plan.columns if c.unit == "text" and c.name in result.rows
               and _entity(c.name, c.label) == "supplier"]  # fmt: skip
    if not columns:
        return {}
    # pandas 3 keeps a missing cell as NaN through astype(str), so it is emptied first
    cells = result.rows[columns].fillna("").astype(str).agg(" | ".join, axis=1).str.lower()
    found = {name: int(cells.str.contains(name.lower(), regex=False).sum()) for name in vendors}
    if not vendors:
        found = result.rows[columns[0]].astype(str).value_counts().to_dict()
    return {name: k for name, k in found.items() if k}


def _main_supplier(result: Answer, vendors: list[str]) -> tuple[str, int]:
    """The supplier named in the most rows, and in how many, when rows are not suppliers."""
    found = _supplier_rows(result, vendors)
    if not found:
        return "", 0
    best = max(found, key=lambda name: found[name])  # the first of equals: the row order decides
    return text.short_name(best), found[best]


def _names_in(name: str, words: str) -> bool:
    """Is `name`, or the first word of it, already a word of `words`?"""
    first = name.split(" ")[0]
    return bool(first) and re.search(rf"\b{re.escape(first)}\b", words, re.IGNORECASE) is not None


def _name_at(name: str, amount: str) -> str:
    """ "Mateus Quillfeather at $2.19M", but a supplier once: when the headline's value is itself
    a name ("Worst quality supplier", "Top supplier"), the value is the full name and is said
    alone, never "Orisento at Orisento Sensing Co., Ltd."."""
    if not name:
        return amount
    if _names_in(name, amount) or _names_in(amount, name):
        return amount
    return f"{name} at {amount}"


def lead(result: Answer, vendors: Iterable[str] = ()) -> str:
    """The first sentence, written by Python from the answer's own rows: how many, how much, who.

    "5 at-risk orders next month: $11.9M value at risk, all waiting on Orisento; 2 also need
    parts from Arneses."
    """
    plan, rows, vendors = result.plan, result.rows, list(vendors)
    if plan is None or rows.empty:
        return ""
    unit = shown_units(plan)
    count = next((h for h in plan.headlines[:2] if h.how == "count" and h.column in rows), None)
    value = next((h for h in plan.headlines[:2] if h.how != "count" and h.column in rows), None)
    names = _row_names(result)
    if count:
        n = int(headline_value(count, rows))  # the same number as the count headline
        label = _lower(count.label.strip())
        subject = f"{n} {_singular(label) if n == 1 else label}"
        thing = _entity(count.column, count.label)
        if count.column in plan._suppliers:  # 1 supplier entered twice (2 records)
            suppliers, how = plan._suppliers[count.column]
            words = f"{'supplier' if suppliers == 1 else 'suppliers'} entered {how}"
            subject = f"{suppliers} {words if how else label} ({n} records)"
    else:
        n = len(rows)
        first = plan.columns[0]
        thing = _entity(first.name, first.label)
        if plan._rows_are and first.name.lower() == plan.group_by.strip().lower():
            thing = plan._rows_are  # "Supplier region" grouped by region: 2 regions
        repeated = ""
        if first.name in rows and rows[first.name].nunique() < n:
            repeated = thing  # it repeats, so a row is not one of it: PO lines of 2 orders
            thing = "row"
        if thing == "row":  # the column does not say: the grouping or the table does, or nothing
            lines = {"ebeln", "ebelp"} <= {str(c).lower() for c in rows.columns}
            said = plan._rows_are if plan._rows_are != repeated else ""  # q12: 3 months, 1 supplier
            thing = said or ("PO line" if lines else "result")
        subject = f"{n} {_plural(thing, n)}"
        per = _per(result, first.name) if repeated and repeated != "row" else ""
        if per:  # each row is one month of one supplier: say both, never "3 suppliers"
            k = rows[first.name].nunique()
            subject = f"{n} {_plural(per, n)} of {k} {_plural(repeated, k)}"
        if not plan.headlines:  # no number the rows support: say what is shown, not a total
            subject = f"Here are the {subject}"
    period = _period(plan.period, subject)
    if count and plan._suppliers.get(count.column, (0, ""))[1]:
        period = ""  # the vendor master has no dates: a supplier is entered twice, not "lately"

    if len(rows) == 1:
        name = names.iloc[0]
        if value:
            title = value.label.strip()
            amount = _amount(headline_value(value, rows), unit.get(value.column, "number"))
            said = _name_at(name, amount)
            sentence = f"{title[:1].upper()}{title[1:]}{_period(plan.period, title)}: {said}"
            return sentence.rstrip(".") + "."  # "S.A. de C.V." ends the sentence with one period
        return f"{subject}{period}{': ' + name if name else ''}".rstrip(".") + "."

    words = f"{subject}{period}"
    if value and value.how == "sum":
        words += f": {_amount(headline_value(value, rows), unit.get(value.column, 'number'))} "
        words += _lower(value.label.strip())
    elif value and names.iloc[0] and rows[value.column].nunique() > 1:  # 9 in every row ranks none
        amount = _amount(headline_value(value, rows), unit.get(value.column, "number"))
        words += f", {_rank_word(rows[value.column])} {_name_at(names.iloc[0], amount)}"
    elif n <= 3 and n == len(rows) and names.iloc[0]:  # one row per thing counted: name them
        listed = [name for name in names if name]
        full = list(dict.fromkeys(name for name in _row_names(result, short=False) if name))
        if len({name.lower() for name in listed}) < len(listed):  # two short names alike: say all
            listed = full  # each record once, never one name three times
        words += ": " + (" and ".join(listed) if len(listed) < 3
                         else f"{', '.join(listed[:-1])} and {listed[-1]}")  # fmt: skip
    supplier, k = _main_supplier(result, list(vendors)) if thing != "supplier" else ("", 0)
    waiting = "waiting on" if thing == "order" else "from"
    if supplier and _names_in(supplier, words):
        supplier = ""  # already named in this sentence: once is enough
    if supplier and k == len(rows):
        words += f", all {waiting} {supplier}"
        if thing == "order" and vendors:  # the orders' other suppliers, as Supply risk counts
            found = _supplier_rows(result, vendors)
            others = [(name, n) for name, n in found.items() if text.short_name(name) != supplier]
            others.sort(key=lambda other: -other[1])
            words += text.also_from(others)
            result.counted = {float(n) for _, n in others}
    elif supplier and k > len(rows) / 2:
        words += f", mostly {waiting} {supplier}"
    return words.rstrip(".") + "."


def _allowed(result: Answer) -> tuple[set, set]:
    """The numbers a sentence about this result may use: its rows, totals and question."""
    values, plain = grounding.allowed_from(result.rows.head(ROWS_TO_EXPLAIN))
    totals = [(h.column, headline_value(h, result.rows)) for h in result.plan.headlines[:2]]
    totals = [(c, float(v)) for c, v in totals if isinstance(v, (int, float, np.number)) and v == v]
    values |= {v for _, v in totals}
    points = point_changes(result.plan)  # a change of -0.25 between two rates reads "-25 pts"
    for column in points & set(result.rows.columns):
        shown = pd.to_numeric(result.rows[column].head(ROWS_TO_EXPLAIN), errors="coerce")
        values |= {float(v) * 100 for v in shown.dropna()}
    values |= {v * 100 for c, v in totals if c in points}
    plain |= grounding.digits(f"{result.question} {result.plan.period} {len(result.rows)}")
    return values, plain | result.counted


def grounded(result: Answer) -> bool:
    """Is every number in the shown sentence found in the result? The Checks tab says so."""
    if result.rows.empty or not result.plan:
        return not grounding.unsupported(result.explanation)
    return not grounding.unsupported(result.explanation, *_allowed(result))


def _changed(previous: Answer | None, plan: Plan) -> list[str]:
    """What a follow up changed compared with the question before it, in plain words."""
    if previous is None or previous.kind != "answer" or previous.plan is None:
        return []
    before, now = reading(previous.plan), reading(plan)
    changed = [part for part in now if before[part].lower() != now[part].lower()]
    if "metric" in changed and len(changed) > 1:
        return []  # another metric read another way is a new question, not a follow up
    return [f"{part} {before[part] or 'none'} → {now[part] or 'none'}" for part in changed]


def reading(plan: Plan) -> dict[str, str]:
    """How the question was read, for the interpretation line above an answer."""
    return {
        "metric": ", ".join(name.replace("_", " ") for name in plan.metrics) or "list of records",
        "filters": ", ".join(plan.filters),
        "by": plan.group_by,
        "period": plan.period,
    }
