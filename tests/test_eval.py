"""The evaluation: expected answers from the engine, and a grader that is not easy to please."""

import pandas as pd
import pytest
import yaml

from ai import agent
from ai.agent import Answer
from eval import reference
from eval.fill_expected import FILE, expected, fill
from eval.run import grade, load, report, run
from tests.conftest import DATES

QUESTIONS = load()["questions"]


@pytest.fixture(scope="module")
def answers(one_world):
    return expected(one_world.con)


def test_the_file_holds_what_the_engine_says(answers):
    """The committed file belongs to the date it names, the one these tests generate."""
    document = load()
    assert document["as_of"] == DATES[0] and len(QUESTIONS) == 30
    assert {q["id"]: q["expected"] for q in QUESTIONS} == answers


def test_filling_twice_changes_nothing(answers):
    source = FILE.read_text(encoding="utf-8")
    assert fill(source, answers, DATES[0]) == source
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
    text = report({"With": results, "Without": results}, "none", DATES[0])
    assert "2 of 30 | 7%" in text and text.count("✓") == 4


def answer(rows: dict, headline=("x", "first"), kind="answer") -> Answer:
    frame = pd.DataFrame(rows)
    plan = reference.PLANS["q01"].model_copy(deep=True)
    column = headline[0] if headline[0] in frame else frame.columns[0]
    plan.headlines = [agent.Headline(label="L", column=column, how=headline[1])]
    return Answer("?", kind, plan=plan, rows=frame)


NAMES = {"names": ["Ann Co.", "Bob Inc."], "codes": ["1", "2"]}
TABLE = {"table": {"Ann": 1234.5, "Bob": 0.25}}
RIGHT = [
    (NAMES, answer({"supplier": ["bob inc.", "ANN CO."]})),
    (NAMES, answer({"LIFNR": ["2", "1"], "spend": [5, 6]})),
    ({"first": ["Ann"]}, answer({"n": ["Ann", "Bob"]})),
    ({"numbers": [[9.0]]}, answer({"s": list("abcdefghi")}, ("s", "count"))),
    ({"numbers": [[300.0]]}, answer({"x": [100, 200]}, ("x", "sum"))),
    ({"numbers": [[0.742]]}, answer({"share": [74.2]})),
    ({"numbers": [[1.0, 2.0], [7.0]]}, answer({"a": [7], "b": [3]})),
    (TABLE, answer({"n": ["Bob", "Ann"], "v": [0.25, 1236]})),
    ("CLARIFY (why)", answer({"x": []}, kind="clarify")),
    ({"table": {}}, answer({"x": []})),
]
WRONG = [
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


@pytest.mark.parametrize(("wanted", "given"), RIGHT)
def test_right_answers_pass(wanted, given):
    assert grade(wanted, given)


@pytest.mark.parametrize(("wanted", "given"), WRONG)
def test_wrong_answers_fail(wanted, given):
    assert not grade(wanted, given)
