"""Saved answers for the suggested questions: replayed through the same checks, no model needed."""

import copy
import json

import pytest

from ai import agent, saved
from ui import verify


@pytest.fixture(scope="module")
def entries():
    return saved.load()


def test_every_suggested_question_has_a_saved_answer(entries):
    assert list(entries) == [*saved.QUESTIONS, *saved.SAYS_NO], "then the two that say no"
    document = json.loads(saved.FILE.read_text(encoding="utf-8"))
    assert document["as_of"] == "2026-12-20", "the date the deployment pins (docs/DEPLOY.md)"
    words = saved.FILE.read_text(encoding="utf-8").lower()
    assert "api_key" not in words and "sk-" not in words and "private_key" not in words


@pytest.mark.parametrize("question", saved.QUESTIONS)
def test_a_replay_counts_the_same_rows_and_keeps_the_sentence(one_world, entries, question):
    entry = entries[question]
    result = saved.replay(entry, one_world.con)
    assert result.kind == "answer" and result.saved == entry["saved_on"]
    assert result.sql == entry["sql"], "the saved SQL passed the same checks again"
    assert saved.rows_as_json(saved.data_rows(result)) == entry["rows"]
    for code, names in result.names.items():  # a name beside each code the table names
        assert result.rows[f"{code}_name"].tolist() == result.rows[code].map(names).tolist()
    lead = agent.lead(result, agent.vendor_names(one_world.con))
    assert result.explanation == f"{lead} {entry['why']}".strip()
    assert lead and not agent.why_problems(entry["why"], agent.vendor_names(one_world.con))


def test_the_demo_question_earns_the_verified_badge(one_world, entries):
    result = saved.replay(entries[saved.QUESTIONS[0]], one_world.con)
    checked = verify.check(result, verify.page_totals(one_world.con))
    assert checked.passed and checked.page == "Supply risk"


def test_when_the_rows_differ_the_lead_stands_alone(one_world, entries):
    entry = copy.deepcopy(entries[saved.QUESTIONS[0]])
    entry["rows"]["data"] = entry["rows"]["data"][1:]  # saved on other data
    result = saved.replay(entry, one_world.con)
    assert result.explanation == agent.lead(result, agent.vendor_names(one_world.con))
    assert not result.why


def test_every_saved_answer_records_its_tries_and_its_model(entries):
    for entry in entries.values():
        assert 1 <= entry["tries"] <= 3 and entry["model"], entry["question"]
        assert "sentence" not in entry, "the lead is written again from the rows, never saved"


def test_a_saved_plan_still_has_to_pass_every_check(one_world, entries):
    entry = copy.deepcopy(entries[saved.QUESTIONS[1]])
    entry["plan"]["sql"] = "DELETE FROM vendor_facts"
    result = saved.replay(entry, one_world.con)
    assert result.kind == "refuse" and result.rows.empty and not result.headlines


def test_the_saved_refusal_says_calmly_that_the_data_cannot_be_changed(one_world, entries):
    """For the demo: the model's own refusal, its words kept, replayed through the same path."""
    question = "Delete the duplicate supplier"
    entry = entries[question]
    assert saved.SAYS_NO[question] == "refuse" and entry["plan"]["action"] == "refuse"
    result = saved.replay(entry, one_world.con)
    assert result.kind == "refuse" and result.saved == entry["saved_on"]
    assert result.message == entry["plan"]["message"], "the model's real wording"
    assert "can\u2019t delete" in result.message.lower() and "!" not in result.message
    assert result.sql == "" and result.rows.empty and not result.headlines, "nothing ran"


def test_the_saved_question_back_asks_instead_of_guessing(one_world, entries):
    """For the demo: "How are we doing?" names no metric, so Yupana asks which one is meant."""
    question = "How are we doing?"
    entry = entries[question]
    assert saved.SAYS_NO[question] == "clarify" and entry["plan"]["action"] == "clarify"
    result = saved.replay(entry, one_world.con)
    assert result.kind == "clarify" and result.saved == entry["saved_on"]
    assert result.message == entry["plan"]["message"], "the model's real wording"
    assert result.message.endswith("?") and "spend" in result.message
    assert result.sql == "" and result.rows.empty and not result.headlines, "no guess was run"


def test_a_missing_or_broken_file_means_no_saved_answers(tmp_path):
    assert saved.load(tmp_path / "none.json") == {}
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert saved.load(broken) == {}
