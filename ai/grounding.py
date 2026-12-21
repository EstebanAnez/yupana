"""Checks that every number in a text written by the LLM is a number the engine produced."""

import re
from collections.abc import Iterable

import pandas as pd

SCALES = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "billion": 1e9}
PERCENT = {"%", "percent"}
WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
NUMBER = re.compile(
    r"(?<![\w.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?:\s?(%|percent\b|thousand\b|million\b|billion\b|[KMBkmb]\b))?"
)
WORD = re.compile(rf"\b({'|'.join(WORDS[2:])})\b", re.IGNORECASE)  # "one" is mostly not a number


def digits(text: str) -> set[float]:
    """Every number inside a text, also those glued to letters ("M8x25" gives 8 and 25)."""
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def allowed_from(frame: pd.DataFrame) -> set[float]:
    """The numbers a text about this table may use: its values, and how often a value occurs."""
    allowed = {float(len(frame))}
    for name in frame:
        column = frame[name].dropna()
        allowed |= {float(column.nunique()), *map(float, column.value_counts())}
        if pd.api.types.is_bool_dtype(column):
            continue
        if pd.api.types.is_datetime64_any_dtype(column) or (
            len(column) and hasattr(column.iloc[0], "year")
        ):
            for value in column:
                allowed |= {float(value.year), float(value.month), float(value.day)}
        elif pd.api.types.is_numeric_dtype(column):
            allowed |= set(map(float, column))
        else:
            for value in column.astype(str):
                allowed |= digits(value)
    return allowed


def unsupported(text: str, allowed: Iterable[float]) -> list[str]:
    """Numbers in the text that match nothing allowed, as written.

    A number matches when the allowed value rounds to it: "$11.9M" matches 11,868,000 and "70%"
    matches 0.6957. The sign is ignored, because words carry it ("fell by 25%").
    """
    values = [abs(value) for value in allowed]
    wrong = []
    for match in NUMBER.finditer(text):
        written, unit = match[1], (match[2] or "").lower()
        decimals = len(written.partition(".")[2])
        scale = SCALES.get(unit, 1.0)
        number = float(written.replace(",", "")) * scale
        slack = 0.5 * 10**-decimals * scale * (1 + 1e-9)
        candidates = values + [100 * value for value in values] if unit in PERCENT else values
        if not any(abs(number - value) <= slack for value in candidates):
            wrong.append(match[0].strip())
    for match in WORD.finditer(text):
        if float(WORDS.index(match[1].lower())) not in values:
            wrong.append(match[1])
    return wrong
