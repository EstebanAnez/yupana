"""Checks that every number in a text written by the LLM is a number the engine produced.

Two kinds of numbers are allowed. `values` are results: they may appear as money, as a percentage
or plain. `plain` are counts, dates, part numbers and numbers from the question: they may appear
only without a unit. So a start date of Dec 28 never supports "28% of orders", and a question about
"$900M" never supports an answer of $900M.
"""

import re
from collections.abc import Iterable

import pandas as pd

SCALES = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "billion": 1e9}
PERCENT = {"%", "percent"}
WORDS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty"
).split()
NUMBER = re.compile(
    r"(?<![\w.])(\$\s?)?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?:\s?(%|percent\b|thousand\b|million\b|billion\b|[KMBkmb]\b))?"
)
WORD = re.compile(rf"\b({'|'.join(w for w in WORDS if w != 'one')})\b", re.IGNORECASE)
COMPARISON = re.compile(r"\b(half|halved|doubled|twice|tripled|triple)\b", re.IGNORECASE)


def digits(text: str) -> set[float]:
    """Every number inside a text, also those glued to letters ("M8x25" gives 8 and 25)."""
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def allowed_from(frame: pd.DataFrame) -> tuple[set[float], set[float]]:
    """(values, plain) a text about this table may use, with how often each entry occurs."""
    values, plain = set(), {float(len(frame))}
    for name in frame:
        column = frame[name].dropna()
        plain |= {float(column.nunique()), *map(float, column.value_counts())}
        if pd.api.types.is_bool_dtype(column) or column.empty:
            continue
        if hasattr(column.iloc[0], "year"):
            for day in column:
                plain |= {float(day.year), float(day.month), float(day.day)}
        elif pd.api.types.is_numeric_dtype(column):
            values |= set(map(float, column))
        else:
            for cell in column.astype(str):
                found, rest = from_text(cell)
                values |= found
                plain |= rest
    return values, plain


def from_text(text: str) -> tuple[set[float], set[float]]:
    """(values, plain) from a text the engine wrote, such as "on time 95% to 70%, 2 orders"."""
    values = {_number(m) for m in NUMBER.finditer(text) if m[1] or m[3]}
    return values, digits(text)


def _number(match: re.Match) -> float:
    unit = (match[3] or "").lower()
    number = float(match[2].replace(",", "")) * SCALES.get(unit, 1.0)
    return number / 100 if unit in PERCENT else number


def unsupported(text: str, values: Iterable[float] = (), plain: Iterable[float] = ()) -> list[str]:
    """Numbers in the text that match nothing allowed, as written.

    A number matches when the allowed value rounds to it: "$11.9M" matches 11,868,000 and "70%"
    matches 0.6957. The sign is ignored, because words carry it ("fell by 25%").
    """
    values = [abs(value) for value in values]
    anything = values + [abs(value) for value in plain]
    wrong = []
    for match in NUMBER.finditer(text):
        unit = (match[3] or "").lower()
        scale = 0.01 if unit in PERCENT else SCALES.get(unit, 1.0)
        slack = 0.5 * 10 ** -len(match[2].partition(".")[2]) * scale * (1 + 1e-9)
        candidates = values if match[1] or unit else anything
        if not any(abs(_number(match) - value) <= slack for value in candidates):
            wrong.append(match[0].strip())
    for match in WORD.finditer(text):
        if float(WORDS.index(match[1].lower())) not in anything:
            wrong.append(match[1])
    return wrong + [match[1] for match in COMPARISON.finditer(text)]
