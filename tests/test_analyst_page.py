"""The Analyst page in the real app, with the reference plans instead of a provider."""

import json
from pathlib import Path

import pytest
import yaml
from streamlit.testing.v1 import AppTest

from ai import agent, feedback, llm
from ai.llm import FakeLLM
from ai.plan import Explanation
from data import gen
from engine import risk
from eval import reference
from tests.conftest import DATES
from ui import text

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


def test_a_suggested_question_gives_a_full_answer(app, one_world):
    chips = app.get("button_group")[0]
    assert len(chips.options) == 6 and chips.options[0] == AT_RISK
    chips.set_value(AT_RISK).run()
    assert not app.exception
    orders = risk.risk_summary(one_world.con).query("at_risk")
    shown = {m.label: m.value for m in app.metric}
    assert shown == {
        "Orders at risk": str(len(orders)),
        "Value at risk": text.money(orders["value_at_risk"].sum()),
    }
    assert "period: next 30 days" in words(app)
    labels = ["Rows (5)", "SQL", "Definitions used (1)", "Checks"]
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


def test_without_a_key_the_page_explains_and_does_not_break(app, monkeypatch):
    def no_key():
        raise llm.NoKey("The AI analyst needs ANTHROPIC_API_KEY in the .env file.")

    monkeypatch.setattr(llm, "from_env", no_key)
    app.run()
    assert not app.exception and "ANTHROPIC_API_KEY" in app.info[0].value
    assert app.chat_input[0].disabled


def test_an_answer_that_cannot_be_given_says_so(app, monkeypatch):
    def nonsense(system, messages, schema):
        plan = reference.PLANS["q01"].model_copy(update={"sql": "SELECT x FROM nowhere"})
        return Explanation(text="") if schema is Explanation else plan

    monkeypatch.setattr(llm, "from_env", lambda: FakeLLM(nonsense))
    ask(app, "What did we spend?")
    assert "can't answer that reliably" in app.info[0].value and not app.metric
