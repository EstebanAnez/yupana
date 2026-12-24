"""What the LLM sends back for a question, and the problems a plan can have."""

from typing import Literal

from pydantic import BaseModel, Field, PrivateAttr

Unit = Literal[
    "usd", "price", "percent", "days", "ppm", "points", "count", "number", "date", "text"
]  # fmt: skip


class Column(BaseModel):
    name: str = Field(description="Column name exactly as the SQL returns it")
    label: str = Field(description="Plain English header, such as 'Spend, 12 months'")
    unit: Unit = Field(description="percent means the SQL returns a share, 0.25 for 25 percent")


class Headline(BaseModel):
    label: str = Field(description="What the number is, two to five words, without any number")
    column: str = Field(description="The result column it comes from")
    how: Literal["first", "sum", "count"] = Field(
        description="first: value in the first row, so sort the rows by what is ranked. sum: "
        "total of the column. count: how many of the things a key column names, such as LIFNR "
        "or AUFNR (each counted once); for a yes or no column, how many are yes"
    )
    # Set by checks.fit_to_rows, never by the model: for a count of a yes or no column, the key
    # column whose different values among the yes rows are counted (one supplier over 3 months
    # is 1). Private, so the schema the model fills stays the same.
    _key: str = PrivateAttr(default="")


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
    # Set by the checks, never by the model: headlines the rows cannot support, with the reason,
    # and what one row of the result is ("part"), for the sentence when no headline is left.
    _dropped: list[dict] = PrivateAttr(default_factory=list)
    _rows_are: str = PrivateAttr(default="")
    # Set by Python after the query runs, never by the model. Percent columns that are a change
    # between two rates, shown in percentage points (checks.point_changes), and for a count of
    # supplier codes that holds a supplier entered twice: how many suppliers, and "twice" or "more
    # than once" when every counted code is such a record (agent.suppliers_counted).
    _points: set[str] = PrivateAttr(default_factory=set)
    # Set by Python too: columns that are a 0 to 100 score as data/metrics.yaml defines one, so
    # they read "74.6 of 100" (checks.out_of_100).
    _out_of_100: set[str] = PrivateAttr(default_factory=set)
    _suppliers: dict[str, tuple[int, str]] = PrivateAttr(default_factory=dict)


class Explanation(BaseModel):
    text: str = Field(description="One sentence, at most 20 words, no numbers")


class Problem(Exception):
    """The plan failed a check. The message tells the LLM what to change."""


class UnknownMetric(Problem):
    pass


class NoRows(Problem):
    pass


def units(plan: Plan) -> dict[str, str]:
    return {column.name: column.unit for column in plan.columns}
