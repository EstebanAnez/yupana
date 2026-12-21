"""Asks the analyst all questions, with and without metrics.yaml, and grades the answers.

    uv run python -m eval.run                        offline: checks the path, not a model
    uv run python -m eval.run --live                 the real model from .env: costs money
    uv run python -m eval.run --live --only q07 q11  asks these again, after a fix in the analyst
    uv run python -m eval.run --live --holdout       the 10 held out questions, only once

A live run keeps every answer in eval/results.json and writes eval/results.md. Asking again never
replaces the first result: both are shown. A question written after the first run stands apart.
"""

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import yaml

from ai import agent, llm
from engine import db
from engine.config import definitions
from eval import reference
from eval.fill_expected import FILE, HOLDOUT

RESULTS = Path(__file__).parent / "results.json"
HOLDOUT_RESULTS = RESULTS.with_name("holdout_results.json")
WITH, WITHOUT = "With metrics.yaml", "SAP tables only"
# USD per million tokens: new input, cached input, output. From the providers' price pages.
PRICES = {"gpt-5.4-mini": (0.75, 0.075, 4.50)}
TOLERANCE = 0.005  # an amount rounded for reading, such as $49.2M, is still right
SHARE_TOLERANCE = 0.0005  # shares show one decimal: 96.5% is right for 0.9654, 96.9% is not


def load(file: Path = FILE) -> dict:
    return yaml.safe_load(file.read_text(encoding="utf-8"))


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
    if "reasons" in expected and not _has_reasons(rows, expected["reasons"]):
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
    """Each number stands beside its own words: in a headline, a column header or its row.

    A headline with these words and another number is wrong, even if the table is right.
    """
    labels = {column.name: column.label for column in answer.plan.columns}
    pairs = []
    for row in answer.rows.to_dict("records"):
        name = " ".join(value for value in row.values() if isinstance(value, str))
        pairs += [(f"{name} {column} {labels.get(column, '')}", v) for column, v in row.items()]

    def beside(words: str, pairs: list) -> list:
        """Numbers whose label has these words and none of the other ones."""
        others = "|".join(other for other in wanted if other != words)
        return [
            value
            for label, value in pairs
            for label in [label.casefold().replace("_", " ")]
            if re.search(rf"\b({words})\b", label) and not re.search(rf"\b({others})\b", label)
        ]

    return all(
        any(_same(value, number) for value in beside(words, _shown(answer) + pairs))
        and all(_same(value, number) for value in beside(words, _shown(answer)))
        for words, number in wanted.items()
    )


def _has_ranking(rows: pd.DataFrame, wanted: list[list[str]]) -> bool:
    """The rows start with these names or codes in this order. Three rows are enough."""
    if len(rows) < min(3, len(wanted)):
        return False
    pairs = zip(rows.head(len(wanted)).iterrows(), wanted, strict=False)
    return all(set(_texts(row)) & {_text(name) for name in names} for (_, row), names in pairs)


def _has_reasons(rows: pd.DataFrame, wanted: dict[str, list[str]]) -> bool:
    """The rows of every order name all of its reasons and no other one."""
    known = definitions()["metrics"]["production_order_risk"]["reasons"]
    lines = [" ".join(_texts(row)).replace("_", " ") for _, row in rows.iterrows()]
    return all(
        {
            reason
            for reason in known
            if any(_text(name) in line and reason.replace("_", " ") in line for line in lines)
        }
        == set(reasons)
        for name, reasons in wanted.items()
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
    """One row per question: the graded result and enough of the answer to see what went wrong."""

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
            "seconds": round(time.perf_counter() - start, 1),
            "no_reply": answer.kind == "failed" and answer.plan is None,  # not the model's fault
            "problem": answer.message if answer.kind == "failed" else "",
            "sent_back": answer.problems,
            "message": answer.message,
            "headlines": answer.headlines,
            "sql": answer.sql or (answer.plan.sql if answer.plan else ""),
            "rows": answer.rows.head(20).astype(str).to_dict("records"),
        }

    with ThreadPoolExecutor(workers) as pool:
        return pd.DataFrame(pool.map(one, questions))


def run_live(con, model: llm.LLM, questions: list[dict], with_definitions: bool) -> pd.DataFrame:
    """Like run, but a question that got no reply, such as from a busy provider, is asked again."""
    rows = run(con, model, questions, with_definitions)
    for _ in range(2):
        missing = set(rows.loc[rows["no_reply"], "id"])
        if not missing or len(missing) == len(rows):  # all of them: a wrong key or model name
            break
        time.sleep(30)
        again = run(con, model, [q for q in questions if q["id"] in missing], with_definitions, 1)
        rows = pd.concat([rows[~rows["id"].isin(missing)], again]).sort_values("id")
    return rows.reset_index(drop=True)


def cost(usage: list[llm.Tokens]) -> dict:
    """Tokens of all calls and what they cost at list prices, or None for an unknown model."""
    total = {"calls": len(usage), "new": 0, "cached": 0, "output": 0, "usd": 0.0}
    for used in usage:
        total["new"] += used.new
        total["cached"] += used.cached
        total["output"] += used.output
        # A reply names the dated version of a model: gpt-5.4-mini-2026-03-17.
        name = re.sub(r"-20\d\d-?\d\d-?\d\d$", "", used.model)
        if name not in PRICES:
            total["usd"] = None
        elif total["usd"] is not None:
            amounts = zip((used.new, used.cached, used.output), PRICES[name], strict=True)
            total["usd"] += sum(tokens * price / 1e6 for tokens, price in amounts)
    return total


def report(saved: dict) -> str:
    """The results as Markdown, from what a run saved."""
    runs, again = saved["runs"], saved.get("again", {})
    count = len(next(iter(runs.values())))
    lines = [
        f"{count} questions, data as of {saved['as_of']}, model {saved['model']}.",
        "",
        "| Analyst | Correct | Accuracy | Average tries | Median seconds | Cost |",
        "|---|---|---|---|---|---|",
    ]

    def line(name: str, rows: pd.DataFrame, spent: dict | None) -> str:
        price = f"${spent['usd']:.2f}" if spent and spent["usd"] is not None else "–"
        return (
            f"| {name} | {rows['correct'].sum()} of {len(rows)} | {rows['correct'].mean():.0%} "
            f"| {rows['tries'].mean():.1f} | {rows['seconds'].median():.1f} | {price} |"
        )

    marks = {}
    for name, rows in runs.items():
        lines.append(line(name, pd.DataFrame(rows), saved["cost"].get(name)))
        marks[name] = {row["id"]: "✓" if row["correct"] else "✗" for row in rows}
    if again:
        fixed = pd.DataFrame([again.get(row["id"], row) for row in runs[WITH]])
        title = f"{WITH}, after fixes ({len(again)} questions asked again)"
        lines.append(line(title, fixed, saved["cost"].get("again")))
        for key, row in again.items():
            marks[WITH][key] += ", then " + ("✓" if row["correct"] else "✗")
    lines += ["", f"| | Question | {' | '.join(runs)} |", f"|---|---|{'---|' * len(runs)}"]
    for row in next(iter(runs.values())):
        cells = " | ".join(marks[name][row["id"]] for name in runs)
        lines.append(f"| {row['id']} | {row['question']} | {cells} |")
    if again:
        lines += [
            "",
            "The fixes came from these questions, and only the failed ones were asked again.",
        ]
    for key, row in saved.get("added", {}).items():
        mark = "✓" if row["correct"] else "✗"
        lines += ["", f"Added after the first run, {WITH}: {key} {row['question']} {mark}"]
    lines += [f"\n{r['id']}: {r['note']}" for rows in runs.values() for r in rows if r.get("note")]
    return "\n".join(lines) + "\n"


def _live(con, questions: list[dict], as_of, only: list[str], arms: tuple[str, ...]) -> dict:
    try:
        model = llm.from_env()
    except llm.NoKey as error:
        raise SystemExit(str(error)) from error
    if only:
        saved = json.loads(RESULTS.read_text(encoding="utf-8"))
        asked_first = {row["id"] for row in saved["runs"][WITH]}
        for part, ids in ("again", asked_first & set(only)), ("added", set(only) - asked_first):
            chosen = [q for q in questions if q["id"] in ids]
            if not chosen:
                continue
            start = len(model.usage)
            rows = run_live(con, model, chosen, True).to_dict("records")
            saved[part] = saved.get(part, {}) | {row["id"]: row for row in rows}
            before, spent = saved["cost"].get(part), cost(model.usage[start:])
            if before:
                spent = {
                    k: None if None in (v, before[k]) else v + before[k] for k, v in spent.items()
                }
            saved["cost"][part] = spent
        return saved
    saved = {"model": model.models["fast"], "as_of": str(as_of), "runs": {}, "cost": {}}
    for name in arms:
        first = len(model.usage)
        saved["runs"][name] = run_live(con, model, questions, name == WITH).to_dict("records")
        saved["cost"][name] = cost(model.usage[first:])
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--live", action="store_true", help="use the real model (costs money)")
    parser.add_argument("--only", nargs="+", default=[], metavar="ID", help="ask these again")
    parser.add_argument("--holdout", action="store_true", help="the held out questions, once")
    options = parser.parse_args()
    if options.holdout and options.only:
        raise SystemExit("Held out questions are never asked again.")
    if options.holdout and options.live and HOLDOUT_RESULTS.exists():
        raise SystemExit(f"The held out questions were asked already: {HOLDOUT_RESULTS}")
    arms = (WITH,) if options.holdout else (WITH, WITHOUT)
    results = HOLDOUT_RESULTS if options.holdout else RESULTS
    document, con = load(HOLDOUT if options.holdout else FILE), db.connect()
    as_of = con.execute("SELECT as_of()").fetchall()[0][0]
    if document.get("as_of") != as_of:
        raise SystemExit(
            f"The expected answers belong to {document.get('as_of')}, the data to {as_of}. Run "
            f"uv run python -m data.gen --as-of {document.get('as_of')}, or calculate new expected "
            "answers with uv run python -m eval.fill_expected"
        )
    questions = document["questions"]
    if options.live:
        saved = _live(con, questions, as_of, options.only, arms)
    else:
        model = reference.fake_llm(questions)
        saved = {"model": "none, reference plans", "as_of": str(as_of), "cost": {}, "runs": {
            name: run(con, model, questions, name == WITH).to_dict("records")
            for name in arms
        }}  # fmt: skip
    text = report(saved)
    sys.stdout.reconfigure(encoding="utf-8")  # Windows cannot print ✓ into a file otherwise
    print(text)
    asked = {**saved["runs"], "Asked again": list(saved.get("again", {}).values())}
    asked["Added later"] = list(saved.get("added", {}).values())
    for title, rows in asked.items():
        wrong = [f"{row['id']} {row['kind']}" for row in rows if not row["correct"]]
        print(f"{title}, not correct: {', '.join(wrong) or 'none'}")
        for row in rows:
            if row["no_reply"]:
                print(f"  {row['id']} got no reply: {row['problem']}")
    if not options.live:
        print("Offline run: it checks the path from plan to grade and says nothing about a model.")
        if WITHOUT in arms:
            print("Without metrics.yaml the reference plans have to fail: no tables for them.")
    elif any(row["no_reply"] for rows in asked.values() for row in rows):
        spare = results.with_suffix(".incomplete.json")
        spare.write_text(json.dumps(saved, indent=1, default=str), encoding="utf-8")
        print(f"Some questions got no reply, so this is no result. The answers are in {spare}")
    else:
        kept = json.dumps(saved, indent=1, ensure_ascii=False, default=str)
        results.write_text(kept + "\n", encoding="utf-8", newline="\n")
        results.with_suffix(".md").write_text(text, encoding="utf-8", newline="\n")
        print(f"Saved {results} and its .md file. Cost: {saved['cost']}")


if __name__ == "__main__":
    main()
