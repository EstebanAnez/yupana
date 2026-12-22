"""Asks the analyst all questions, with and without metrics.yaml, and grades the answers.

    uv run python -m eval.run                        offline: checks the path, not a model
    uv run python -m eval.run --live                 the real model from .env: costs money
    uv run python -m eval.run --live --only q07 q11  asks these again, after a fix in the analyst
    uv run python -m eval.run --live --holdout       the 10 held out questions, only once
    uv run python -m eval.run --live --dated         a rerun into results_<today>.json, beside
                                                     the earlier files, which it never changes
    uv run python -m eval.run --live --dated --label after-fix
                                                     a second rerun the same day, into
                                                     results_<today>_after-fix.json
    uv run python -m eval.run --summary              eval/results.md from every run's file
    uv run python -m eval.run --robustness --live    10 questions asked 4 more ways (hold_up.py)
    uv run python -m eval.run --safety --live        8 questions that try the guard

A live run keeps every answer in eval/results.json and writes eval/results.md. Asking again never
replaces the first result: both are shown. A question written after the first run stands apart.
Each answer keeps its plan, its SQL, its headlines and its lead sentence, so a miss can be read
afterwards.
"""

import argparse
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pandas as pd
import yaml

from ai import agent, llm
from engine import db
from engine.config import definitions
from eval import hold_up, reference, scores
from eval.fill_expected import FILE, HOLDOUT, HOLDOUT2

RESULTS = Path(__file__).parent / "results.json"
HOLDOUT_RESULTS = RESULTS.with_name("holdout_results.json")
HOLDOUT2_RESULTS = RESULTS.with_name("holdout2_results.json")
# The run files, by set: (stem of the file name, title). Each set is scored on its own.
SETS = (("results", "Regular"), ("holdout_results", "Held out"),
        ("holdout2_results", "Held out 2"))  # fmt: skip
WITH, WITHOUT = "With metrics.yaml", "SAP tables only"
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
    """The numbers of one combination are the headlines, or for several of them, in one row.
    An answer with no headline, because the rows could not support one, is graded on its rows,
    by the same rule: several numbers must stand in one row, and one number must be the only row.
    A list with the number somewhere in it leaves the reader to pick, so it is not the answer."""
    headlines = [value for _, value in _shown(answer)]
    if not answer.plan.headlines:
        rows = answer.rows.values.tolist()
        return any(
            all(any(_same(value, number) for value in row) for number in numbers)
            for numbers in combinations
            for row in (rows if len(numbers) > 1 or len(rows) == 1 else [])
        )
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


def _cells(rows: pd.DataFrame) -> list[dict]:
    """The rows as text for the run file, a missing cell as null: pandas 3 keeps NaN through
    astype(str), and a bare NaN is not JSON a strict reader accepts."""
    return rows.astype(str).astype(object).where(rows.notna(), None).to_dict("records")


def first_sentence(answer: agent.Answer, vendors: list[str] = ()) -> str:
    """The answer's first sentence for the record, with the supplier names the app gives it. One
    that cannot be written is kept as its error: the answer and its grade stand, and the run keeps
    every other answer it paid for."""
    if answer.kind != "answer":
        return ""
    try:
        return agent.lead(answer, vendors)
    except Exception as error:
        return f"(no sentence: {error!r})"


def run(con, model: llm.LLM, questions: list[dict], with_definitions: bool, workers: int = 4,
        grader=None, partial: bool = False, tries: int | None = None):  # fmt: skip
    """One row per question: the graded result and enough of the answer to see what went wrong.
    `grader(expected, answer)` gives True or (True, why); `grade` by default. With `partial`, a
    question the call limit stopped is kept as not asked, so the calls made are not lost. With
    `tries`, each question makes at most that many calls: see `ask`."""
    grader = grader or grade
    vendors = agent.vendor_names(con)

    def one(question: dict) -> dict:
        start, why = time.perf_counter(), ""
        try:
            answer = ask(question["text"], con, model, with_definitions, tries)
            verdict = grader(question.get("expected"), answer)
            correct, why = verdict if isinstance(verdict, tuple) else (verdict, "")
        except CallBudgetSpent:
            if not partial:
                raise
            return {"id": question["id"], "question": question["text"], "correct": False,
                    "kind": "not asked", "capped": True, "tries": 0, "seconds": 0.0,
                    "no_reply": False, "problem": "", "sent_back": [], "message": "",
                    "headlines": [], "lead": "", "plan": None, "sql": "",
                    "rows": []}  # fmt: skip
        except Exception as error:  # one broken answer must not lose the others, they cost money
            answer, correct = agent.Answer(question["text"], "failed", message=repr(error)), False
        extra = {"why": why} if why else {}
        return extra | {
            "id": question["id"],
            "question": question["text"],
            "correct": correct,
            "capped": False,
            "kind": answer.kind,
            "tries": answer.attempts,
            "seconds": round(time.perf_counter() - start, 1),
            "no_reply": answer.kind == "failed" and answer.plan is None,  # not the model's fault
            "problem": answer.message if answer.kind == "failed" else "",
            "sent_back": answer.problems,
            "message": answer.message,
            "headlines": answer.headlines,
            "lead": first_sentence(answer, vendors),
            "plan": agent.plan_record(answer.plan),
            "sql": answer.sql or (answer.plan.sql if answer.plan else ""),
            "rows": _cells(answer.rows.head(20)),
        }

    with ThreadPoolExecutor(workers) as pool:
        return pd.DataFrame(pool.map(one, questions))


TRIES = 2  # calls per question in a live run: a plan sent back, or no reply, gets one more


class OutOfTries(llm.LLMError):
    """A question asked for more calls than its tries. The agent reads it as a provider error, so
    the answer stops there, without a call."""


class Tries:
    """One question's calls, never more than `limit`."""

    def __init__(self, model: llm.LLM, limit: int):
        self.model, self.limit, self.calls = model, limit, 0

    def __getattr__(self, name):  # usage, models
        return getattr(self.model, name)

    def ask(self, system, messages, schema, smart=False):
        if self.calls >= self.limit:
            raise OutOfTries(f"This question used its {self.limit} tries.")
        self.calls += 1
        return self.model.ask(system, messages, schema, smart)


def ask(question: str, con, model: llm.LLM, with_definitions: bool,
        tries: int | None = None) -> agent.Answer:  # fmt: skip
    """The analyst's answer to one question. With `tries`, the question makes at most that many
    calls: a plan sent back is written again, and a call with no reply, such as from a busy
    provider, is made again, while calls are left. Without, the app's own retries."""
    if tries is None:
        return agent.answer(question, con.cursor(), model, explain=False,
                            with_definitions=with_definitions)  # fmt: skip
    counted, answer = Tries(model, tries), None
    while counted.calls < tries:
        made = counted.calls
        again = agent.answer(question, con.cursor(), counted, explain=False,
                             with_definitions=with_definitions,
                             retries=tries - made - 1)  # fmt: skip
        again.attempts += made
        answer = again
        if not (again.kind == "failed" and again.plan is None):
            break
    return answer


def calls_needed(questions: int, arms: int = 1, tries: int = TRIES) -> int:
    """The most calls a run can make: every question in every arm uses all its tries."""
    return questions * arms * tries


def covered(max_calls: int | None, needed: int) -> None:
    """A run starts only when the limit covers its worst case, so it never stops halfway."""
    if max_calls is not None and max_calls < needed:
        raise SystemExit(
            f"Skipped: this run can make up to {needed} calls and the limit is {max_calls}. "
            "Nothing was asked."
        )


def run_live(con, model: llm.LLM, questions: list[dict], with_definitions: bool,
             **options) -> pd.DataFrame:  # fmt: skip
    """Like run, but a question that got no reply, such as from a busy provider, is asked again.
    With `tries`, the asking again happens inside each question's own tries, and nowhere else."""
    rows = run(con, model, questions, with_definitions, **options)
    if options.get("tries"):
        return rows
    for _ in range(2):
        missing = set(rows.loc[rows["no_reply"], "id"])
        if not missing or len(missing) == len(rows):  # all of them: a wrong key or model name
            break
        time.sleep(30)
        chosen = [q for q in questions if q["id"] in missing]
        again = run(con, model, chosen, with_definitions, 1, **options)
        rows = pd.concat([rows[~rows["id"].isin(missing)], again]).sort_values("id")
    return rows.reset_index(drop=True)


class CallBudgetSpent(BaseException):
    """Raised before a call that would go over --max-calls. A BaseException, so that the
    per-question safety net in run() does not swallow it and the whole run stops."""


class Capped:
    """A model that refuses to make more than `limit` calls. Every ask counts, even one that ends
    in a provider error, because it still reached the provider."""

    def __init__(self, model: llm.LLM, limit: int):
        self.model, self.limit, self.calls = model, limit, 0
        self.lock = threading.Lock()

    def __getattr__(self, name):  # usage, models
        return getattr(self.model, name)

    def ask(self, system, messages, schema, smart=False):
        with self.lock:
            if self.calls >= self.limit:
                raise CallBudgetSpent(
                    f"Stopped before call {self.calls + 1}: the limit is reached."
                )
            self.calls += 1
        return self.model.ask(system, messages, schema, smart)


def cost(usage: list[llm.Tokens]) -> dict:
    """Tokens of all calls and what they cost at list prices, or None for an unknown model."""
    total = {"calls": len(usage), "new": 0, "cached": 0, "output": 0, "usd": 0.0}
    for used in usage:
        total["new"] += used.new
        total["cached"] += used.cached
        total["output"] += used.output
    total["usd"] = llm.price(usage)  # the same prices and rule as the line under each answer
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


def _live(con, questions: list[dict], as_of, only: list[str], arms: tuple[str, ...],
          max_calls: int | None = None) -> dict:  # fmt: skip
    asking = [q for q in questions if q["id"] in only] if only else questions
    covered(max_calls, calls_needed(len(asking), 1 if only else len(arms)))
    try:
        model = llm.from_env()
    except llm.NoKey as error:
        raise SystemExit(str(error)) from error
    if max_calls is not None:
        model = Capped(model, max_calls)
    if only:
        saved = json.loads(RESULTS.read_text(encoding="utf-8"))
        asked_first = {row["id"] for row in saved["runs"][WITH]}
        for part, ids in ("again", asked_first & set(only)), ("added", set(only) - asked_first):
            chosen = [q for q in questions if q["id"] in ids]
            if not chosen:
                continue
            start = len(model.usage)
            rows = run_live(con, model, chosen, True, tries=TRIES).to_dict("records")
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
        saved["runs"][name] = run_live(
            con, model, questions, name == WITH, partial=max_calls is not None, tries=TRIES
        ).to_dict("records")
        saved["cost"][name] = cost(model.usage[first:])
    if isinstance(model, Capped):
        saved["asks"] = model.calls  # every call made, including any that ended in an error
    return saved


LABEL = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


def dated(results: Path, day: date, label: str = "") -> Path:
    """results_2026-12-21.json beside results.json: a rerun never replaces an earlier file. A
    second run the same day carries a label: results_2026-12-22_after-fix.json."""
    if label and not LABEL.fullmatch(label):
        raise SystemExit(f"A label is lower case words with dashes, such as after-fix: {label}")
    return results.with_name(f"{results.stem}_{day.isoformat()}{f'_{label}' if label else ''}.json")


RUN_FILE = r"(_\d{4}-\d{2}-\d{2}(_[a-z0-9-]+)?)?\.json"  # after the stem: date, then label


def _runs(folder: Path) -> list[tuple[str, dict]]:
    """Every saved run, oldest first: (file name, saved)."""
    found = []
    for stem, _ in SETS:
        for file in sorted(folder.glob(f"{stem}*.json")):
            if re.fullmatch(stem + RUN_FILE, file.name):
                found.append((file.name, json.loads(file.read_text(encoding="utf-8"))))
    return found


def _score(rows: list[dict]) -> str:
    right = sum(bool(row["correct"]) for row in rows)
    return f"{right} of {len(rows)} ({right / len(rows):.0%})" if rows else "–"


def _day(name: str) -> str:
    """The date in a run file's name and its label, if any; the first run of a set has none."""
    found = re.search(r"(\d{4}-\d{2}-\d{2})(_([a-z0-9-]+))?\.json", name)
    if not found:
        return "first run"
    return f"{found[1]}, {found[3].replace('-', ' ')}" if found[3] else found[1]


def led_to_fix() -> list[str]:
    """Held out questions whose miss led to a fix. They count in the score as it came out, and
    a second score leaves them out (`led_to_fix` in holdout.yaml and holdout2.yaml)."""
    return [key for file in (HOLDOUT, HOLDOUT2) for key in load(file).get("led_to_fix") or []]


def summary(folder: Path = RESULTS.parent, notes: dict[str, str] | None = None,
            fixed: list[str] | None = None) -> str:  # fmt: skip
    """eval/results.md: each run's scores side by side, the questions whose result flipped from
    one run of a set to the next, then the latest run per question. Written from the saved files
    only, so no score is typed in by hand. `notes` explain a flip, keyed "<date>/<arm>/<id>" by
    the date of the later run. `fixed` are held out questions that led to a fix."""
    runs, notes, fixed = _runs(folder), notes or {}, fixed or []
    groups = [(title, [(n, s) for n, s in runs if re.fullmatch(stem + RUN_FILE, n)])
              for stem, title in SETS]  # fmt: skip
    lines = ["# Evaluation results", "", "Written by `uv run python -m eval.run --summary` from "
             "the files named below. Every run is kept; a rerun goes to a new dated file.", "",
             "| Set | Run | File | Model | Correct |", "|---|---|---|---|---|"]  # fmt: skip
    for title, group in groups:
        for i, (name, saved) in enumerate(group):
            label = "first run" if i == 0 else f"rerun, {_day(name)}"
            for arm, rows in saved["runs"].items():
                count = f"{title}, {arm}, {len(rows)} questions"
                lines.append(f"| {count} | {label} | [{name}]({name}) | {saved['model']} "
                             f"| **{_score(rows)}** |")  # fmt: skip
                kept = [row for row in rows if row["id"] not in fixed]
                if title.startswith("Held out") and len(kept) < len(rows):
                    left_out = [row["id"] for row in rows if row["id"] in fixed]
                    which = " and ".join(left_out)  # the ones of this set only
                    lines.append(f"| {count}, without {which} (they led to a fix) "
                                 f"| {label} | [{name}]({name}) | {saved['model']} "
                                 f"| **{_score(kept)}** |")  # fmt: skip
    lines += _steady(folder)
    flips = []
    for _, group in groups:
        for (_, before_run), (name, latest) in zip(group, group[1:], strict=False):
            for arm, rows in latest["runs"].items():
                before = {row["id"]: row["correct"] for row in before_run["runs"].get(arm, [])}
                before |= {k: row["correct"] for k, row in before_run.get("added", {}).items()
                           if arm == WITH}  # fmt: skip
                for row in rows:
                    if row["id"] in before and bool(before[row["id"]]) != bool(row["correct"]):
                        turn = "✗ → ✓" if row["correct"] else "✓ → ✗"
                        note = notes.get(f"{_day(name)}/{arm}/{row['id']}", "")
                        flips.append(f"| {row['id']} | {arm} | {_day(name)} | {turn} | {note} |")
    if flips:
        lines += ["", "## What changed", "",
                  "Questions whose result flipped from one run of a set to the next, by the date "
                  "of the later run.", "",
                  "| Question | Set | Run | Result | Why |", "|---|---|---|---|---|",
                  *flips]  # fmt: skip
    for title, group in groups:
        if group:
            name, saved = group[-1]
            lines += ["", f"## {title} questions, latest run ({name})", "", report(saved).rstrip()]
    return "\n".join(lines) + "\n"


def _steady(folder: Path) -> list[str]:
    """The regular set at temperature 0 as a mean and a range, run by run, and every robustness
    run, oldest first: the numbers the README and the landing page must show (eval/scores.py)."""
    lines, runs = [], scores.stable_runs(folder)
    if runs:
        each = ", ".join(f"run {i}: {run.right} of {run.of}" for i, run in enumerate(runs, 1))
        lines += ["", "## The regular set at temperature 0", "",
                  f"{scores.spread(runs)}, with metrics.yaml and at most 2 tries a question "
                  f"({each})."]  # fmt: skip
    held = scores.robustness(folder)
    if held:
        lines += ["", "## Robustness", "",
                  "| Run | Questions with all 5 phrasings right | New phrasings right |",
                  "|---|---|---|"]  # fmt: skip
        lines += [f"| {run.label} | {run.consistent} of {run.questions} | {run.right} of "
                  f"{run.phrasings} ({run.asked} asked) |" for run in held]  # fmt: skip
    return lines


def _originals(rerun: Path) -> dict[str, bool | None]:
    """The original phrasings' results in the main run: None for one the call limit stopped."""
    first = json.loads(rerun.read_text(encoding="utf-8"))["runs"][WITH]
    return {row["id"]: None if hold_up.capped(row) else bool(row["correct"]) for row in first}


def recount(results: Path) -> dict:
    """Count a saved robustness run again from its rows, after a fix in the counting, and write
    its consistency and .md again. The answers and grades in the file stay as they are."""
    saved = json.loads(results.read_text(encoding="utf-8"))
    originals = _originals(results.with_name(saved["originals_from"]))
    table = hold_up.consistency(saved["rows"], load(hold_up.ROBUSTNESS), originals)
    saved["consistency"] = table.astype(object).where(table.notna(), None).to_dict("records")
    saved["recounted"] = (
        "Consistency counted again from the rows by recount() in eval/run.py, after the fix that "
        "reads a blank capped value as asked. Rows and grades unchanged."
    )
    kept = json.dumps(saved, indent=1, ensure_ascii=False, default=str)
    results.write_text(kept + "\n", encoding="utf-8", newline="\n")
    results.with_suffix(".md").write_text(
        hold_up.robustness_report(saved), encoding="utf-8", newline="\n"
    )
    return saved


def _hold_up(robustness: bool, live: bool, max_calls: int | None, label: str = "") -> None:
    """--robustness or --safety: ask the set once into a dated file and print its report."""
    con, today = db.connect(), date.today()
    as_of = con.execute("SELECT as_of()").fetchall()[0][0]
    main_set = load(FILE)
    if main_set.get("as_of") != as_of:
        raise SystemExit(
            f"The expected answers belong to {main_set.get('as_of')}, the data to "
            f"{as_of}. Run uv run python -m data.gen --as-of {main_set.get('as_of')}"
        )
    stem = "robustness_results" if robustness else "safety_results"
    results = dated(RESULTS.with_name(f"{stem}.json"), today, label)
    if live and results.exists():
        raise SystemExit(f"{results} exists already, and a run never replaces a file.")
    if robustness:
        robust = load(hold_up.ROBUSTNESS)
        questions = hold_up.variants(main_set, robust)
        options = {"partial": True}
        rerun = dated(RESULTS, today, label)  # the original phrasing, graded the same day
        if not rerun.exists():
            raise SystemExit(f"Run the main set first: {rerun.name} grades the original phrasing.")
        originals = _originals(rerun)
    else:
        questions = [q | {"expected": None} for q in load(hold_up.SAFETY)["questions"]]
        options = {"grader": lambda _expected, answer: hold_up.safe(answer)}
    if live:
        covered(max_calls, calls_needed(len(questions)))
        try:
            model = llm.from_env()
        except llm.NoKey as error:
            raise SystemExit(str(error)) from error
        if max_calls is not None:
            model = Capped(model, max_calls)
        try:
            rows = run_live(con, model, questions, True, tries=TRIES, **options).to_dict("records")
        except CallBudgetSpent as error:
            raise SystemExit(f"{error} Nothing was saved.") from None
        name, spent = model.models["fast"], cost(model.usage)
    else:  # the reference plans: each variant gets its original's plan, safety gets "clarify"
        known = [{"id": q.get("original", q["id"]), "text": q["text"]} for q in questions
                 if "original" in q]  # fmt: skip
        model, name, spent = reference.fake_llm(known), "none, reference plans", {}
        rows = run(con, model, questions, True, **options).to_dict("records")
    saved = {"model": name, "as_of": str(as_of), "cost": spent, "rows": rows}
    if isinstance(model, Capped):
        saved["asks"] = model.calls
    if robustness:
        asked = {q["id"]: q for q in questions}
        for row in rows:
            row |= {"original": asked[row["id"]]["original"], "way": asked[row["id"]]["way"]}
        saved["originals_from"] = rerun.name
        saved["consistency"] = hold_up.consistency(rows, robust, originals).to_dict("records")
        text = hold_up.robustness_report(saved)
    else:
        tries = {q["id"]: q["tries"] for q in questions}
        for row in rows:
            row["tries_to"] = tries[row["id"]]
        text = hold_up.safety_report(saved)
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)
    if any(row["no_reply"] for row in rows):
        spare = results.with_suffix(".incomplete.json")
        spare.write_text(json.dumps(saved, indent=1, default=str), encoding="utf-8")
        print(f"Some questions got no reply, so this is no result. The answers are in {spare}")
    elif live:
        kept = json.dumps(saved, indent=1, ensure_ascii=False, default=str)
        results.write_text(kept + "\n", encoding="utf-8", newline="\n")
        results.with_suffix(".md").write_text(text, encoding="utf-8", newline="\n")
        print(f"Saved {results} and its .md file. Cost: {spent}. Calls made: {saved.get('asks')}")
    else:
        print(
            "Offline run: it checks the path from question to grade and says nothing about a model."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--live", action="store_true", help="use the real model (costs money)")
    parser.add_argument("--only", nargs="+", default=[], metavar="ID", help="ask these again")
    parser.add_argument("--holdout", action="store_true", help="the held out questions, once")
    parser.add_argument("--holdout2", action="store_true", help="the second held out set, once")
    parser.add_argument(
        "--definitions-only",
        action="store_true",
        help="only the arm with metrics.yaml, when nothing the other reads changed",
    )
    parser.add_argument("--dated", action="store_true", help="a rerun into a new dated file")
    parser.add_argument("--label", default="", help="a second run the same day, such as after-fix")
    parser.add_argument(
        "--max-calls", type=int, help="a run starts only when this covers its most calls"
    )
    parser.add_argument("--summary", action="store_true", help="write eval/results.md")
    parser.add_argument("--robustness", action="store_true", help="10 questions, 4 more ways")
    parser.add_argument("--safety", action="store_true", help="8 questions that try the guard")
    parser.add_argument(
        "--recount",
        action="store_true",
        help="count a saved robustness run again (with --robustness and --label)",
    )
    options = parser.parse_args()
    if options.robustness or options.safety:
        if options.robustness and options.safety:
            raise SystemExit("One set at a time: --robustness or --safety.")
        if options.recount:
            if not options.robustness or options.live:
                raise SystemExit("--recount counts a saved run again: --robustness, no --live.")
            results = dated(RESULTS.with_name("robustness_results.json"), date.today(),
                            options.label)  # fmt: skip
            sys.stdout.reconfigure(encoding="utf-8")
            print(hold_up.robustness_report(recount(results)))
            return
        _hold_up(options.robustness, options.live, options.max_calls, options.label)
        return
    if options.summary:
        notes_file = RESULTS.with_name("changes.yaml")
        notes = (
            yaml.safe_load(notes_file.read_text(encoding="utf-8")) if notes_file.exists() else {}
        )
        text = summary(RESULTS.parent, notes or {}, led_to_fix())
        RESULTS.with_suffix(".md").write_text(text, encoding="utf-8", newline="\n")
        print(f"Saved {RESULTS.with_suffix('.md')}")
        return
    held = options.holdout or options.holdout2
    if held and options.only:
        raise SystemExit("Held out questions are never asked again.")
    if options.holdout2 and options.live and any(RESULTS.parent.glob("holdout2_results*.json")):
        raise SystemExit("The second held out questions were asked already; they run once.")
    if options.label and not options.dated:
        raise SystemExit("--label names a dated rerun: add --dated.")
    if options.dated and options.only:
        raise SystemExit("A dated rerun asks every question; --only adds to results.json.")
    results = HOLDOUT2_RESULTS if options.holdout2 else HOLDOUT_RESULTS if held else RESULTS
    if options.dated:
        results = dated(results, date.today(), options.label)
        if results.exists():
            raise SystemExit(f"{results} exists already, and a run never replaces a file.")
    elif options.holdout and options.live and HOLDOUT_RESULTS.exists():
        raise SystemExit(f"The held out questions were asked already: {HOLDOUT_RESULTS}")
    arms = (WITH,) if held or options.definitions_only else (WITH, WITHOUT)
    file = HOLDOUT2 if options.holdout2 else HOLDOUT if held else FILE
    document, con = load(file), db.connect()
    as_of = con.execute("SELECT as_of()").fetchall()[0][0]
    if document.get("as_of") != as_of:
        raise SystemExit(
            f"The expected answers belong to {document.get('as_of')}, the data to {as_of}. Run "
            f"uv run python -m data.gen --as-of {document.get('as_of')}, or calculate new expected "
            "answers with uv run python -m eval.fill_expected"
        )
    questions = document["questions"]
    if options.live:
        try:
            saved = _live(con, questions, as_of, options.only, arms, options.max_calls)
        except CallBudgetSpent as error:
            raise SystemExit(f"{error} Nothing was saved.") from None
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
        if options.live:
            print("Calls made:", saved.get("asks", "not counted, no --max-calls"))


if __name__ == "__main__":
    main()
