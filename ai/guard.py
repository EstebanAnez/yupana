"""The gate between the LLM and the database: one SELECT over known tables, or nothing.

The database connection is read only as well (engine/db.py), so this is the first of two locks.
"""

from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from engine import metric_tables
from engine.db import RAW_TABLES

RAW = frozenset(RAW_TABLES)
CLEAN = frozenset(
    {"clean_vendors", "po_lines", "delivery_lines"}
    | {f"clean_{name}" for name in RAW_TABLES if name != "LFA1"}
)
METRIC = frozenset(metric_tables.TABLES)
ALLOWED = {name.lower(): name for name in RAW | CLEAN | METRIC}

# Functions sqlglot has no class for. Anything else it does not know is refused.
PLAIN_FUNCTIONS = {"as_of", "date_part", "strip_accents"}
CLOCKS = (exp.CurrentDate, exp.CurrentTimestamp, exp.CurrentTime, exp.CurrentDatetime,
          exp.Localtime, exp.Localtimestamp)  # fmt: skip
CLOCK_NAMES = {"now", "get_current_timestamp", "transaction_timestamp", "current_localtime"}
NOT_ALLOWED = (exp.GenerateSeries, exp.Rand, exp.CurrentUser, exp.CurrentDatabase,
               exp.CurrentVersion, exp.ReadCSV, exp.ReadParquet)  # fmt: skip


class GuardError(ValueError):
    """The SQL may not run. The message says why, in words the LLM can act on."""


class NotReadOnly(GuardError):
    """Something other than a SELECT. Never worth another try."""


@dataclass(frozen=True)
class Checked:
    sql: str  # written back from the checked tree, so what was checked is what runs
    tables: frozenset[str]
    tree: exp.Query


def check(sql: str) -> Checked:
    """Return the SQL that may run, or raise GuardError."""
    try:
        statements = [s for s in sqlglot.parse(sql, dialect="duckdb") if s is not None]
    except SqlglotError as error:
        raise GuardError(f"The SQL could not be read: {str(error).splitlines()[0]}") from error
    if not statements:
        raise GuardError("The SQL is empty.")
    for statement in statements:
        if isinstance(statement, exp.Pivot):
            raise GuardError("Write a SELECT with GROUP BY instead of PIVOT.")
        if not isinstance(statement, exp.Query):
            raise NotReadOnly("Only SELECT is allowed. Data can be read, never changed.")
    if len(statements) > 1:
        raise GuardError("Write exactly one SELECT.")
    tree = statements[0]
    if tree.find(exp.DML, exp.DDL, exp.Drop, exp.Command, exp.Into) is not None:
        raise NotReadOnly("Only SELECT is allowed. Data can be read, never changed.")
    if tree.find(exp.TableSample) is not None:
        raise GuardError("Samples are not allowed. Read every row.")
    if tree.find(exp.Values) is not None:
        raise GuardError("Read the data from the tables. Do not type it into the query.")
    tables = _check_tables(tree)
    _check_functions(tree)
    return Checked(tree.sql(dialect="duckdb", pretty=True, normalize_functions=False), tables, tree)


def _check_tables(tree: exp.Query) -> frozenset[str]:
    """Every table must be on the list or be a WITH part that was written earlier."""
    top = tree.args.get("with_")
    if any(node is not top for node in tree.find_all(exp.With)):
        raise GuardError("Put every WITH at the start of the query, not inside a subquery.")
    if top is not None and top.args.get("recursive"):
        raise GuardError("Recursive queries are not allowed.")

    used, earlier = set(), set()

    def read(node: exp.Expression, skip: exp.Expression | None = None) -> None:
        for table in node.find_all(exp.Table):
            if skip is not None and any(parent is skip for parent in _parents(table)):
                continue
            if not isinstance(table.this, exp.Identifier):
                raise GuardError("Table functions and files are not allowed. Use the listed tables")
            name = table.name.lower()
            if table.db or table.catalog:
                raise GuardError(f"Write {table.name} without a schema or database in front.")
            if name in earlier:
                continue
            if name == "clean_lfa1":
                raise GuardError("The clean supplier table is called clean_vendors.")
            if name not in ALLOWED:
                raise GuardError(f"There is no table {table.name}. Use only the listed tables.")
            used.add(ALLOWED[name])

    for part in top.expressions if top is not None else []:
        read(part)
        earlier.add(part.alias.lower())
    read(tree, skip=top)
    return frozenset(used)


def _parents(node: exp.Expression):
    while node is not None:
        yield node
        node = node.parent


def _check_functions(tree: exp.Query) -> None:
    for function in tree.find_all(exp.Func):
        unknown = isinstance(function, exp.Anonymous)
        name = function.name.lower() if unknown else ""
        if isinstance(function, CLOCKS) or name in CLOCK_NAMES:
            raise GuardError("Use as_of() for today. The data may be older than the clock.")
        if isinstance(function, NOT_ALLOWED) or (unknown and name not in PLAIN_FUNCTIONS):
            label = name or function.sql_name().lower()
            raise GuardError(f"The function {label} is not allowed here.")
