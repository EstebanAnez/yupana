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
        description="first: value in the first row. sum: total of the column. "
        "count: how many different values the column has"
    )
    # Set by checks.fit_to_rows, never by the model: the headline counts the rows of the result.
    # Private, so the schema the model fills stays the same.
    _rows: bool = PrivateAttr(default=False)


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
    text: str = Field(description="One sentence, at most 20 words, no numbers")


class Problem(Exception):
    """The plan failed a check. The message tells the LLM what to change."""


class UnknownMetric(Problem):
    pass


class NoRows(Problem):
    pass


def units(plan: Plan) -> dict[str, str]:
    return {column.name: column.unit for column in plan.columns}
