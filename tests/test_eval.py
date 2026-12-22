"""The evaluation: expected answers from the engine, and a grader that is not easy to please."""

import json

import pandas as pd
import pytest
import yaml

from ai import agent
from ai.agent import Answer
from ai.llm import FakeLLM, LLMError, Tokens
from eval import reference
from eval import run as runner
from eval.fill_expected import (
    FILE,
    HOLDOUT,
    HOLDOUT2,
    expected,
    expected_holdout,
    expected_holdout2,
    fill,
)
from eval.run import WITH, WITHOUT, cost, grade, load, report, run
from tests.conftest import DATES, make_world

QUESTIONS = load()["questions"]


@pytest.fixture(scope="module")
def eval_con(tmp_path_factory):
    """The data of the date that the committed files name."""
    made = make_world(load()["as_of"], tmp_path_factory.mktemp("raw"))
    yield made.con
    made.con.close()


@pytest.fixture(scope="module")
def answers(eval_con):
    return expected(eval_con)


def test_the_file_holds_what_the_engine_says(answers):
    assert len(QUESTIONS) == 31
    assert {q["id"]: q["expected"] for q in QUESTIONS} == answers


def test_filling_twice_changes_nothing(answers):
    source = FILE.read_text(encoding="utf-8")
    assert fill(source, answers, load()["as_of"]) == source
    assert yaml.safe_load(source)["questions"][0]["story"] is None


def test_the_reference_plans_agree_with_the_engine(world):
    """For every test date: the ready made tables give the same answers as engine/metrics.py."""
    engine = expected(world.con)
    questions = [{**q, "expected": engine[q["id"]]} for q in QUESTIONS]
    results = run(world.con, reference.fake_llm(questions), questions, True, workers=1)
    assert results.query("not correct")["id"].tolist() == []


def test_without_definitions_the_metric_tables_are_gone(one_world):
    results = run(one_world.con, reference.fake_llm(QUESTIONS), QUESTIONS, False, workers=1)
    assert results.query("correct")["id"].tolist() == ["q24", "q25"]
    rows = results.to_dict("records")
    saved = {"model": "none", "as_of": DATES[0], "runs": {WITH: rows, WITHOUT: rows}, "cost": {}}
    assert report(saved).count("2 of 31 | 6%") == 2 and report(saved).count("✓") == 4
    # Asking one again adds a line and leaves the first result as it was.
    text = report(saved | {"again": {"q01": rows[0] | {"correct": True}}})
    assert text.count("2 of 31 | 6%") == 2 and "3 of 31 | 10%" in text and "✗, then ✓" in text
    # A question written later stands apart and changes no score.
    text = report(saved | {"added": {"q99": rows[0] | {"question": "New?", "correct": True}}})
    assert text.count("2 of 31 | 6%") == 2 and "q99 New? ✓" in text and "3 of 31" not in text


def test_the_held_out_questions_hold_what_the_engine_says(eval_con):
    document = load(HOLDOUT)
    held_out = document["questions"]
    assert document["as_of"] == load()["as_of"] and len(held_out) == 10
    assert {q["area"] for q in held_out} >= {"procurement", "logistics", "production", "quality"}
    assert sum(q["area"] == "data health" for q in held_out) >= 2
    # h09 failed in the one live run and is a regular question since its fix: q31.
    both = {q["text"] for q in held_out} & {q["text"] for q in QUESTIONS}
    assert both == {q["text"] for q in held_out if q["id"] == "h09"}
    assert {q["id"]: q["expected"] for q in held_out} == expected_holdout(eval_con)
    results = run(eval_con, reference.fake_llm(held_out), held_out, True, workers=1)
    assert results.query("not correct")["id"].tolist() == []


def test_the_second_held_out_questions_hold_what_the_engine_says(eval_con):
    document = load(HOLDOUT2)
    held_out = document["questions"]
    assert document["as_of"] == load()["as_of"] and len(held_out) == 10
    assert [q["id"] for q in held_out] == [f"n{i:02}" for i in range(1, 11)]
    areas = {"procurement", "logistics", "production", "quality", "data health"}
    assert {q["area"] for q in held_out} >= areas
    asked = {q["text"].casefold() for q in [*QUESTIONS, *load(HOLDOUT)["questions"]]}
    assert not {q["text"].casefold() for q in held_out} & asked
    assert {q["id"]: q["expected"] for q in held_out} == expected_holdout2(eval_con)
    results = run(eval_con, reference.fake_llm(held_out), held_out, True, workers=1)
    assert results.query("not correct")["id"].tolist() == []
    assert results["correct"].sum() == 10


def test_held_out_questions_are_asked_live_only_once(tmp_path, monkeypatch):
    done = tmp_path / "holdout_results.json"
    done.write_text("{}")
    monkeypatch.setattr(runner, "HOLDOUT_RESULTS", done)
    monkeypatch.setattr(runner.llm, "from_env", lambda: pytest.fail("no model may be asked"))
    for more, reason in ([], "asked already"), (["--only", "h01"], "never asked again"):
        monkeypatch.setattr("sys.argv", ["run", "--live", "--holdout", *more])
        with pytest.raises(SystemExit, match=reason):
            runner.main()


def test_the_cost_of_a_run():
    calls = [Tokens("gpt-5.4-mini-2026-03-17", 1_000_000, 2_000_000, 100_000)] * 2
    assert cost(calls)["usd"] == pytest.approx(2 * (0.75 + 0.15 + 0.45))
    assert cost(calls)["cached"] == 4_000_000 and cost(calls)["calls"] == 2
    assert cost([*calls, Tokens("unknown", 1, 1, 1)])["usd"] is None


def test_the_reworded_questions_ask_for_different_things(answers):
    assert answers["q11"]["names"] != answers["q26"]["names"]
    assert answers["q14"] != answers["q23"]


def test_one_broken_question_does_not_lose_the_others(one_world):
    """A provider error, or a surprise in our own code, costs one answer and is named."""
    good = reference.fake_llm(QUESTIONS)

    def reply(system, messages, schema):
        if messages[-1]["content"] == QUESTIONS[0]["text"]:
            raise LLMError("The AI provider is busy.")
        if messages[-1]["content"] == QUESTIONS[1]["text"]:
            raise RuntimeError("surprise")
        return good.reply(system, messages, schema)

    results = run(one_world.con, FakeLLM(reply), QUESTIONS[:3], True, workers=1)
    assert results["correct"].tolist() == [False, False, True]
    assert results["no_reply"].tolist() == [True, True, False]
    assert "busy" in results["problem"][0] and "surprise" in results["problem"][1]


def test_a_third_headline_is_dropped_so_it_cannot_break_or_win(one_world):
    plan = reference.PLANS["q01"].model_copy(deep=True)
    plan.headlines = (plan.headlines * 2)[:2] + [
        agent.Headline(label="Extra", column="nowhere", how="first")
    ]
    results = run(one_world.con, FakeLLM(lambda *_: plan), QUESTIONS[:1], True, workers=1)
    assert results["correct"].tolist() == [True] and results["tries"].tolist() == [1]


def answer(rows: dict, headline=("x", "first"), kind="answer", more=()) -> Answer:
    frame = pd.DataFrame(rows)
    plan = reference.PLANS["q01"].model_copy(deep=True)
    column = headline[0] if headline[0] in frame else frame.columns[0]
    plan.headlines = [agent.Headline(label="L", column=column, how=headline[1])]
    if more:
        name, frame[more[0]], how = more
        plan.headlines.append(agent.Headline(label="M", column=name, how=how))
    return Answer("?", kind, plan=plan, rows=frame)


NAMES = {"names": ["Ann Co.", "Bob Inc."], "codes": ["1", "2"]}
TABLE = {"table": {"Ann": 1234.5, "Bob": 0.25}}
RANKING = {"ranking": [["Ann", "1"], ["Bob", "2"], ["Cat", "3"], ["Dan", "4"]]}
LABELLED = {"labelled": {"asia|asian": 67.53, "domestic|us": 19.44}}
WHY = {"names": ["7", "8"], "reasons": {"7": ["late_supplier", "no_contract"], "8": []}}
RIGHT = [
    (NAMES, answer({"supplier": ["bob inc.", "ANN CO."]})),
    (NAMES, answer({"LIFNR": ["2", "1"], "spend": [5, 6]})),
    ({"first": ["Ann"]}, answer({"n": ["Ann", "Bob"]})),
    ({"numbers": [[9.0]]}, answer({"s": list("abcdefghi")}, ("s", "count"))),
    ({"numbers": [[300.0]]}, answer({"x": [100, 200]}, ("x", "sum"))),
    ({"numbers": [[0.7419]]}, answer({"share": [0.742]})),
    (
        {"numbers": [[12.0, 500.0]]},
        answer(
            {"EBELN": list("abcdefghijkl")},
            ("EBELN", "count"),
            more=("stake", [500.0] + [0.0] * 11, "sum"),
        ),
    ),
    (TABLE, answer({"n": ["Bob", "Ann", "Cat"], "v": [0.25, 1234.5, 0]})),
    (RANKING, answer({"n": ["Ann", "Bob", "Cat"]})),
    (RANKING, answer({"code": ["1", "2", "3", "4", "9"], "n": list("abcde")})),
    (LABELLED, answer({"asia_lead_time": [67.5], "us": [19.4]})),
    (LABELLED, answer({"region": ["domestic", "Asia"], "days": [19.4, 67.5]})),
    (WHY, answer({"order": ["7", "8"], "reasons": ["late_supplier, no_contract", ""]})),
    (WHY, answer({"order": ["7", "7", "8"], "r": ["Late supplier", "no contract", "Radar"]})),
    ({"numbers": [[1.0, 2.0], [7.0]]}, answer({"a": [7], "b": [3]})),
    (TABLE, answer({"n": ["Bob", "Ann"], "v": [0.25, 1236]})),
    ("CLARIFY (why)", answer({"x": []}, kind="clarify")),
    ({"table": {}}, answer({"x": []})),
]
WRONG = [
    ({"numbers": [[0.742]]}, answer({"share": [74.2]})),
    ({"numbers": [[0.96545]]}, answer({"share": [0.96864]})),
    ({"numbers": [[9.0]]}, answer({"other": [5], "x": [9]}, ("other", "first"))),
    (RANKING, answer({"n": ["Ann", "Cat", "Bob"]})),
    (RANKING, answer({"n": ["Ann"]})),
    (LABELLED, answer({"asia": [19.4], "domestic": [67.5]})),
    (LABELLED, answer({"region": ["Asia", "domestic"], "days": [19.4, 67.5]})),
    (LABELLED, answer({"a": [67.5], "b": [19.4]})),
    (WHY, answer({"order": ["7", "8"]})),
    (WHY, answer({"order": ["7", "8"], "reasons": ["late_supplier", ""]})),
    (WHY, answer({"order": ["7", "8"], "r": ["late_supplier, no_contract", "quality_drift"]})),
    (NAMES, answer({"supplier": ["Ann Co."]})),
    (NAMES, answer({"supplier": ["Ann Co.", "Bob Inc.", "Cat"]})),
    ({"first": ["Ann"]}, answer({"n": ["Bob", "Ann"]})),
    ({"numbers": [[9.0]]}, answer({"x": [1, 9]})),
    ({"numbers": [[9.0]]}, answer({"x": [9.02]})),
    ({"numbers": [[1000.0]]}, answer({"x": [1010.0]})),
    ({"numbers": [[1.0, 2.0]]}, answer({"a": [1], "b": [3]})),
    (TABLE, answer({"n": ["Ann", "Bob"], "v": [0.25, 1234.5]})),
    (TABLE, answer({"n": ["Ann"], "v": [1234.5]})),
    ({"numbers": [[1.0]]}, answer({"x": [1]}, kind="failed")),
    ({"table": {}}, answer({"n": ["Ann"], "v": [5]})),
    (TABLE, answer({"x": []})),
    ("REFUSE (why)", answer({"x": []}, kind="clarify")),
]


def test_a_headline_with_the_number_of_another_row_is_wrong():
    """The first live run said "Domestic 67.5 days" above a table with the right 19.4."""
    given = answer({"region": ["Asia", "domestic"], "days": [67.5, 19.4]}, ("days", "first"))
    given.plan.headlines[0].label = "Asia average lead time"
    assert grade(LABELLED, given)
    given.plan.headlines[0].label = "Domestic average lead time"
    assert not grade(LABELLED, given)


@pytest.mark.parametrize(("wanted", "given"), RIGHT)
def test_right_answers_pass(wanted, given):
    assert grade(wanted, given)


@pytest.mark.parametrize(("wanted", "given"), WRONG)
def test_wrong_answers_fail(wanted, given):
    assert not grade(wanted, given)


# -------------------------------------------------------------------- reruns


def test_a_capped_model_stops_before_the_limit_and_counts_failed_calls():
    def reply(system, messages, schema):
        if messages == ["boom"]:
            raise LLMError("busy")
        return "ok"

    capped = runner.Capped(FakeLLM(reply), 2)
    assert capped.ask("", ["hi"], None) == "ok"
    with pytest.raises(LLMError):
        capped.ask("", ["boom"], None)
    with pytest.raises(runner.CallBudgetSpent):
        capped.ask("", ["hi"], None)
    assert capped.calls == 2 and len(capped.model.calls) == 2, "the third call never left"


def test_a_dated_rerun_never_replaces_a_file(tmp_path, monkeypatch):
    from datetime import date

    monkeypatch.setattr(runner, "HOLDOUT_RESULTS", tmp_path / "holdout_results.json")
    (tmp_path / "holdout_results.json").write_text("{}")
    today = runner.dated(runner.HOLDOUT_RESULTS, date.today())
    assert today.name == f"holdout_results_{date.today().isoformat()}.json"
    today.write_text("{}")
    monkeypatch.setattr(runner.llm, "from_env", lambda: pytest.fail("no model may be asked"))
    monkeypatch.setattr("sys.argv", ["run", "--live", "--holdout", "--dated"])
    with pytest.raises(SystemExit, match="never replaces"):
        runner.main()
    assert (tmp_path / "holdout_results.json").read_text() == "{}"


def _saved(marks: dict[str, bool], model="m") -> dict:
    rows = [{"id": k, "question": k, "correct": v, "tries": 1, "seconds": 1.0} for k, v in
            marks.items()]  # fmt: skip
    return {"model": model, "as_of": "2026-12-20", "runs": {WITH: rows}, "cost": {}}


def test_the_summary_comes_from_the_files_and_names_each_flip(tmp_path):
    first = _saved({"q01": True, "q02": False}) | {"added": {"q03": {"correct": True}}}
    rerun = _saved({"q01": False, "q02": True, "q03": True})
    (tmp_path / "results.json").write_text(json.dumps(first))
    (tmp_path / "results_2026-12-21.json").write_text(json.dumps(rerun))
    (tmp_path / "results_notes.json").write_text("{}")  # not a run: left out
    text = runner.summary(tmp_path, {f"2026-12-21/{WITH}/q01": "It read the wrong view."})
    assert "**1 of 2 (50%)**" in text and "**2 of 3 (67%)**" in text
    assert f"| q01 | {WITH} | 2026-12-21 | ✓ → ✗ | It read the wrong view. |" in text
    assert f"| q02 | {WITH} | 2026-12-21 | ✗ → ✓ |  |" in text
    assert "| q03 |" not in text.split("## Reg")[0]
    assert "latest run (results_2026-12-21.json)" in text


def test_the_readme_and_results_md_show_the_scores_in_the_run_files():
    from pathlib import Path

    folder = Path(runner.RESULTS).parent
    readme = (folder.parent / "README.md").read_text(encoding="utf-8")
    summary = (folder / "results.md").read_text(encoding="utf-8")
    notes = yaml.safe_load((folder / "changes.yaml").read_text(encoding="utf-8"))
    expected = runner.summary(folder, notes, runner.led_to_fix())
    assert summary == expected, "run: uv run python -m eval.run --summary"
    for name, saved in runner._runs(folder):
        for rows in saved["runs"].values():
            assert f"**{runner._score(rows)}**" in summary, name
    latest = {}
    for name, saved in runner._runs(folder):
        latest[name.removesuffix(".json").split("_2")[0]] = saved  # oldest first: the last stays
    for saved in latest.values():
        for rows in saved["runs"].values():
            assert f"**{runner._score(rows)}**" in readme


def test_each_rerun_is_compared_with_the_run_before_it_and_held_out_fixes_are_scored_apart(
    tmp_path,
):
    (tmp_path / "holdout_results.json").write_text(json.dumps(_saved({"h01": True, "h02": False})))
    (tmp_path / "holdout_results_2026-12-21.json").write_text(
        json.dumps(_saved({"h01": False, "h02": True}))
    )
    (tmp_path / "holdout_results_2026-12-22.json").write_text(
        json.dumps(_saved({"h01": True, "h02": True}))
    )
    (tmp_path / "holdout2_results_2026-12-22.json").write_text(json.dumps(_saved({"n01": True})))
    text = runner.summary(tmp_path, {f"2026-12-22/{WITH}/h01": "Fixed by the headline rule."},
                          fixed=["h02"])  # fmt: skip
    assert f"| h01 | {WITH} | 2026-12-21 | ✓ → ✗ |  |" in text
    assert f"| h01 | {WITH} | 2026-12-22 | ✗ → ✓ | Fixed by the headline rule. |" in text
    assert f"| h02 | {WITH} | 2026-12-21 | ✗ → ✓ |" in text
    assert "without h02 (they led to a fix)" in text and "**1 of 1 (100%)**" in text
    assert "Held out 2, With metrics.yaml, 1 questions" in text
    assert "## Held out 2 questions, latest run (holdout2_results_2026-12-22.json)" in text


def test_the_second_held_out_set_runs_once(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "RESULTS", tmp_path / "results.json")
    (tmp_path / "holdout2_results_2026-12-22.json").write_text("{}")
    monkeypatch.setattr(runner.llm, "from_env", lambda: pytest.fail("no model may be asked"))
    monkeypatch.setattr("sys.argv", ["run", "--live", "--holdout2", "--dated"])
    with pytest.raises(SystemExit, match="run once"):
        runner.main()


def test_definitions_only_asks_no_question_of_the_arm_without_them(eval_con, monkeypatch):
    asked = []
    monkeypatch.setattr(
        runner,
        "run",
        lambda con, model, qs, with_definitions, workers=4: (
            asked.append(with_definitions) or pd.DataFrame(columns=["id", "correct", "no_reply"])
        ),
    )
    monkeypatch.setattr(runner, "RESULTS", runner.RESULTS.with_name("never_written.json"))
    monkeypatch.setattr(runner.db, "connect", lambda: eval_con)
    monkeypatch.setattr("sys.argv", ["run", "--definitions-only"])
    monkeypatch.setattr(runner, "report", lambda saved: "")
    try:
        runner.main()
    finally:
        for leftover in runner.RESULTS.parent.glob("never_written*"):
            leftover.unlink()
    assert asked == [True]
