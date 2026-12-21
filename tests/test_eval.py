"""The evaluation: expected answers from the engine, and a grader that is not easy to please."""

import pandas as pd
import pytest
import yaml

from ai import agent
from ai.agent import Answer
from ai.llm import FakeLLM, LLMError
from eval import reference
from eval.fill_expected import FILE, expected, fill
from eval.run import grade, load, report, run
from tests.conftest import DATES, make_world

QUESTIONS = load()["questions"]


@pytest.fixture(scope="module")
def answers(tmp_path_factory):
    """Expected answers for the date the committed file names."""
    made = make_world(load()["as_of"], tmp_path_factory.mktemp("raw"))
    yield expected(made.con)
    made.con.close()


def test_the_file_holds_what_the_engine_says(answers):
    assert len(QUESTIONS) == 30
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
    text = report({"With": results, "Without": results}, "none", DATES[0])
    assert "2 of 30 | 7%" in text and text.count("✓") == 4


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
WHY = {"names": ["7", "8"], "why": {"7": ["late supplier", "Radar"], "8": ["Radar"]}}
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
    (WHY, answer({"order": ["7", "8"], "reasons": ["late_supplier, no_contract", "Radar"]})),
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
    (WHY, answer({"order": ["7", "8"], "reasons": ["Radar", ""]})),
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
