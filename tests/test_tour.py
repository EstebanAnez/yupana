"""The 60 second tour: its sentences quote the engine, and it runs end to end with no API key."""

import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import settings
from ai import llm
from data import gen
from sheets import client as sheets_client
from sheets import export
from tests.conftest import DATES
from ui import brand, queries, text, tour
from ui.queries import Filters

NOT_SET_UP = "Google Sheets is not set up yet: no service account key."


@pytest.fixture(scope="module")
def con(one_world):
    return one_world.con


def facts(con, monkeypatch, missing: str = ""):
    monkeypatch.setattr(sheets_client, "missing", lambda: missing)
    health = queries.data_health(con, Filters())
    risk = queries.supply_risk(con, Filters())
    found = tour.facts_from(health, risk, lambda lifnr: len(queries.brief_facts(con, lifnr)))
    return found, health, risk


def test_four_steps_in_the_demo_order(con, monkeypatch):
    steps = tour.steps(facts(con, monkeypatch)[0])
    assert [s.name for s in steps] == list(brand.STEPS)
    assert [s.page for s in steps[:3]] == ["Data health", "Supply risk", "Analyst"]
    assert steps[-1].next_label == "Finish tour"


def test_the_sentences_quote_the_engine(con, monkeypatch):
    found, health, risk = facts(con, monkeypatch)
    check, find, explain, hand_off = (s.body for s in tour.steps(found))
    merged = health["rank"].iloc[0]
    assert check == (
        "One supplier is entered twice, so its spend looks split in two. Merged, it's your "
        f"#{merged['rank_after']} supplier, with {text.money3(merged['spend_after'])}."
    )
    assert "#4 supplier, with $45.0M." in check  # the numbers of the README, Dec 20, 2026
    orders, value = len(risk["orders"]), text.money3(risk["value_at_risk"])
    assert find.startswith(f"{orders} of {risk['orders_in_horizon']} orders")
    assert value in find and "Orisento" in find
    assert find.endswith(". In the panel: one order, and exactly why it's short.")
    assert explain == (
        "The AI only plans the query. The numbers come from the data, and the gold Verified "
        "badge appears only when they match the risk page."
    )
    assert hand_off.startswith(f"{len(export.ORDER)} tabs on live formulas")


def test_without_sheets_the_hand_off_is_the_main_suppliers_brief(con, monkeypatch):
    found, _, risk = facts(con, monkeypatch, missing=NOT_SET_UP)
    step = tour.steps(found)[-1]
    assert step.page == "Suppliers"
    assert found["lifnr"] in risk["suppliers_involved"]
    assert f"{found['brief_facts']} facts on Orisento" in step.body
    assert found["brief_facts"] == len(queries.brief_facts(con, found["lifnr"]))


@pytest.mark.parametrize("missing", ["", NOT_SET_UP])
def test_the_copy_follows_the_voice_rules(con, monkeypatch, missing):
    """A headline is one sentence; a body at most two (step 1 and step 3 explain in two, Dec 23);
    every sentence under 20 words, none shouting."""
    for step in tour.steps(facts(con, monkeypatch, missing)[0]):
        for words, most in ((step.headline, 1), (step.body, 2)):
            said = re.split(r"(?<=[.?]) (?=[A-Z])", words)
            assert len(said) <= most, f"{most} sentence(s) at most: {words}"
            assert all(len(sentence.split()) < 20 for sentence in said), words
            assert "!" not in words


@pytest.mark.parametrize("missing", ["", NOT_SET_UP])
def test_the_tour_says_no_sql_or_python(con, monkeypatch, missing):
    """For a supply chain person, not an engineer. The Analyst page keeps its SQL tab."""
    for step in tour.steps(facts(con, monkeypatch, missing)[0]):
        for words in (step.headline, step.body, step.intro, step.next_label):
            assert not re.search(r"\b(SQL|Python)\b", words, re.IGNORECASE), words
    assert not re.search(r"\b(SQL|Python)\b", tour.TURN + tour.WHAT + tour.WELCOME_LINE)


# -------------------------------------------------------------------- the real app


@pytest.fixture(scope="module")
def app_data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("app")
    gen.write(DATES[0], folder)
    return folder


def no_key():
    raise llm.NoKey("The AI analyst needs ANTHROPIC_API_KEY in the .env file.")


@pytest.fixture
def app(app_data, monkeypatch):
    """The app with no model key and no Google Sheets."""
    monkeypatch.setattr(gen, "RAW_DIR", app_data)
    monkeypatch.setattr(llm, "from_env", no_key)
    monkeypatch.setattr(sheets_client, "missing", lambda: NOT_SET_UP)
    return AppTest.from_file("../app.py", default_timeout=60)


def click(app, label: str):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception
    return app


TURN = "Your turn:</b> ask anything about this company&#x27;s suppliers, orders or spend."
DONE = "Tour done. Start it again anytime from the sidebar."


def on_the_analyst_with_your_turn(app) -> None:
    """Where every finish lands: the Analyst chat, the line above its chips, the toast."""
    assert not app.exception and "tour" not in app.session_state
    assert app.session_state["yp_page_path"][0] == "analyst"
    bodies = [h.proto.body for h in app.get("html")]
    assert sum(TURN in b for b in bodies) == 1
    chips = app.get("button_group")
    assert chips, "the line sits above question chips"
    assert DONE in [t.value for t in app.toast]


def test_the_tour_runs_end_to_end_with_no_api_key(app):
    app.query_params["tour"] = "1"
    app.run()
    assert not app.exception
    assert app.session_state["tour"] == 1
    assert any(b.label == "Next: what breaks" for b in app.button)
    back = next(b for b in app.button if b.label == "Back")
    assert back.disabled

    click(app, "Next: what breaks")
    assert app.session_state["tour"] == 2
    assert any(b.label == "Next: ask why" for b in app.button)

    click(app, "Next: ask why")
    assert app.session_state["tour"] == 3
    chat = app.session_state["chat"]
    assert chat and chat[-1].question == tour.ASK and chat[-1].kind == "answer"
    assert chat[-1].saved  # the saved answer: no model was asked

    click(app, "Next: hand off")
    assert app.session_state["tour"] == 4
    click(app, "Finish tour")
    assert "tour" not in app.session_state
    assert not any(b.label == "Finish tour" for b in app.button)
    on_the_analyst_with_your_turn(app)


def test_the_url_starts_the_tour_once_and_skip_ends_it(app):
    app.query_params["tour"] = "1"
    app.run()
    labels = [b.label for b in app.button]  # one next button: the tour card's
    assert "Next: what breaks" in labels and "Next: supply risk" not in labels
    click(app, "Skip tour")
    assert "tour" not in app.session_state
    app.run()  # the same session with ?tour=1 still in the URL
    assert "tour" not in app.session_state
    assert any(b.label == "Next: supply risk" for b in app.button), "the page's own is back"
    assert any(b.label == f"Take the {tour.SECONDS} second tour" for b in app.button)


def test_back_returns_to_the_step_before(app):
    app.run()
    click(app, f"Take the {tour.SECONDS} second tour")
    click(app, "Next: what breaks")
    click(app, "Back")
    assert app.session_state["tour"] == 1
    assert any(b.label == "Next: what breaks" for b in app.button)


def test_the_analyst_step_does_not_ask_the_same_question_twice(app):
    app.run()
    click(app, f"Take the {tour.SECONDS} second tour")
    click(app, "Next: what breaks")
    click(app, "Next: ask why")
    click(app, "Back")
    click(app, "Next: ask why")
    assert [a.question for a in app.session_state["chat"]].count(tour.ASK) == 1


def test_with_sheets_set_up_the_hand_off_offers_send_to_sheets(app, monkeypatch):
    monkeypatch.setattr(sheets_client, "missing", lambda: "")
    app.run()
    click(app, f"Take the {tour.SECONDS} second tour")
    for label in ("Next: what breaks", "Next: ask why", "Next: hand off"):
        click(app, label)
    assert app.session_state["tour"] == 4
    assert any(b.label == "Send to Sheets" and b.key == "tour_send" for b in app.button)


@pytest.mark.parametrize("answer", [None, 0, 3])
def test_the_ring_css_is_well_formed(answer):
    css = brand.tour_ring(answer).removeprefix("<style>").removesuffix("</style>")
    assert css.count("{") == css.count("}") and "<" not in css  # st.html drops a broken style
    assert brand.INDIGO_200 in css and ".st-key-yp_say " in css
    assert "*=" not in css, "yp_say_1 must not ring yp_say_12, nor every answer in the chat"
    assert (f".st-key-yp_say_{answer} " in css) == (answer is not None)


def test_away_from_the_step_page_the_sidebar_resumes_the_tour(app):
    app.run()
    click(app, f"Take the {tour.SECONDS} second tour")
    app.switch_page("views/spend.py").run()
    assert not any(b.label == "Next: what breaks" for b in app.button)  # no card off its page
    click(app, "Resume the tour")
    assert app.session_state["tour"] == 1
    assert any(b.label == "Next: what breaks" for b in app.button)


def test_the_drawer_the_tour_opens_carries_its_own_next(app):
    """The order drawer is a dialog over the card (and over the whole page on a phone), so the
    step's Next is inside it too, and it moves on and closes the drawer."""
    app.query_params["tour"] = "1"
    app.run()
    click(app, "Next: what breaks")
    inside = [b for b in app.button if b.key == "tour_drawer_next"]
    assert [b.label for b in inside] == ["Next: ask why"]
    inside[0].click().run()
    assert not app.exception
    assert app.session_state["tour"] == 3 and "tour_drawer" not in app.session_state
    assert not any(b.key == "tour_drawer_next" for b in app.button), "the drawer closed"


def test_a_drawer_the_visitor_opens_has_no_tour_button(app):
    app.query_params["tour"] = "1"
    app.run()
    click(app, "Next: what breaks")
    app.session_state["drawer"] = ("rows", "none")  # another drawer, while the tour is on
    app.run()
    assert app.session_state["tour"] == 2
    assert not any(b.key == "tour_drawer_next" for b in app.button)


def test_finishing_from_the_drawer_says_the_tour_is_done_like_the_card(app):
    app.run()
    click(app, f"Take the {tour.SECONDS} second tour")
    for label in ("Next: what breaks", "Next: ask why", "Next: hand off"):
        click(app, label)
    inside = [b for b in app.button if b.key == "tour_drawer_next"]
    assert [b.label for b in inside] == ["Finish tour"], "no Sheets: step 4 opens the brief"
    labels = [b.label for b in app.button]
    assert "Write brief" in labels and "Try again" not in labels, "nothing was tried yet"
    inside[0].click().run()
    on_the_analyst_with_your_turn(app)


def test_finishing_from_the_card_with_the_brief_open_ends_on_the_analyst(app):
    """No Google key: step 4 is the Suppliers brief in a drawer, and the card's Finish works too."""
    app.run()
    click(app, f"Take the {tour.SECONDS} second tour")
    for label in ("Next: what breaks", "Next: ask why", "Next: hand off"):
        click(app, label)
    assert app.session_state["yp_page_path"][0] == "suppliers"
    next(b for b in app.button if b.key == "tour_next").click().run()
    on_the_analyst_with_your_turn(app)
    assert "drawer" not in app.session_state, "the brief closed"


def test_a_chip_hides_your_turn(app):
    app.query_params["tour"] = "1"
    app.run()
    for label in ("Next: what breaks", "Next: ask why", "Next: hand off", "Finish tour"):
        click(app, label)
    chips = app.get("button_group")[-1]
    chips.set_value(chips.options[0]).run()
    assert not app.exception and len(app.session_state["chat"]) == 2
    assert not any(TURN in h.proto.body for h in app.get("html"))
    assert "yp_your_turn" not in app.session_state


def test_typing_a_question_hides_your_turn(app):
    app.query_params["tour"] = "1"
    app.run()
    for label in ("Next: what breaks", "Next: ask why", "Next: hand off", "Finish tour"):
        click(app, label)
    app.chat_input[0].set_value("How many suppliers do we have?").run()
    assert not app.exception and len(app.session_state["chat"]) == 2
    assert not any(TURN in h.proto.body for h in app.get("html"))


def test_a_new_tour_drops_your_turn(app):
    app.query_params["tour"] = "1"
    app.run()
    for label in ("Next: what breaks", "Next: ask why", "Next: hand off", "Finish tour"):
        click(app, label)
    click(app, f"Take the {tour.SECONDS} second tour")
    assert app.session_state["tour"] == 1 and "yp_your_turn" not in app.session_state


def test_the_same_order_opened_off_the_tour_page_has_no_tour_button(app):
    """The visitor leaves step 2's page and opens that order again from elsewhere: no card is
    there, so the drawer carries no step either."""
    app.run()
    click(app, f"Take the {tour.SECONDS} second tour")
    click(app, "Next: what breaks")
    target = app.session_state["tour_drawer"][1]
    app.switch_page("views/analyst.py").run()
    app.session_state["drawer"] = target
    app.run()
    assert not app.exception and app.session_state["tour"] == 2
    assert not any(b.key == "tour_drawer_next" for b in app.button)
    click(app, "Resume the tour")  # back on its page, the tour opens the drawer with its Next
    assert any(b.key == "tour_drawer_next" for b in app.button)


def test_the_answer_of_step_3_carries_the_steps_next_where_the_page_lands(app):
    """The Analyst page scrolls to the answer, below the card, so the step's Next is under the
    answer too. It moves on like the card's, and no answer off the tour gets one."""
    app.query_params["tour"] = "1"
    app.run()
    click(app, "Next: what breaks")
    click(app, "Next: ask why")
    under = [b for b in app.button if b.key == "tour_answer_next"]
    assert [b.label for b in under] == ["Next: hand off"] and app.session_state["tour"] == 3
    under[0].click().run()
    assert not app.exception and app.session_state["tour"] == 4
    assert not any(b.key == "tour_answer_next" for b in app.button), "no Sheets: step 4 is a brief"
    click(app, "Skip tour")
    app.switch_page("views/analyst.py").run()
    assert app.session_state["chat"] and not any(b.key == "tour_answer_next" for b in app.button)


def test_with_sheets_step_4_stays_on_the_analyst_and_its_finish_is_under_the_answer(
    app, monkeypatch
):
    """Found by the review: step 4 opened on the same Analyst page, still scrolled to the
    answer, so the card's Finish and Send to Sheets were out of view at both widths."""
    monkeypatch.setattr(sheets_client, "missing", lambda: "")
    app.query_params["tour"] = "1"
    app.run()
    for label in ("Next: what breaks", "Next: ask why", "Next: hand off"):
        click(app, label)
    assert app.session_state["tour"] == 4
    under = {b.key: b.label for b in app.button if b.key.startswith("tour_answer_")}
    assert under == {"tour_answer_send": "Send to Sheets", "tour_answer_next": "Finish tour"}
    next(b for b in app.button if b.key == "tour_answer_next").click().run()
    on_the_analyst_with_your_turn(app)


# ------------------------------------------------------------------ first visit card


WELCOME_KEYS = ("welcome_hide", "welcome_tour", "welcome_ask")


def welcome_buttons(app):
    return [b.key for b in app.button if b.key in WELCOME_KEYS]


def test_a_plain_first_visit_shows_the_welcome_card(app, con):
    """A tester on the plain link did not see what Yupana is: the card says it, then offers the
    tour and the Analyst."""
    app.run()
    assert not app.exception
    card = next(h.proto.body for h in app.get("html") if tour.WHAT in h.proto.body)
    day = text.day(con.execute("SELECT as_of()").fetchall()[0][0])
    assert tour.WHAT == "Yupana is an AI analyst for purchasing and supplier data."
    assert tour.WELCOME_LINE.replace("'", "&#x27;") in card
    assert f"Demo company · synthetic SAP data · as of {day}" in card
    assert welcome_buttons(app) == list(WELCOME_KEYS)
    buttons = {b.key: b for b in app.button}
    assert buttons["welcome_tour"].label == f"Take the {tour.SECONDS} second tour"
    assert buttons["welcome_tour"].proto.type == "primary"
    assert buttons["welcome_ask"].label == "Ask a question"
    assert buttons["welcome_ask"].proto.type == "secondary"
    assert buttons["welcome_hide"].label == "Hide"


def test_the_cards_tour_button_starts_the_tour_and_the_card_does_not_come_back(app):
    app.run()
    next(b for b in app.button if b.key == "welcome_tour").click().run()
    assert not app.exception and app.session_state["tour"] == 1
    assert not welcome_buttons(app), "never while a tour runs"
    click(app, "Skip tour")
    assert not welcome_buttons(app)


def test_ask_a_question_opens_the_analyst_on_its_question_chips(app):
    app.run()
    next(b for b in app.button if b.key == "welcome_ask").click().run()
    assert not app.exception
    assert app.session_state["yp_page_path"][0] == "analyst"
    chips = app.get("button_group")
    assert chips and chips[0].options[0] == tour.ASK
    app.switch_page("views/data_health.py").run()
    assert not welcome_buttons(app)


def test_the_card_can_be_hidden_for_the_session(app):
    app.run()
    next(b for b in app.button if b.key == "welcome_hide").click().run()
    assert not app.exception and not welcome_buttons(app)
    app.switch_page("views/spend.py").run()
    app.switch_page("views/data_health.py").run()
    assert not welcome_buttons(app)


def test_the_card_shows_once_per_session(app):
    """Seen and left behind: back on Data health later in the session, the page shows alone."""
    app.run()
    assert welcome_buttons(app)
    app.switch_page("views/supply_risk.py").run()
    assert not welcome_buttons(app), "on Data health only"
    app.switch_page("views/data_health.py").run()
    assert not app.exception and not welcome_buttons(app)


def test_the_card_stays_while_the_visitor_uses_data_health(app):
    app.run()
    app.selectbox[0].select_index(1).run()  # a filter on the same page
    assert not app.exception and welcome_buttons(app)


def test_a_link_with_tour_in_it_shows_no_card(app):
    app.query_params["tour"] = "1"
    app.run()
    assert not welcome_buttons(app)
    click(app, "Skip tour")
    assert not welcome_buttons(app)
    assert not any(tour.WHAT in h.proto.body for h in app.get("html"))


def test_the_saved_answer_shows_its_supplier_beside_the_order(app):
    """The judge read "Arneses" alone: the cell named both suppliers, past the right edge."""
    app.query_params["tour"] = "1"
    app.run()
    click(app, "Next: what breaks")
    click(app, "Next: ask why")
    table = next(d.value for d in app.dataframe if "AUFNR" in d.value)
    assert list(table)[:3] == ["open", "AUFNR", "suppliers"]
    saved = app.session_state["chat"][-1].rows
    assert list(saved)[-1] == "suppliers", "the rows keep the SQL's order"
    assert "Orisento" in table["suppliers"].iloc[1] and "Arneses" in table["suppliers"].iloc[1]


def test_every_tour_card_says_the_date_of_the_data(app, con):
    app.query_params["tour"] = "1"
    app.run()
    day = text.day(con.execute("SELECT as_of()").fetchall()[0][0])
    seconds = f"about {tour.SECONDS} seconds in total"
    for label in ["Next: what breaks", "Next: ask why", "Next: hand off", None]:
        card = [h.proto.body for h in app.get("html") if seconds in h.proto.body]
        assert len(card) == 1 and f"Data as of <b>{day}</b> · synthetic" in card[0]
        if label:
            click(app, label)


def test_only_step_1_says_what_yupana_is_above_its_headline(app):
    """The tour also starts from ?tour=1, past the welcome card, so step 1 says what Yupana is."""
    line = "Yupana is an AI analyst for purchasing and supplier data. Four steps, about 60 seconds."
    app.query_params["tour"] = "1"
    app.run()
    seconds = f"about {tour.SECONDS} seconds in total"
    for number, label in enumerate(["Next: what breaks", "Next: ask why", "Next: hand off", None]):
        cards = [h.proto.body for h in app.get("html") if 'class="yp-tour-head"' in h.proto.body]
        assert len(cards) == 1, number
        if number == 0:
            assert cards[0].startswith(f'<div class="yp-tour-intro">{line}</div>')
            assert "Before any answer, Yupana checks the raw SAP data." in cards[0]
        else:
            assert "yp-tour-intro" not in cards[0] and line not in cards[0]
        assert any(seconds in h.proto.body for h in app.get("html"))
        if label:
            click(app, label)


@pytest.mark.parametrize("missing", ["", NOT_SET_UP])
def test_step_4_title_and_sentence_hand_off_the_same_thing(con, monkeypatch, missing):
    """Judge round 2: the title said workbook while the sentence said brief."""
    hand_off = tour.steps(facts(con, monkeypatch, missing)[0])[-1]
    said = "brief" if missing else "workbook"
    assert said in hand_off.headline
    assert ("brief" in hand_off.body) == bool(missing)


def top_scripts(app) -> list[str]:
    return [h.proto.body for h in app.get("html") if "window.ypTourTop" in h.proto.body]


@pytest.mark.parametrize("via", ["tour_next", "tour_drawer_next"])
def test_arriving_at_step_3_shows_the_top_once_per_arrival(app, via):
    """The chat would land at the end of the tour's answer: arrival at step 3, from the card or
    from step 2's drawer, sends the script that shows the card, the question and the badge."""
    app.query_params["tour"] = "1"
    app.run()
    click(app, "Next: what breaks")
    assert not top_scripts(app)
    next(b for b in app.button if b.key == via).click().run()
    assert not app.exception and app.session_state["tour"] == 3
    sent = top_scripts(app)
    assert len(sent) == 1 and "const arrival = 1;" in sent[0]
    app.run()  # the visitor stays: no new arrival, no new scroll
    assert not top_scripts(app)
    click(app, "Next: hand off")
    click(app, "Back")  # back at step 3: a second arrival
    assert "const arrival = 2;" in top_scripts(app)[0]
    click(app, "Skip tour")
    app.switch_page("views/analyst.py").run()
    assert not top_scripts(app), "the chat off the tour keeps its own scroll"


def end_scripts(app) -> list[str]:
    return [h.proto.body for h in app.get("html") if "window.ypTourEnd" in h.proto.body]


@pytest.mark.parametrize("missing", ["", NOT_SET_UP])
def test_finish_shows_the_end_of_the_chat_once(app, monkeypatch, missing):
    """With Sheets, step 4 is the Analyst, scrolled to the top by step 3: Finish sends the script
    that shows "Your turn" and its chips at the end of the chat, once, with or without a key."""
    monkeypatch.setattr(sheets_client, "missing", lambda: missing)
    app.query_params["tour"] = "1"
    app.run()
    for label in ("Next: what breaks", "Next: ask why", "Next: hand off"):
        click(app, label)
    assert not end_scripts(app)
    click(app, "Finish tour")
    sent = end_scripts(app)
    assert not app.exception and len(sent) == 1 and "const arrival = 2;" in sent[0]
    app.run()  # the visitor stays: the chat keeps their scroll
    assert not end_scripts(app)


def real_workbook_links(app) -> list[tuple[str, str]]:
    return [(b.proto.label, b.proto.url) for b in app.get("link_button")
            if "real workbook" in b.proto.label]  # fmt: skip


def test_without_a_google_key_step_4_offers_the_real_workbook(app):
    """The live demo has no Google key: step 4 is the brief, or the workbook from the real run."""
    app.query_params["tour"] = "1"
    app.run()
    for label in ("Next: what breaks", "Next: ask why", "Next: hand off"):
        click(app, label)
    step = tour.steps(tour.facts())[-1]
    assert step.headline == (
        "Hand the work off: a brief where every number has its source, or the real Google Sheets "
        "workbook."
    )
    cards = " ".join(h.proto.body for h in app.get("html"))
    assert "No Google account" not in cards and "No Google account" not in step.body
    link = ("Open the real workbook", settings.SHEETS_VIEW_URL)
    assert real_workbook_links(app) == [link, link], "on the card and in the brief's drawer"
    keys = [b.proto.id for b in app.get("link_button") if "real workbook" in b.proto.label]
    assert all("tour_workbook" in k or "tour_drawer_workbook" in k for k in keys)


def test_with_a_google_key_step_4_stays_as_it_was(app, monkeypatch):
    monkeypatch.setattr(sheets_client, "missing", lambda: "")
    app.query_params["tour"] = "1"
    app.run()
    for label in ("Next: what breaks", "Next: ask why", "Next: hand off"):
        click(app, label)
    assert not real_workbook_links(app)
    assert (
        tour.steps(tour.facts())[-1].headline
        == "Hand the work off in a workbook that checks itself."
    )


def test_the_real_workbook_link_in_settings_is_the_readme_s():
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    assert f"**[See the real workbook, view only]({settings.SHEETS_VIEW_URL})**" in readme
    assert settings.SHEETS_VIEW_URL.startswith("https://docs.google.com/spreadsheets/d/")
    assert settings.view_url() == settings.SHEETS_VIEW_URL, "tests set SHEETS_VIEW_URL empty"


def step_strips(app) -> list[str]:
    return [h.proto.body for h in app.get("html") if 'class="yp-head"' in h.proto.body
            and re.search(r"Step \d of 4", h.proto.body)]  # fmt: skip


def test_while_the_tour_runs_the_page_shows_no_step_strip_of_its_own(app):
    app.run()
    assert len(step_strips(app)) == 1, "off the tour, Data health has its STEP 1 OF 4"
    click(app, f"Take the {tour.SECONDS} second tour")
    for label in ("Next: what breaks", "Next: ask why", None):
        assert not step_strips(app), "the card shows the progress"
        assert any("Data as of" in h.proto.body for h in app.get("html")), "the date stays"
        if label:
            click(app, label)
    click(app, "Skip tour")
    assert len(step_strips(app)) == 1


def test_the_welcome_card_s_tour_is_the_only_primary_button(app):
    app.run()
    primary = [b.key for b in app.button if b.proto.type == "primary"]
    assert primary == ["welcome_tour"]
    assert next(b for b in app.button if b.key == "next_supply_risk").proto.type == "secondary"
    next(b for b in app.button if b.key == "welcome_hide").click().run()
    assert next(b for b in app.button if b.key == "next_supply_risk").proto.type == "primary"


def test_the_sidebar_numbers_the_step_pages_and_puts_the_rest_under_more():
    """The strip says 4 steps: Check, Find and Explain are pages 1 to 3 and Hand off is a button,
    so the sidebar numbers three pages and lists the other two under More, not 1 to 5."""
    import ast

    tree = ast.parse((Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8"))
    found = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
             if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
             and n.targets[0].id in ("PAGES", "STEP_PAGES", "MORE_ICONS")}  # fmt: skip
    titles = [title for _, title, _, _ in found["PAGES"]]
    assert titles[: found["STEP_PAGES"]] == ["Data health", "Supply risk", "Analyst"]
    assert (
        list(found["MORE_ICONS"])
        == titles[found["STEP_PAGES"] :]
        == ["Spend and savings", "Suppliers"]
    )
    source = (Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8")
    assert '{"Demo flow": pages[:STEP_PAGES], "More": pages[STEP_PAGES:]}' in source
    assert brand.STEPS[3] == "Hand off" and len(brand.STEPS) == 4
