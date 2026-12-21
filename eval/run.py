"""Asks the analyst all 30 questions, with and without metrics.yaml, and grades the answers.

    uv run python -m eval.run           offline: reference plans, checks the path, not a model
    uv run python -m eval.run --live    the real model from .env: 60 to 180 API calls, costs money

A live run writes eval/results.md for the README.
"""

import argparse
import re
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
TOLERANCE = 0.005  # an amount rounded for reading, such as $49.2M, is still right
SHARE_TOLERANCE = 0.0005  # shares show one decimal: 96.5% is right for 0.9654, 96.9% is not


def load() -> dict:
    return yaml.safe_load(FILE.read_text(encoding="utf-8"))


# -------------------------------------------------------------------- grading


def grade(expected: dict | str, answer: agent.Answer) -> bool:
    """True when the answer holds what the engine says. The shapes are in eval/fill_expected.py."""
    if isinstance(expected, str):  # CLARIFY or REFUSE
        return answer.kind == expected.split()[0].lower()
    if answer.kind != "answer":
        return False
    rows = answer.rows
    if rows.empty or not any(expected.values()):  # on January 2 "this year" may still be empty
        return rows.empty and not any(expected.values())
    if "why" in expected and not _says_why(rows, expected["why"]):
        return False
    if "first" in expected:
        return bool(set(_texts(rows.iloc[0])) & {_text(name) for name in expected["first"]})
    if "ranking" in expected:
        return _has_ranking(rows, expected["ranking"])
    if "names" in expected:
        sets = [{_text(n) for n in expected[key]} for key in ("names", "codes") if key in expected]
        return any(set(_texts(rows[column])) in sets for column in rows)
    if "table" in expected:
        return any(
            _has_table(rows, {_text(name): value for name, value in expected[key].items()})
            for key in ("table", "codes")
            if key in expected
        )
    return _has_headlines(answer, expected.get("numbers", [])) or (
        "labelled" in expected and _has_labels(answer, expected["labelled"])
    )


def _text(value) -> str:
    return str(value).strip().casefold()


def _texts(values: pd.Series) -> list[str]:
    return [_text(value) for value in values.dropna()]


def _same(found, wanted: float) -> bool:
    if isinstance(found, (str, bool)) or pd.isna(found) or not hasattr(found, "__float__"):
        return False
    off = abs(float(found) - wanted)
    if float(wanted).is_integer() and abs(wanted) < 1000:
        return off < 1e-6  # a count has to be exact
    return off <= (SHARE_TOLERANCE if abs(wanted) < 1 else TOLERANCE * abs(wanted))


def _shown(answer: agent.Answer) -> list[tuple[str, object]]:
    """(label, value) of the headlines above the answer: the ones a user sees."""
    return [
        (headline.label, agent.headline_value(headline, answer.rows))
        for headline in answer.plan.headlines[:2]
        if headline.column in answer.rows
    ]


def _has_headlines(answer: agent.Answer, combinations: list[list[float]]) -> bool:
    """The numbers of one combination are the headlines, or for several of them, in one row."""
    headlines = [value for _, value in _shown(answer)]
    places = [headlines]
    return any(
        all(any(_same(value, number) for value in place) for number in numbers)
        for numbers in combinations
        for place in (places if len(numbers) == 1 else [*places, *answer.rows.values.tolist()])
    )


def _has_labels(answer: agent.Answer, wanted: dict[str, float]) -> bool:
    """Each number stands beside its own words: in a headline, a column header or its row."""
    labels = {column.name: column.label for column in answer.plan.columns}
    pairs = _shown(answer)
    for row in answer.rows.to_dict("records"):
        name = " ".join(value for value in row.values() if isinstance(value, str))
        pairs += [(f"{name} {column} {labels.get(column, '')}", v) for column, v in row.items()]
    pairs = [(label.casefold().replace("_", " "), value) for label, value in pairs]

    def beside(words: str) -> list:
        """Numbers whose label has these words and none of the other ones."""
        others = "|".join(other for other in wanted if other != words)
        return [
            value
            for label, value in pairs
            if re.search(rf"\b({words})\b", label) and not re.search(rf"\b({others})\b", label)
        ]

    return all(any(_same(v, number) for v in beside(words)) for words, number in wanted.items())


def _has_ranking(rows: pd.DataFrame, wanted: list[list[str]]) -> bool:
    """The rows start with these names or codes in this order. Three rows are enough."""
    if len(rows) < min(3, len(wanted)):
        return False
    pairs = zip(rows.head(len(wanted)).iterrows(), wanted, strict=False)
    return all(set(_texts(row)) & {_text(name) for name in names} for (_, row), names in pairs)


def _says_why(rows: pd.DataFrame, wanted: dict[str, list[str]]) -> bool:
    """The rows of every order name a missing part, its supplier or a reason."""
    lines = [" ".join(_texts(row)).replace("_", " ") for _, row in rows.iterrows()]
    return all(
        any(_text(word) in line for line in lines if _text(name) in line for word in words)
        for name, words in wanted.items()
    )


def _has_table(rows: pd.DataFrame, wanted: dict[str, float]) -> bool:
    """One column holds the names, another one the right number for each.

    A further name is fine when its number is zero: "no savings" is true for a buyer without any.
    """
    for key in rows:
        names = rows[key].map(_text)
        if not set(wanted) <= set(names) or names.duplicated().any():
            continue
        for column in rows.columns.drop(key):
            pairs = list(zip(names, rows[column], strict=True))
            if all(_same(v, wanted[n]) if n in wanted else pd.isna(v) or v == 0 for n, v in pairs):
                return True
    return False


# -------------------------------------------------------------------- running


def run(con, model: llm.LLM, questions: list[dict], with_definitions: bool, workers: int = 4):
    """One row per question: graded result, kind of answer, tries and seconds."""

    def one(question: dict) -> dict:
        start = time.perf_counter()
        try:
            answer = agent.answer(
                question["text"],
                con.cursor(),
                model,
                explain=False,
                with_definitions=with_definitions,
            )
            correct = grade(question["expected"], answer)
        except Exception as error:  # one broken answer must not lose the others, they cost money
            answer, correct = agent.Answer(question["text"], "failed", message=repr(error)), False
        return {
            "id": question["id"],
            "question": question["text"],
            "correct": correct,
            "kind": answer.kind,
            "tries": answer.attempts,
            "seconds": time.perf_counter() - start,
            "no_reply": answer.kind == "failed" and answer.plan is None,  # not the model's fault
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
        raise SystemExit(
            f"The expected answers belong to {document.get('as_of')}, the data to {as_of}. Run "
            f"uv run python -m data.gen --as-of {document.get('as_of')}, or calculate new expected "
            "answers with uv run python -m eval.fill_expected"
        )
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
        for row in rows[rows["no_reply"]].itertuples():
            print(f"  {row.id} got no reply: {row.problem}")
    if any(rows["no_reply"].any() for rows in results.values()):
        print("Not saved: some questions got no reply, so the accuracy says nothing. Run it again.")
    elif live:
        RESULTS.write_text(text, encoding="utf-8", newline="\n")
        print(f"Saved {RESULTS}")
    else:
        print("Offline run: it checks the path from plan to grade and says nothing about a model.")
        print("Without metrics.yaml the reference plans have to fail: their tables are not there.")


if __name__ == "__main__":
    main()
