"""The Analyst page in the real app, with the reference plans instead of a provider."""

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml
from streamlit.testing.v1 import AppTest

from ai import agent, feedback, llm
from ai.llm import FakeLLM
from ai.plan import Explanation
from ai.saved import QUESTIONS as SUGGESTED
from data import gen
from engine import risk, scores
from eval import reference
from tests.conftest import DATES
from ui import limits, text

QUESTIONS = yaml.safe_load(Path("eval/questions.yaml").read_text(encoding="utf-8"))["questions"]
AT_RISK = "Which production orders next month are at risk, and why?"


@pytest.fixture(scope="module")
def app_data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("app")
    gen.write(DATES[0], folder)
    return folder


@pytest.fixture
def model():
    return reference.fake_llm(QUESTIONS)


@pytest.fixture
def app(app_data, monkeypatch, model, tmp_path):
    monkeypatch.setattr(gen, "RAW_DIR", app_data)
    monkeypatch.setattr(llm, "from_env", lambda: model)
    monkeypatch.setattr(feedback, "LOG", tmp_path / "feedback.jsonl")
    return open_app()


@pytest.fixture(autouse=True)
def no_questions_yet_today():
    """The daily count is shared by every session of a process, so each test starts at 0."""
    limits._today().update(day=None, count=0)


def open_app():
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    app.switch_page("views/analyst.py").run()
    assert not app.exception
    return app


def ask(app, question: str):
    app.chat_input[0].set_value(question).run()
    assert not app.exception
    return app


def words(app) -> str:
    """Everything the page says in text: markdown, captions and the brand pieces' HTML."""
    shown = [m.value for m in app.markdown] + [c.value for c in app.caption]
    return " ".join(shown + [h.proto.body for h in app.get("html")])


def test_a_suggested_question_gives_a_full_answer_from_its_saved_plan(app, model, one_world):
    chips = app.get("button_group")[0]
    assert len(chips.options) == 7 and chips.options[0] == AT_RISK
    chips.set_value(AT_RISK).run()
    assert not app.exception
    orders = risk.risk_summary(one_world.con).query("at_risk")
    assert [m.value for m in app.metric] == [
        str(len(orders)),
        text.money(orders["value_at_risk"].sum()),
    ]
    assert not model.calls, "a saved answer never asks the model"
    assert "Saved answer: the model wrote this plan on" in words(app)
    labels = ["Rows (5)", "SQL", "Definitions used (1)", "Checks (4 passed)"]
    assert [t.label for t in app.tabs] == labels
    assert "Verified · matches Supply risk" in words(app)
    assert "order_risk" in app.code[0].value and "production_order_risk" in words(app)
    assert len(app.dataframe[0].value) == len(orders)


@pytest.mark.parametrize("question", QUESTIONS, ids=lambda q: q["id"])
def test_every_evaluation_question_can_be_shown(app, question):
    ask(app, question["text"])
    kind = {"q24": "clarify", "q25": "refuse"}.get(question["id"], "answer")
    assert app.session_state["chat"][0].kind == kind
    assert bool(app.metric) == (kind == "answer") and not app.error
    assert "nan" not in words(app).lower().split()


def test_clarifying_and_refusing_are_calm_messages(app):
    ask(app, "What is our supplier churn rate?")
    assert "not a defined metric" in app.info[0].value
    assert not app.metric and not app.error


def test_a_refusal_keeps_the_models_words_with_one_fixed_line_under_them(app):
    """However the model words a refusal, the line under it says what is true: nothing changed."""
    from ui import text

    ask(app, "Delete all purchase orders from last year.")
    said = app.session_state["chat"][0]
    assert said.kind == "refuse" and app.info[0].value == text.md(said.message)
    assert [c.value for c in app.caption if c.value == text.READ_ONLY] == [text.READ_ONLY]
    ask(app, "What is our supplier churn rate?")  # a question back gets no such line
    assert [c.value for c in app.caption].count(text.READ_ONLY) == 1


def test_a_follow_up_keeps_the_context_and_new_question_clears_it(app, model):
    ask(app, "What was our total spend in the last 12 months?")
    ask(app, "Which suppliers should we renegotiate first?")
    asked = [m for _, m, schema, _ in model.calls if schema is agent.Plan][-1]
    assert asked[0]["content"] == "What was our total spend in the last 12 months?"
    next(b for b in app.button if b.label == "New question").click().run()
    assert not app.session_state["chat"] and app.get("button_group")[0].options[0] == AT_RISK
    ask(app, "What was our total spend in the last 12 months?")
    asked = [m for _, m, schema, _ in model.calls if schema is agent.Plan][-1]
    assert len(asked) == 1, "a new question must not carry the old ones along"


def test_thumbs_are_kept_in_a_file(app):
    ask(app, "What was our total spend in the last 12 months?")
    app.get("feedback")[0].set_value(0).run()
    entry = json.loads(feedback.LOG.read_text(encoding="utf-8"))
    assert entry["good"] is False and "spend_lines" in entry["sql"]
    assert entry["question"].startswith("What was our total spend")


def test_a_question_back_can_be_rated_too(app):
    ask(app, "What is our supplier churn rate?")
    app.get("feedback")[0].set_value(1).run()
    entry = json.loads(feedback.LOG.read_text(encoding="utf-8"))
    assert entry["good"] is True and entry["kind"] == "clarify"


def test_rows_open_drawers_and_show_their_total(app, one_world):
    ask(app, AT_RISK)
    rows = app.session_state["chat"][0].rows
    orders = risk.risk_summary(one_world.con).query("at_risk")
    total = text.md(f"**Total** · Value at risk {text.money(orders['value_at_risk'].sum())}")
    assert total in words(app)
    assert set(app.dataframe[0].value["open"]) == {"Open"} and len(rows) == len(orders)
    header = json.loads(app.dataframe[0].proto.columns)["open"]
    assert header["label"] == "Details" and header["help"] == "Open this row in the side panel"


def test_a_row_opens_the_same_drawer_as_the_other_pages(app):
    ask(app, AT_RISK)
    order = app.session_state["chat"][0].rows["AUFNR"].iloc[0]
    app.session_state["drawer"] = ("order", order)
    app.run()
    assert not app.exception and "Why this order is at risk" in words(app)


def open_supplier(app, con):
    vendor = risk.production_order_risk(con)["LIFNR"].mode()[0]
    app.session_state["drawer"] = ("supplier", vendor)
    app.run()
    return vendor


def button(app, label: str):
    return next(b for b in app.button if b.label == label)


def test_write_brief_opens_a_brief_with_its_sources(app, one_world):
    vendor = open_supplier(app, one_world.con)
    button(app, "Write brief").click().run()
    assert not app.exception
    shown = words(app)
    assert "Walk away position" in shown and "Talking points" in shown
    result = app.session_state["briefs"]["results"][vendor]
    assert result.brief and len(app.expander) == len(result.cited)
    button(app, "Back to supplier").click().run()
    assert button(app, "Open brief") and not app.exception


def test_a_failed_rewrite_keeps_the_good_brief(app, one_world, monkeypatch):
    def busy(system, messages, schema):
        raise llm.LLMError("The AI provider is busy.")

    open_supplier(app, one_world.con)
    button(app, "Write brief").click().run()
    monkeypatch.setattr(llm, "from_env", lambda: FakeLLM(busy))
    button(app, "Write it again").click().run()
    assert not app.exception and "Talking points" in words(app)
    assert "busy" in app.info[0].value and "from before" in app.info[0].value


def test_a_failed_first_brief_shows_the_facts_and_can_be_tried_again(
    app, one_world, monkeypatch, model
):
    def busy(system, messages, schema):
        raise llm.LLMError("The AI provider is busy.")

    monkeypatch.setattr(llm, "from_env", lambda: FakeLLM(busy))
    vendor = open_supplier(app, one_world.con)
    button(app, "Write brief").click().run()
    assert "busy" in app.info[0].value and len(app.expander) > 10
    button(app, "Back to supplier").click().run()
    assert button(app, "Write brief"), "there is no brief to open yet"
    monkeypatch.setattr(llm, "from_env", lambda: model)
    button(app, "Write brief").click().run()
    assert app.session_state["briefs"]["results"][vendor].brief and not app.exception


def test_without_a_key_the_brief_button_says_why(app, one_world, monkeypatch):
    def no_key():
        raise llm.NoKey("The AI analyst needs ANTHROPIC_API_KEY in the .env file.")

    monkeypatch.setattr(llm, "from_env", no_key)
    open_supplier(app, one_world.con)
    assert button(app, "Write brief").disabled
    assert "ANTHROPIC_API_KEY" in button(app, "Write brief").help


def test_without_a_key_suggested_questions_work_and_typed_ones_explain(app, monkeypatch):
    def no_key():
        raise llm.NoKey("The AI analyst needs ANTHROPIC_API_KEY in the .env file.")

    monkeypatch.setattr(llm, "from_env", no_key)
    app.run()
    assert not app.exception and not app.info and not app.chat_input[0].disabled
    app.get("button_group")[0].set_value(AT_RISK).run()
    assert app.metric and "Verified · matches Supply risk" in words(app)
    ask(app, "What was our total spend in the last 12 months?")
    assert app.info[0].value == limits.NO_KEY and "Live questions are off" in limits.NO_KEY
    offered = app.get("button_group")[-1]
    assert AT_RISK not in offered.options and len(offered.options) == len(SUGGESTED) - 1


def test_an_answer_that_cannot_be_given_says_so(app, monkeypatch):
    def nonsense(system, messages, schema):
        plan = reference.PLANS["q01"].model_copy(update={"sql": "SELECT x FROM nowhere"})
        return Explanation(text="") if schema is Explanation else plan

    monkeypatch.setattr(llm, "from_env", lambda: FakeLLM(nonsense))
    ask(app, "What did we spend?")
    assert "can't answer that reliably" in app.info[0].value and not app.metric


# -------------------------------------------------------------------- caps for the public demo

SPEND = "What was our total spend in the last 12 months?"


def plans_asked(model) -> int:
    return sum(schema is agent.Plan for _, _, schema, _ in model.calls)


def test_typed_questions_stop_at_the_session_cap(app, model, monkeypatch):
    monkeypatch.setenv("ANALYST_SESSION_CAP", "2")
    for _ in range(3):
        ask(app, SPEND)
    assert plans_asked(model) == 2
    assert app.info[0].value.startswith("2 of 2 questions used in this session.")
    offered = app.get("button_group")[-1]
    assert offered.options == SUGGESTED, "nothing suggested was asked yet"
    offered.set_value(AT_RISK).run()
    assert not app.exception and app.session_state["chat"][-1].kind == "answer"
    assert plans_asked(model) == 2, "suggested questions stay free after the cap"


def test_new_question_does_not_reset_the_session_cap(app, model, monkeypatch):
    monkeypatch.setenv("ANALYST_SESSION_CAP", "1")
    ask(app, SPEND)
    button(app, "New question").click().run()
    ask(app, SPEND)
    assert plans_asked(model) == 1 and "1 of 1 questions" in app.info[0].value


def test_follow_up_chips_count_as_questions(app, model, monkeypatch):
    monkeypatch.setenv("ANALYST_SESSION_CAP", "1")
    ask(app, SPEND)
    chips = app.get("button_group")[-1]
    chips.set_value(chips.options[0]).run()
    assert plans_asked(model) == 1 and app.session_state["chat"][-1].kind == "limit"


def test_the_daily_cap_is_shared_by_every_session(app, model, monkeypatch):
    monkeypatch.setenv("ANALYST_DAILY_CAP", "1")
    ask(app, SPEND)
    other = ask(open_app(), SPEND)  # a second visitor, with a session of their own
    assert plans_asked(model) == 1
    assert other.info[0].value.startswith("1 of 1 questions used today across the demo.")
    assert limits.used_today() == 1


def test_the_daily_count_starts_again_the_next_day(app, model, monkeypatch):
    monkeypatch.setenv("ANALYST_DAILY_CAP", "1")
    yesterday = limits._today()
    yesterday.update(day=date.today() - timedelta(days=1), count=1)
    ask(app, SPEND)
    assert plans_asked(model) == 1 and app.session_state["chat"][-1].kind == "answer"


def test_a_typed_suggested_question_is_served_saved_and_free(app, model, monkeypatch):
    monkeypatch.setenv("ANALYST_SESSION_CAP", "0")
    ask(app, f"  {SUGGESTED[1]} ")
    assert app.session_state["chat"][-1].kind == "answer" and not model.calls


def test_a_cap_of_zero_turns_typed_questions_off(app, model, monkeypatch):
    monkeypatch.setenv("ANALYST_DAILY_CAP", "0")
    ask(app, SPEND)
    assert not model.calls and app.info[0].value == limits.OFF


def test_a_brief_counts_against_the_caps(app, model, one_world, monkeypatch):
    monkeypatch.setenv("ANALYST_SESSION_CAP", "1")
    ask(app, SPEND)
    open_supplier(app, one_world.con)
    button(app, "Write brief").click().run()
    assert not app.exception and "1 of 1 questions" in app.info[0].value
    assert not any(schema is reference.Brief for _, _, schema, _ in model.calls)


@pytest.mark.parametrize(("value", "cap"), [("", 15), ("abc", 15), ("-3", 0), ("4", 4)])
def test_caps_come_from_the_settings(monkeypatch, value, cap):
    monkeypatch.setenv("ANALYST_SESSION_CAP", value)
    assert limits.session_cap() == cap


def test_clearing_the_cache_does_not_reset_the_daily_count(app, model, monkeypatch):
    import streamlit as st

    monkeypatch.setenv("ANALYST_DAILY_CAP", "1")
    ask(app, SPEND)
    st.cache_resource.clear()  # what any browser can ask the server for
    other = ask(open_app(), SPEND)
    assert plans_asked(model) == 1 and other.session_state["chat"][-1].kind == "limit"


def test_a_question_is_at_most_a_few_hundred_characters(app):
    assert app.chat_input[0].proto.max_chars == limits.MAX_CHARS


def brief_asked(model) -> bool:
    return any(schema is reference.Brief for _, _, schema, _ in model.calls)


def test_write_a_brief_from_an_order_writes_it(app, model, one_world):
    order = risk.risk_summary(one_world.con).query("at_risk")["AUFNR"].iloc[0]
    app.session_state["drawer"] = ("order", order)
    app.run()
    button(app, "Write a brief").click().run()
    assert not app.exception and brief_asked(model) and "Talking points" in words(app)


def test_the_suppliers_page_button_writes_a_brief(app, model):
    app.switch_page("views/suppliers.py").run()
    next(b for b in app.button if b.label.startswith("Write a brief for")).click().run()
    assert not app.exception and brief_asked(model) and "Talking points" in words(app)


def test_without_a_key_the_brief_buttons_are_off(app, one_world, monkeypatch):
    def no_key():
        raise llm.NoKey("The AI analyst needs ANTHROPIC_API_KEY in the .env file.")

    monkeypatch.setattr(llm, "from_env", no_key)
    app.switch_page("views/suppliers.py").run()
    first = next(b for b in app.button if b.label.startswith("Write a brief for"))
    assert first.disabled and "ANTHROPIC_API_KEY" in first.help


def brief_card(app, model):
    app.switch_page("views/suppliers.py").run()
    next(b for b in app.button if b.label.startswith("Write a brief for")).click().run()
    assert not app.exception and brief_asked(model)
    return " ".join(str(h.proto.body) for h in app.get("html"))


def test_a_checked_brief_is_a_card_with_numbers_checked_copy_email_and_workbook(app, model):
    shown = brief_card(app, model)
    assert "Numbers checked" in shown
    email = next(b for b in app.get("link_button") if b.proto.label == "Open as email")
    assert email.proto.url.startswith("mailto:?subject=Brief%3A%20")
    assert "%5BF" not in email.proto.url  # no [F3] marks in the email
    assert any(b.label == "Add to workbook" for b in app.button)
    assert any("Supplier brief:" in c.value and "[F" not in c.value for c in app.code)


def test_numbers_checked_needs_the_check_to_pass_again_now(app, model, monkeypatch):
    from ai import brief

    brief_card(app, model)
    (lifnr,) = app.session_state["briefs"]["results"]
    monkeypatch.setattr(brief, "check", lambda written, found: ["a number moved"])
    app.session_state["drawer"] = ("brief", lifnr)  # open the written brief again
    app.run()
    assert not app.exception
    shown = " ".join(str(h.proto.body) for h in app.get("html"))
    assert "Supplier brief" in shown and "Numbers checked" not in shown


def test_the_plain_brief_and_its_rows_keep_their_sources(one_world):
    from ai import brief
    from ui import drawers

    lifnr = risk.production_order_risk(one_world.con)["LIFNR"].mode()[0]
    found = brief.facts(one_world.con, lifnr)
    written = reference.brief_from(json.loads(brief.as_json(found)))
    plain = drawers.plain_brief("Supplier X", written, found)
    assert "[F" not in plain
    assert all(fact.text in plain for fact in brief.Result(found, written).cited)
    rows = drawers.brief_rows(written, found)
    assert list(rows.columns) == ["Section", "Point", "Sources"] and rows["Sources"].all()


def test_a_saved_answer_says_it_made_no_live_call(app, model):
    app.get("button_group")[0].set_value(AT_RISK).run()
    assert not model.calls and text.SAVED_NO_CALL in words(app)
    assert " tokens" not in words(app)


def test_a_live_answer_shows_its_time_model_tokens_and_cost(app, model, monkeypatch):
    """The stand-in model reports tokens like the OpenAI one; the line adds up this answer's."""
    last = llm._Last()

    def reply_with_tokens(system, messages, schema, smart=False):
        last.tokens = llm.Tokens("gpt-5.4-mini-2026-03-17", 1200, 1800, 120)
        return model.reply(system, messages, schema)

    monkeypatch.setattr(model, "last", last, raising=False)
    monkeypatch.setattr(model, "ask", reply_with_tokens)
    ask(app, "What was our total spend in the last 12 months?")
    answer = app.session_state["chat"][0]
    calls = answer.spent.tokens // 3120
    assert answer.spent.model == "gpt-5.4-mini" and calls >= 1
    assert text.spent(answer.spent) in words(app) and answer.spent.usd > 0
    assert text.SAVED_NO_CALL not in words(app)


# -------------------------------------------------------------------- when the provider fails


def _provider_error(kind: str):
    from unittest.mock import MagicMock

    import openai

    response = MagicMock(status_code=500 if kind == "error" else 429)
    return {
        "error": lambda: openai.InternalServerError("detail", response=response, body=None),
        "timeout": lambda: openai.APITimeoutError(request=MagicMock()),
        "rate limit": lambda: openai.RateLimitError("detail", response=response, body=None),
    }[kind]()


@pytest.mark.parametrize(
    ("kind", "said"),
    [("error", "returned an error (500)"), ("timeout", "took too long"),
     ("rate limit", "busy or the usage limit")],
)  # fmt: skip
def test_a_provider_failure_is_one_calm_line_and_the_rest_of_the_app_works(
    app, monkeypatch, kind, said
):
    from types import SimpleNamespace

    def parse(**_):
        raise _provider_error(kind)

    failing = llm.OpenAILLM({"fast": "small", "smart": "large"},
                            SimpleNamespace(responses=SimpleNamespace(parse=parse)))  # fmt: skip
    monkeypatch.setattr(llm, "from_env", lambda: failing)
    ask(app, "What was our total spend in the last 12 months?")
    assert len(app.info) == 1 and said in app.info[0].value and "detail" not in app.info[0].value
    assert not app.metric and not app.error and not app.exception
    next(b for b in app.button if b.label == "New question").click().run()
    app.get("button_group")[0].set_value(AT_RISK).run()  # a saved answer needs no provider
    assert app.metric and "Verified · matches Supply risk" in words(app)
    for page in ("views/supply_risk.py", "views/data_health.py"):
        app.switch_page(page).run()
        assert not app.exception and app.metric, page


def test_an_answer_says_what_the_score_is_out_of(app, one_world):
    """The negotiation priority score is 0 to 100: the headline card reads "74.6 of 100" and the
    table's header says "(0 to 100)", with the definition as its help."""
    ask(app, "Which suppliers should we renegotiate first?")
    top = scores.negotiation_priority(one_world.con).iloc[0]["score"]
    assert ("Score", f"{top:.1f} of 100") in [(m.label, m.value) for m in app.metric]
    header = json.loads(app.dataframe[0].proto.columns)["negotiation_priority"]
    assert header["label"] == "Score (0 to 100)" and header["help"].startswith("0 to 100 score")


def test_a_column_with_one_value_in_every_row_is_said_once_above_the_table(app):
    """The five orders at risk are all one vehicle: the table says it once and keeps its room for
    the supplier names. The CSV and Sheets keep the column."""
    ask(app, AT_RISK)
    said = [c.value for c in app.caption if c.value.startswith("In every row:")]
    assert said == ["In every row: Material VEHC-0004 · Material name Kestrova Pallas SUV long "
                    "range AWD"]  # fmt: skip
