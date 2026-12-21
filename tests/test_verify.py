"""The Verified badge of an analyst answer: only when its totals equal the page engine's."""

import copy

import pytest

from ai import agent
from scripts.screenshots import DEMO_QUESTION, demo_model
from ui import verify


@pytest.fixture(scope="module")
def checked(one_world):
    totals = verify.page_totals(one_world.con)
    answer = agent.answer(DEMO_QUESTION, one_world.con, demo_model())
    return answer, totals


def test_the_demo_answer_matches_supply_risk(checked, one_world):
    answer, totals = checked
    result = verify.check(answer, totals)
    assert result.passed and result.page == "Supply risk"
    summary = one_world.risk_summary
    at_risk = summary[summary["at_risk"]]
    assert [c.page for c in result.checks] == [
        len(at_risk),
        pytest.approx(at_risk["value_at_risk"].sum()),
    ]


def test_a_different_total_gets_no_badge(checked):
    answer, totals = checked
    fewer = copy.deepcopy(answer)
    fewer.rows = fewer.rows.iloc[1:]
    assert not verify.check(fewer, totals).passed
    changed = copy.deepcopy(answer)
    money = next(c.name for c in changed.plan.columns if c.unit == "usd")
    changed.rows[money] = changed.rows[money] * 1.01
    assert not verify.check(changed, totals).passed
    twice = copy.deepcopy(answer)
    twice.rows = twice.rows.iloc[
        [0, 0, 1, 2, 3, 4]
    ]  # one order twice: the sum would count it twice
    assert not verify.check(twice, totals).passed


def test_filtered_or_unknown_answers_get_no_badge(checked):
    answer, totals = checked
    filtered = copy.deepcopy(answer)
    filtered.plan.filters = ["supplier Orisento"]
    assert not verify.check(filtered, totals).passed
    other = copy.deepcopy(answer)
    other.plan.metrics = ["price_spread"]
    assert not verify.check(other, totals).passed
    clarify = copy.deepcopy(answer)
    clarify.kind = "clarify"
    assert not verify.check(clarify, totals).passed
    assert not verify.check(answer, {}).passed


def test_total_spend_matches_the_spend_page(one_world):
    answer = agent.answer("What was our total spend in the last 12 months?", one_world.con,
                          demo_model())  # fmt: skip
    result = verify.check(answer, verify.page_totals(one_world.con))
    assert result.passed and result.page == "Spend and savings"


@pytest.mark.parametrize("period", ["this year", "last quarter", ""])
def test_another_window_than_the_page_gets_no_comparison(checked, period):
    answer, totals = checked
    other = copy.deepcopy(answer)
    other.plan.period = period
    assert verify.check(other, totals).checks == []


def test_a_top_n_answer_gets_no_comparison(checked):
    answer, totals = checked
    top = copy.deepcopy(answer)
    top.sql = f"{top.sql}\nLIMIT 5"
    assert verify.check(top, totals).checks == []


def test_every_saved_answer_has_no_comparison_or_passes_it(one_world):
    from ai import saved

    totals = verify.page_totals(one_world.con)
    for entry in saved.load().values():
        result = verify.check(saved.replay(entry, one_world.con), totals)
        assert not result.checks or result.passed, entry["question"]
