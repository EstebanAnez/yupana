"""The negotiation brief: facts from the engine, and no number that is not in a cited fact."""

import json

import pytest

from ai import brief
from ai.brief import Brief
from ai.llm import FakeLLM, LLMError
from engine import metrics, risk
from eval.reference import brief_from
from ui import text


@pytest.fixture(scope="module")
def con(one_world):
    return one_world.con


def supplier(con, name: str) -> str:
    return con.execute(
        "SELECT LIFNR FROM clean_vendors WHERE NAME1 ILIKE ?", [f"%{name}%"]
    ).fetchall()[0][0]


@pytest.fixture(scope="module")
def sensor(con):
    """The supplier behind most orders at risk."""
    return risk.production_order_risk(con)["LIFNR"].mode()[0]


@pytest.fixture(scope="module")
def found(con, sensor):
    return brief.facts(con, sensor)


@pytest.fixture
def good(found):
    return brief_from(json.loads(brief.as_json(found)))


def fact(found, topic: str, words: str = "") -> brief.Fact:
    return next(f for f in found if f.topic == topic and words in f.text)


def with_point(good: Brief, point: str) -> Brief:
    return good.model_copy(update={"suggested_asks": [point]})


# -------------------------------------------------------------------- facts


def test_facts_are_numbered_and_carry_the_engine_values(con, found, sensor):
    assert [f.id for f in found] == [f"F{n}" for n in range(1, len(found) + 1)]
    only = {"vendor": [sensor]}
    spend = metrics.spend(con, only=only)["spend"].iloc[0]
    assert text.money(spend) in fact(found, "spend").text
    on_time = metrics.on_time_trend(con, only).iloc[0]
    words = fact(found, "delivery", "on time").text
    assert f"{on_time['on_time_recent']:.0%}" in words
    assert f"{on_time['on_time_before']:.0%}" in words
    lead = metrics.lead_time_trend(con, only).iloc[0]
    assert f"{lead['lead_time_recent']:.0f} days" in fact(found, "delivery", "Lead time").text


def test_the_value_at_risk_counts_each_order_once(con, found, sensor):
    orders = risk.risk_summary(con)
    details = risk.production_order_risk(con)
    mine = orders[orders["AUFNR"].isin(details[details["LIFNR"] == sensor]["AUFNR"])]
    shown = fact(found, "orders at risk")
    assert text.money(mine["value_at_risk"].sum()) in shown.text
    assert shown.rows["Value at risk"].sum() == pytest.approx(mine["value_at_risk"].sum())


def test_an_at_risk_supplier_has_delivery_and_quality_facts(con):
    for vendor in risk.production_order_risk(con)["LIFNR"].unique():
        topics = {f.topic for f in brief.facts(con, vendor)}
        assert {"orders at risk", "delivery", "quality"} <= topics


def test_every_kind_of_supplier_gets_facts_without_gaps(con):
    """One supplier per category, plus every contract status."""
    vendors = con.execute("""
        SELECT min(LIFNR) FROM vendor_facts GROUP BY category
        UNION SELECT min(LIFNR) FROM vendor_facts GROUP BY contract_status
    """).fetchall()
    for (vendor,) in vendors:
        for one in brief.facts(con, vendor):
            assert "–" not in one.text and "nan" not in one.text.lower().split(), one.text
            assert list(one.rows.columns) == list(one.units) and len(one.rows) <= one.total_rows


# -------------------------------------------------------------------- the check


def test_a_brief_from_the_facts_passes(found, good):
    assert brief.check(good, found) == []


@pytest.mark.parametrize(
    "point, reason",
    [
        ("Ask for a 5% price cut. [{spend}]", "5% is not in the facts"),
        ("Offer $50M of spend next year. [{spend}]", "$50M is not in the facts"),
        ("Deliver within 30 days. [{spend}]", "30 is not in the facts"),
        ("Cut the delay by half. [{delivery}]", "half is not in the facts"),
        ("Sign with three suppliers. [{delivery}]", "three is not in the facts"),
        ("Ask for a contract.", "cites no fact"),
        ("Ask for a contract. [F99]", "F99 does not exist"),
    ],
)
def test_a_point_without_support_is_rejected(found, good, point, reason):
    ids = {topic: fact(found, topic).id for topic in ("spend", "delivery")}
    problems = brief.check(with_point(good, point.format(**ids)), found)
    assert len(problems) == 1 and reason in problems[0] and "suggested asks" in problems[0]


def test_a_right_number_with_the_wrong_source_is_rejected(found, good):
    spend, delivery = fact(found, "spend"), fact(found, "delivery")
    amount = next(w for w in spend.text.split() if w.startswith("$"))
    assert brief.check(with_point(good, f"We spend {amount}. [{delivery.id}]"), found)
    assert not brief.check(with_point(good, f"We spend {amount}. [{spend.id}]"), found)
    assert not brief.check(
        with_point(good, f"We spend {amount}. [{delivery.id}][{spend.id}]"), found
    )


def test_an_empty_section_is_rejected(found, good):
    problems = brief.check(good.model_copy(update={"risks": []}), found)
    assert problems[0] == "The section risks is empty."


def test_an_at_risk_supplier_needs_delivery_and_quality_in_the_brief(found, good):
    quiet = good.model_copy(
        update={name: [f"There is no contract. [{fact(found, 'contract').id}]"]
                for name in ("risks", "talking_points")}
    )  # fmt: skip
    problems = brief.check(quiet, found)
    assert any("delivery" in p for p in problems) and any("quality" in p for p in problems)


# -------------------------------------------------------------------- the loop


def scripted(*replies) -> FakeLLM:
    left = list(replies)

    def reply(system, messages, schema):
        made = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(made, Exception):
            raise made
        return made

    return FakeLLM(reply)


def test_a_wrong_number_is_sent_back_and_the_new_brief_shows(found, good):
    llm = scripted(with_point(good, f"Ask for a 7% cut. [{found[0].id}]"), good)
    result = brief.write(found, llm)
    assert result.brief == good and result.attempts == 2
    assert "7% is not in the facts" in llm.calls[1][1][-1]["content"]
    assert all(smart for *_, smart in llm.calls), "the brief uses the stronger model"
    used = {f.id for f in result.cited}
    assert used <= {f.id for f in found} and used


def test_without_a_correct_brief_only_the_facts_show(found, good):
    llm = scripted(with_point(good, f"Ask for a 7% cut. [{found[0].id}]"))
    result = brief.write(found, llm)
    assert result.brief is None and len(llm.calls) == 3
    assert "not showing" in result.message and result.facts == found


def test_a_provider_error_is_a_calm_message(found):
    result = brief.write(found, scripted(LLMError("The AI provider is busy.")))
    assert result.brief is None and result.message == "The AI provider is busy."


def test_the_llm_sees_formatted_facts_only(found, good):
    llm = scripted(good)
    brief.write(found, llm)
    sent = json.loads(llm.calls[0][1][0]["content"].partition("\n")[2])
    assert [f["id"] for f in sent] == [f.id for f in found]
    assert set(sent[0]) == {"id", "topic", "fact"}
