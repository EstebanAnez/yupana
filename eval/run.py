"""Asks the analyst all 30 questions, with and without metrics.yaml, and grades the answers.

    uv run python -m eval.run           offline: reference plans, checks the path, not a model
    uv run python -m eval.run --live    the real model from .env: 60 to 180 API calls, costs money

A live run writes eval/results.md for the README.
"""

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import yaml

from ai import agent, llm
from engine import db
from eval import reference
from eval.fill_expected import FILE

RESULTS = Path(__file__).parent / "results.md"
TOLERANCE = 0.005  # an answer rounded for reading is still right


def load() -> dict:
    return yaml.safe_load(FILE.read_text(encoding="utf-8"))


# -------------------------------------------------------------------- grading


def grade(expected: dict | str, answer: agent.Answer) -> bool:
    """True when the answer holds exactly what the engine says."""
    if isinstance(expected, str):  # CLARIFY or REFUSE
        return answer.kind == expected.split()[0].lower()
    if answer.kind != "answer":
        return False
    rows = answer.rows
    if rows.empty or not any(expected.values()):  # on January 2 "this year" may still be empty
        return rows.empty and not any(expected.values())
    if "first" in expected:
        return bool(set(_texts(rows.iloc[0])) & {_text(name) for name in expected["first"]})
    if "names" in expected:
        sets = [{_text(n) for n in expected[key]} for key in ("names", "codes") if key in expected]
        return any(set(_texts(rows[column])) in sets for column in rows)
    if "numbers" in expected:
        return any(_has_numbers(answer, numbers) for numbers in expected["numbers"])
    return any(
        _has_table(rows, {_text(name): value for name, value in expected[key].items()})
        for key in ("table", "codes")
        if key in expected
    )


def _text(value) -> str:
    return str(value).strip().casefold()


def _texts(values: pd.Series) -> list[str]:
    return [_text(value) for value in values.dropna()]


def _same(found, wanted: float) -> bool:
    """Equal, also when a share is written as a percentage."""
    if isinstance(found, (str, bool)) or pd.isna(found) or not hasattr(found, "__float__"):
        return False
    if float(wanted).is_integer() and abs(wanted) < 1000:
        return abs(float(found) - wanted) < 1e-6  # a count has to be exact
    return any(
        abs(float(found) - scale * wanted) <= TOLERANCE * abs(scale * wanted) for scale in (1, 100)
    )


def _has_numbers(answer: agent.Answer, numbers: list[float]) -> bool:
    """One number must be the headline or in the first row. Several may be anywhere in the rows."""
    rows = answer.rows
    if len(numbers) == 1:
        found = [*rows.iloc[0], *(agent.headline_value(h, rows) for h in answer.plan.headlines)]
    else:
        found = [value for column in rows for value in rows[column]]
    return all(any(_same(value, number) for value in found) for number in numbers)


def _has_table(rows: pd.DataFrame, wanted: dict[str, float]) -> bool:
    """Some column holds exactly the names, and another one the right number for each."""
    for key in rows:
        names = rows[key].map(_text)
        if set(names) != set(wanted) or names.duplicated().any():
            continue
        for column in rows.columns.drop(key):
            if all(_same(v, wanted[n]) for n, v in zip(names, rows[column], strict=True)):
                return True
    return False


# -------------------------------------------------------------------- running


def run(con, model: llm.LLM, questions: list[dict], with_definitions: bool, workers: int = 4):
    """One row per question: graded result, kind of answer, tries and seconds."""

    def one(question: dict) -> dict:
        start = time.perf_counter()
        answer = agent.answer(
            question["text"], con.cursor(), model, explain=False, with_definitions=with_definitions
        )
        return {
            "id": question["id"],
            "question": question["text"],
            "correct": grade(question["expected"], answer),
            "kind": answer.kind,
            "tries": answer.attempts,
            "seconds": time.perf_counter() - start,
            "problem": answer.message if answer.kind == "failed" else "",
        }

    with ThreadPoolExecutor(workers) as pool:
        return pd.DataFrame(pool.map(one, questions))


def report(results: dict[str, pd.DataFrame], model: str, as_of) -> str:
    """The table for the README."""
    lines = [
        f"30 questions, data as of {as_of}, model {model}.",
        "",
        "| Analyst | Correct | Accuracy | Average tries | Median seconds |",
        "|---|---|---|---|---|",
    ]
    for name, rows in results.items():
        lines.append(
            f"| {name} | {rows['correct'].sum()} of {len(rows)} | {rows['correct'].mean():.0%} "
            f"| {rows['tries'].mean():.1f} | {rows['seconds'].median():.1f} |"
        )
    lines += ["", f"| Question | {' | '.join(results)} |", f"|---|{'---|' * len(results)}"]
    for index, question in enumerate(next(iter(results.values()))["question"]):
        marks = " | ".join("✓" if r["correct"].iloc[index] else "✗" for r in results.values())
        lines.append(f"| {question} | {marks} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--live", action="store_true", help="use the real model (costs money)")
    live = parser.parse_args().live
    document, con = load(), db.connect()
    as_of = con.execute("SELECT as_of()").fetchall()[0][0]
    if document.get("as_of") != as_of:
        raise SystemExit("The data has another date. Run: uv run python -m eval.fill_expected")
    questions = document["questions"]
    if live:
        try:
            model = llm.from_env()
        except llm.NoKey as error:
            raise SystemExit(str(error)) from error
        name = model.models["fast"]
    else:
        model, name = reference.fake_llm(questions), "none, reference plans"
    results = {
        "With metrics.yaml": run(con, model, questions, True),
        "SAP tables only": run(con, model, questions, False),
    }
    text = report(results, name, as_of)
    sys.stdout.reconfigure(encoding="utf-8")  # Windows cannot print ✓ into a file otherwise
    print(text)
    for title, rows in results.items():
        wrong = rows[~rows["correct"]]
        print(f"{title}, not correct: {', '.join(wrong['id'] + ' ' + wrong['kind']) or 'none'}")
    if live:
        RESULTS.write_text(text, encoding="utf-8", newline="\n")
        print(f"Saved {RESULTS}")
    else:
        print("Offline run: it checks the path from plan to grade and says nothing about a model.")
        print("Without metrics.yaml the reference plans have to fail: their tables are not there.")


if __name__ == "__main__":
    main()
