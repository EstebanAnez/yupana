"""Numbers a supply chain person would check: one money rule, a change between two rates in
points, suppliers counted as suppliers, follow ups not asked already, and answer tables that show
every supplier name whole at 1280 pixels."""

import importlib

import pandas as pd
import pytest

from ai import agent, checks, grounding, guard, saved
from ai.plan import Column, Headline, Plan
from data import gen
from ui import text

DROP, DUPLICATES, SAVINGS = saved.QUESTIONS[4], saved.QUESTIONS[5], saved.QUESTIONS[2]


@pytest.fixture(scope="module")
def analyst(one_world):
    """The Analyst page module. Importing it runs the page once, so it reads the test's own data,
    not data/raw, which a fresh checkout (CI) does not have."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(gen, "RAW_DIR", one_world.raw_dir)
        return importlib.import_module("views.analyst")


@pytest.fixture(scope="module")
def entries():
    return saved.load()


@pytest.mark.parametrize(
    "value, shown",
    [(4_465_154, "$4.47M"), (44_812, "$44.8K"), (762_275_531, "$762M"), (61_981_510, "$62.0M"),
     (858_400, "$858K"), (11_925_453, "$11.9M"), (930, "$930"), (-4_534_000, "-$4.53M"),
     (999_960, "$1.00M")],
)  # fmt: skip
def test_money_has_one_rule_for_cards_headlines_and_sentences(value, shown):
    """A headline said $4.5M and the sentence under it $4.53M, for one number."""
    assert text.money(value) == text.money3(value) == shown


@pytest.mark.parametrize(
    "change, shown",
    [(-0.25, "−25 pts"), (0.031, "+3.1 pts"), (-0.0676, "−6.8 pts"), (0.0, "0 pts"),
     (float("nan"), "–")],
)  # fmt: skip
def test_a_change_between_two_rates_reads_in_points(change, shown):
    """95.0% to 70.0% is 25 points down. A 25% drop of 95% would be 71.25%."""
    assert text.points(change) == shown


def _plan(sql: str, columns: list[tuple[str, str]]) -> Plan:
    return Plan(action="answer", metrics=["on_time_trend"], filters=[], group_by="supplier",
                period="last 90 days", sql=sql, columns=[Column(name=n, label=n, unit=u)
                                                         for n, u in columns],
                headlines=[], message="", follow_ups=[])  # fmt: skip


@pytest.mark.parametrize(
    "sql, columns, points",
    [
        ("SELECT vendor_name, on_time_change FROM vendor_facts ORDER BY on_time_change LIMIT 1",
         [("vendor_name", "text"), ("on_time_change", "percent")], {"on_time_change"}),
        ("SELECT vendor_name, round(on_time_recent - on_time_before, 3) AS fell FROM vendor_facts",
         [("vendor_name", "text"), ("fell", "percent")], {"fell"}),
        ("SELECT vendor_name, price_trend_12m, on_time_recent FROM vendor_facts",
         [("vendor_name", "text"), ("price_trend_12m", "percent"), ("on_time_recent", "percent")],
         set()),
        ("SELECT vendor_name, lead_time_recent / lead_time_before - 1 AS longer FROM vendor_facts",
         [("vendor_name", "text"), ("longer", "percent")], set()),
    ],
)  # fmt: skip
def test_point_changes_are_found_from_the_query(sql, columns, points):
    """A rate minus a rate is in points; a percent change of one amount stays a percent."""
    assert checks.point_changes(_plan(sql, columns), guard.check(sql)) == points


@pytest.mark.parametrize(
    "sql, columns, scores",
    [
        ("SELECT vendor_name, negotiation_priority FROM vendor_facts",
         [("vendor_name", "text"), ("negotiation_priority", "points")], {"negotiation_priority"}),
        ("SELECT vendor_name, round(negotiation_priority, 1) AS score FROM vendor_facts",
         [("vendor_name", "text"), ("score", "number")], {"score"}),
        ("SELECT max(negotiation_priority) AS top FROM vendor_facts", [("top", "points")],
         {"top"}),
        ("SELECT sum(negotiation_priority) AS total FROM vendor_facts", [("total", "points")],
         set()),
        ("SELECT vendor_name, negotiation_rank FROM vendor_facts",
         [("vendor_name", "text"), ("negotiation_rank", "count")], set()),
    ],
)  # fmt: skip
def test_a_0_to_100_score_is_found_from_the_query(sql, columns, scores):
    """negotiation_priority is 0 to 100 in data/metrics.yaml, so it says so: "74.6 of 100". Its
    sum is no score, and a rank is not one."""
    assert checks.scores_out_of_100() == {"negotiation_priority"}
    assert checks.out_of_100(_plan(sql, columns), guard.check(sql)) == scores


def test_a_score_says_what_it_is_out_of():
    assert agent.show(74.649, "of 100") == "74.6 of 100"


def test_the_saved_drop_answer_says_points_and_keeps_its_value(one_world, entries):
    result = saved.replay(entries[DROP], one_world.con)
    assert result.headlines == [("Largest drop", "−25 pts")]
    assert agent.lead(result).endswith("Orisento at −25 pts.")
    assert agent.headline_value(result.plan.headlines[0], result.rows) == pytest.approx(-0.25)


def test_duplicate_records_are_not_counted_as_suppliers(one_world, entries):
    """One supplier entered twice read "Duplicate suppliers 2"."""
    result = saved.replay(entries[DUPLICATES], one_world.con)
    assert result.headlines == [("Supplier entered twice", "1 (2 records)")]
    lead = agent.lead(result)
    assert lead.startswith("1 supplier entered twice (2 records): Halvorsen Castworks Inc. and ")
    assert "months" not in lead, "the vendor master has no period"
    assert agent.headline_value(result.plan.headlines[0], result.rows) == 2, "graded as before"


@pytest.mark.parametrize("question", saved.QUESTIONS)
def test_every_saved_answer_passes_its_own_checks(one_world, entries, question):
    """A judge opened Checks on the on time drop and the duplicate supplier answers and read
    "Needs review": "-25 pts" was looked for as 25 among rates of -0.25, and "entered twice" was
    taken for a comparison."""
    result = saved.replay(entries[question], one_world.con)
    wrong = grounding.unsupported(result.explanation, *agent._allowed(result))
    assert agent.grounded(result), wrong


def test_twice_as_much_is_still_a_comparison_to_check():
    assert grounding.unsupported("1 supplier entered twice (2 records)", plain=[1, 2]) == []
    assert grounding.unsupported("Orisento is twice as late", plain=[]) == ["twice"]


def test_a_count_of_different_suppliers_keeps_its_words(one_world):
    rows = pd.DataFrame({"LIFNR": ["100215", "100453"], "spend": [1.0, 2.0]})
    plan = _plan("SELECT 1", [("LIFNR", "text"), ("spend", "usd")])
    plan.headlines = [Headline(label="Suppliers", column="LIFNR", how="count")]
    assert agent.suppliers_counted(one_world.con, plan, rows) == {}


@pytest.mark.parametrize("question", saved.QUESTIONS)
def test_a_money_headline_and_its_sentence_show_the_same_figure(one_world, entries, question):
    result = saved.replay(entries[question], one_world.con)
    lead = agent.lead(result)
    for label, value in result.headlines:
        if value.startswith("$"):
            assert value in lead, f"{label} {value} and the sentence: {lead}"


def _said(question: str, kind: str, follow_ups: list[str]) -> agent.Answer:
    plan = Plan(action="answer" if kind == "answer" else kind, metrics=[], filters=[],
                group_by="", period="", sql="", columns=[], headlines=[], message="",
                follow_ups=follow_ups)  # fmt: skip
    return agent.Answer(question, kind, plan=plan)


def test_ask_next_never_offers_the_question_just_asked_or_one_declined(analyst):
    chat = [
        _said("Delete the duplicate supplier", "refuse", ["Show duplicate suppliers"]),
        _said("How are we doing?", "clarify", ["Top suppliers by spend"]),
        _said("Which supplier's on time delivery dropped the most?", "answer",
              ["which supplier's on-time delivery dropped the most", "delete the duplicate "
               "supplier!", "How are we doing", "Which suppliers had the biggest drops?",
               "Which suppliers had the biggest drops?"]),
    ]  # fmt: skip
    assert analyst.fresh_follow_ups(chat) == ["Which suppliers had the biggest drops?"]


def test_the_tour_answer_shows_every_supplier_whole_without_scrolling_at_1280(
    analyst, one_world, entries
):
    """Checked in Chromium at 1280 and 1440 too: no sideways scroll, every name readable."""
    result = saved.replay(entries[saved.QUESTIONS[0]], one_world.con)
    shown, labels = analyst._frame(result)
    once = analyst._same_everywhere(shown)
    assert once == ["MATNR", "MATNR_name"], "one vehicle: said once above the rows"
    rest = shown.drop(columns=once)
    room = analyst.TABLE_WIDTH - analyst.OPEN_WIDTH
    widths, wrap = analyst._layout(rest, labels, room)
    assert wrap and sum(widths.values()) <= room
    assert widths["suppliers"] >= analyst._wrapped(rest, labels, "suppliers", 3), "never cut"
    assert widths["suppliers"] == max(widths[n] for n in rest if n != "reasons"), "the largest"
    for code in ("AUFNR", "GSTRP", "value_at_risk"):
        assert widths[code] == analyst._one_line(rest, labels, code), "IDs and numbers stay small"


def test_a_table_that_fits_keeps_one_line_rows(analyst):
    rows = pd.DataFrame({"LIFNR": ["100215"], "vendor_name": ["Halvorsen Castworks Inc."],
                         "spend": [23_499_912.0]})  # fmt: skip
    labels = {"LIFNR": "Supplier", "vendor_name": "Supplier name", "spend": "Spend"}
    assert analyst._layout(rows, labels, analyst.TABLE_WIDTH) == ({}, False)
    assert analyst._same_everywhere(rows) == [], "one row repeats nothing"


def test_the_order_drawer_gives_the_on_time_change_in_points():
    from ui import drawers

    supplier = {"on_time": {"on_time_before": 0.95, "on_time_recent": 0.70}}
    assert drawers.reason_text("late_supplier", supplier, None) == "on time 95% → 70% (−25 pts)"
    supplier = {"on_time": {"on_time_before": float("nan"), "on_time_recent": 0.70}}
    assert drawers.reason_text("late_supplier", supplier, None) == "on time – → 70%"


def test_the_brief_fact_gives_the_on_time_change_in_points(one_world):
    from ai import brief

    orisento = one_world.con.sql(
        "SELECT LIFNR FROM clean_vendors WHERE NAME1 LIKE 'Orisento%'"
    ).fetchall()[0][0]
    delivery = [f.text for f in brief.facts(one_world.con, orisento) if f.topic == "delivery"]
    assert delivery and "fell from 95% to 70%, −25 pts" in delivery[0]
