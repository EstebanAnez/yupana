"""The tour in a real browser: the card's buttons work while a drawer is open over the page.

Steps 2 and 4 open a drawer, a modal dialog that makes the rest of the page inert and lays a
backdrop over it. Two judges could not click the card's Next there. These tests start the app on
a free port, with no settings and no Google key (as on the live demo), and click the card's own
buttons with Playwright, which refuses to click anything covered, inert or out of view.
"""

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from tests.conftest import SETTINGS

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.xdist_group("browser")  # one server for all of them
WAIT = 240_000  # milliseconds: on a fresh checkout the first page generates the data


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k not in SETTINGS}
    env.update(dict.fromkeys(SETTINGS, ""))  # set and empty: .env never fills them in
    env["GOOGLE_SERVICE_ACCOUNT_FILE"] = str(tmp_path_factory.mktemp("key") / "none.json")
    command = [sys.executable, "-m", "streamlit", "run", "app.py", "--server.headless", "true",
               "--server.port", str(port), "--browser.gatherUsageStats", "false"]  # fmt: skip
    app = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)  # fmt: skip
    url = f"http://localhost:{port}"
    try:
        for _ in range(120):
            try:
                if urllib.request.urlopen(f"{url}/_stcore/health", timeout=2).read() == b"ok":
                    break
            except OSError:
                time.sleep(0.5)
        else:
            pytest.fail("the app did not start")
        yield url
    finally:
        app.terminate()
        app.wait(timeout=30)


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import Error, sync_playwright

    with sync_playwright() as p:
        try:
            chromium = p.chromium.launch()
        except Error as error:
            if os.environ.get("CI"):  # CI installs Chromium, so this must not be skipped there
                raise
            pytest.skip(f"no Chromium for Playwright here ({error.message.splitlines()[0]})")
        yield chromium
        chromium.close()


def at_step(page, number: int) -> None:
    page.get_by_text(f"TOUR · {number} OF 4").first.wait_for(timeout=WAIT)


def card_button(page, key: str):
    return page.locator(f".st-key-yp_tour .st-key-{key} button")


@pytest.mark.parametrize("width", [1440, 1280, 390])
def test_the_cards_next_can_be_clicked_with_the_drawer_open(server, browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900 if width > 600 else 844})
    page.goto(f"{server}/?tour=1")
    at_step(page, 1)
    card_button(page, "tour_next").click(timeout=WAIT)
    at_step(page, 2)
    drawer = page.locator('[data-testid="stDialog"]')
    drawer.wait_for(timeout=WAIT)  # step 2 opens the first order at risk
    page.wait_for_timeout(1500)  # the drawer's slide in
    for key in ("tour_next", "tour_back", "tour_skip"):
        button = card_button(page, key)
        assert button.is_visible() and button.is_enabled()
        box = button.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width, f"{key} is off the screen"
        on_top = page.evaluate(
            "([x, y]) => document.elementFromPoint(x, y).closest('.st-key-yp_tour') !== null",
            [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2],
        )
        assert on_top, f"the drawer covers the card's {key} at {width} px"
    if width >= 1000:  # a wide screen shows the card beside the drawer's panel, not under it
        card = page.locator(".st-key-yp_tour").bounding_box()
        panel = page.locator('[data-testid="stDialog"] [role="dialog"]').bounding_box()
        assert card["x"] + card["width"] <= panel["x"]
    assert drawer.count() == 1, "the drawer is still open when the card's Next is clicked"
    card_button(page, "tour_next").click(timeout=10_000)  # fails if covered or inert
    at_step(page, 3)
    page.close()


def test_the_drawers_own_next_still_works_and_skip_tour_on_the_card_ends_it(server, browser):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(f"{server}/?tour=1")
    at_step(page, 1)
    card_button(page, "tour_next").click(timeout=WAIT)
    at_step(page, 2)
    page.locator(".st-key-yp_tour_drawer button").click(timeout=WAIT)  # in the drawer
    at_step(page, 3)
    card_button(page, "tour_back").click(timeout=WAIT)
    at_step(page, 2)
    page.locator('[data-testid="stDialog"] .st-key-yp_drawer').wait_for(timeout=WAIT)
    card_button(page, "tour_skip").click(timeout=10_000)
    page.locator(".st-key-yp_tour").wait_for(state="detached", timeout=WAIT)
    page.locator('[data-testid="stDialog"]').wait_for(state="detached", timeout=WAIT)
    page.close()


def in_view(page, locator) -> bool:
    box, size = locator.bounding_box(), page.viewport_size
    return bool(box) and box["y"] >= 0 and box["y"] + box["height"] <= size["height"] + 1


@pytest.mark.parametrize("width", [1440, 1280, 390])
def test_the_cards_finish_ends_the_tour_on_the_analyst_with_your_turn_in_view(
    server, browser, width
):
    """No Google key, as on the live demo: step 4 is the Suppliers brief in a drawer. The card's
    Finish closes it and lands on the Analyst chat, its "Your turn" line and chips in view."""
    page = browser.new_page(viewport={"width": width, "height": 900 if width > 600 else 844})
    page.goto(f"{server}/?tour=1")
    at_step(page, 1)
    assert in_view(page, page.locator(".yp-tour-intro")), "step 1 says what Yupana is"
    for number in (2, 3, 4):
        page.wait_for_timeout(1500)  # a drawer's slide in
        card_button(page, "tour_next").click(timeout=WAIT)
        at_step(page, number)
    page.locator('[data-testid="stDialog"] .st-key-yp_drawer').wait_for(timeout=WAIT)  # the brief
    page.wait_for_timeout(1500)
    card_button(page, "tour_next").click(timeout=10_000)  # Finish tour
    turn = page.locator(".yp-your-turn")
    turn.wait_for(timeout=WAIT)
    page.wait_for_timeout(1500)
    assert page.url.endswith("/analyst")
    assert page.locator('[data-testid="stDialog"]').count() == 0
    assert in_view(page, turn), f"Your turn is out of view at {width} px"
    assert in_view(page, page.locator('[data-testid="stButtonGroup"]').last)
    page.close()


@pytest.mark.parametrize("via", ["card", "drawer"])
@pytest.mark.parametrize("width", [1440, 1280, 375])
def test_step_3_arrives_showing_the_card_the_question_and_the_verified_badge(
    server, browser, width, via
):
    """Production, Dec 23: step 3 landed at the bottom of the answer table, with the card, the
    question and the Verified badge above the screen. Arrival now shows the top: from 1000 px up
    the card, the question and the badge; on a phone the question and the badge."""
    height = {1440: 900, 1280: 800, 375: 812}[width]
    page = browser.new_page(viewport={"width": width, "height": height})
    page.goto(f"{server}/?tour=1")
    at_step(page, 1)
    card_button(page, "tour_next").click(timeout=WAIT)
    at_step(page, 2)
    page.locator('[data-testid="stDialog"] .st-key-yp_drawer').wait_for(timeout=WAIT)
    page.wait_for_timeout(1500)
    nxt = (
        card_button(page, "tour_next")
        if via == "card"
        else page.locator(".st-key-yp_tour_drawer button")
    )
    nxt.click(timeout=WAIT)
    badge = page.locator(".yp-verified").first
    badge.wait_for(timeout=WAIT)
    page.wait_for_timeout(2500)  # the answer draws, and the arrival sets its scroll
    shown = [page.locator(".yp-bubble").last, badge]
    if width >= 1000:
        shown.append(page.locator(".st-key-yp_tour"))
    for part in shown:
        assert in_view(page, part), f"{part} is off screen on arrival at {width} px via the {via}"
    box = badge.bounding_box()
    on_top = page.evaluate(
        "([x, y]) => document.elementFromPoint(x, y).closest('.yp-verified') !== null",
        [box["x"] + 12, box["y"] + box["height"] / 2],
    )
    assert on_top, f"something covers the Verified badge at {width} px"
    page.close()


@pytest.mark.parametrize("width", [1440, 1280])
def test_step_3_lands_on_the_tours_answer_after_a_question_of_ones_own(server, browser, width):
    """A reviewer asked the quality question, then took the tour: step 3 rang and showed that
    older answer, with the Verified answer below the screen. The tour's answer now comes first,
    under the card, and only it is ringed."""
    from ui.tour import ASK

    page = browser.new_page(viewport={"width": width, "height": {1440: 900, 1280: 800}[width]})
    page.goto(f"{server}/analyst")
    chips = page.locator('[data-testid="stButtonGroup"]').first.locator("button")
    chips.first.wait_for(timeout=WAIT)
    chips.filter(has_text="quality problem right now").click()
    page.locator(".st-key-yp_say_0").wait_for(timeout=WAIT)
    page.locator(".st-key-tour_start button").click(timeout=WAIT)
    at_step(page, 1)
    card_button(page, "tour_next").click(timeout=WAIT)
    at_step(page, 2)
    page.locator('[data-testid="stDialog"] .st-key-yp_drawer').wait_for(timeout=WAIT)
    page.wait_for_timeout(1500)
    card_button(page, "tour_next").click(timeout=WAIT)
    at_step(page, 3)
    page.locator(".st-key-yp_say_1").wait_for(timeout=WAIT)
    page.wait_for_timeout(2500)  # the answer draws, and the arrival sets its scroll
    first = page.locator(".yp-bubble").first
    assert first.inner_text() == ASK
    for part in (first, page.locator(".yp-verified").first, page.locator(".st-key-yp_tour")):
        assert in_view(page, part), f"{part} is off screen on arrival at {width} px"
    ring = "e => getComputedStyle(e).boxShadow"
    assert page.locator(".st-key-yp_say_0").evaluate(ring) == "none", "the older answer is ringed"
    assert page.locator(".st-key-yp_say_1").evaluate(ring) != "none", "the tour's answer is not"
    page.close()


@pytest.fixture(scope="module")
def sheets_server(tmp_path_factory):
    """The app with Google Sheets and a model, as scripts/screenshots.py serves it: step 4 is the
    Analyst too, so Finish stays on the page."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    folder = tmp_path_factory.mktemp("sheets_data")
    command = [sys.executable, "scripts/screenshots.py", "--serve", str(folder), str(port)]
    app = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://localhost:{port}"
    try:
        for _ in range(240):
            try:
                if urllib.request.urlopen(f"{url}/_stcore/health", timeout=2).read() == b"ok":
                    break
            except OSError:
                time.sleep(0.5)
        else:
            pytest.fail("the app with Sheets did not start")
        yield url
    finally:
        app.terminate()
        app.wait(timeout=30)


@pytest.mark.parametrize("width", [1440, 1280, 375])
def test_with_sheets_finish_on_the_analyst_shows_your_turn(sheets_server, browser, width):
    """With a Google key, step 4 is the Analyst, where step 3 had shown the top of the answer. The
    card's Finish stayed there, with "Your turn" and its chips below the screen; Finish now shows
    the end of the chat, as before step 3 showed the top."""
    height = {1440: 900, 1280: 800, 375: 812}[width]
    page = browser.new_page(viewport={"width": width, "height": height})
    page.goto(f"{sheets_server}/?tour=1")
    at_step(page, 1)
    for number in (2, 3, 4):
        page.wait_for_timeout(1500)  # a drawer's slide in
        card_button(page, "tour_next").click(timeout=WAIT)
        at_step(page, number)
    page.locator(".yp-verified").first.wait_for(timeout=WAIT)
    page.wait_for_timeout(2500)
    card_button(page, "tour_next").click(timeout=WAIT)  # Finish tour
    turn = page.locator(".yp-your-turn")
    turn.wait_for(timeout=WAIT)
    page.wait_for_timeout(2500)
    assert in_view(page, turn), f"Your turn is out of view at {width} px"
    assert in_view(page, page.locator('[data-testid="stButtonGroup"]').last)
    page.close()


def test_no_sidebar_tip_covers_the_tour_card(server, browser):
    """After Next on step 2 the mouse rested on "Spend and savings", and its hover tip "Where does
    the money go?" covered step 3's Next. While the tour runs the sidebar links have no tip; off
    the tour they keep it."""
    tip = "Where does the money go?"
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.goto(f"{server}/?tour=1")
    at_step(page, 1)
    for number in (2, 3):
        page.wait_for_timeout(1500)
        card_button(page, "tour_next").click(timeout=WAIT)
        at_step(page, number)
    page.wait_for_timeout(1500)
    page.get_by_role("link", name="Spend and savings").hover()
    page.wait_for_timeout(1500)
    assert not page.get_by_text(tip, exact=True).filter(visible=True).count()
    card_button(page, "tour_next").click(timeout=10_000)  # nothing covers it
    at_step(page, 4)
    page.locator(".st-key-yp_tour").get_by_role("button", name="Skip tour").click(timeout=WAIT)
    page.wait_for_timeout(2500)
    page.get_by_role("link", name="Spend and savings").hover()
    page.get_by_text(tip, exact=True).filter(visible=True).first.wait_for(timeout=10_000)
    page.close()


def test_on_a_phone_the_header_hides_what_scrolls_under_it(server, browser):
    """At 375 px the header's logo overlapped the page title once the page scrolled: below
    1000 px the header is white and the page starts below it."""
    page = browser.new_page(viewport={"width": 375, "height": 812})
    page.goto(f"{server}/analyst")
    page.get_by_text("Hi. I check the data before I answer.").wait_for(timeout=WAIT)
    header = page.locator('[data-testid="stHeader"]')
    color = header.evaluate("h => getComputedStyle(h).backgroundColor")
    assert color == "rgb(255, 255, 255)", color
    title = page.get_by_role("heading", name="Analyst").first.bounding_box()
    assert title["y"] >= header.bounding_box()["height"], "the title starts below the header"
    page.close()
    wide = browser.new_page(viewport={"width": 1280, "height": 800})
    wide.goto(f"{server}/analyst")
    wide.get_by_text("Hi. I check the data before I answer.").wait_for(timeout=WAIT)
    color = wide.locator('[data-testid="stHeader"]').evaluate(
        "h => getComputedStyle(h).backgroundColor"
    )
    assert color == "rgba(0, 0, 0, 0)", "on a wide screen the tour card may sit under it"
    wide.close()


@pytest.mark.parametrize("width", [375, 1280])
def test_a_long_headline_wraps_instead_of_being_cut(sheets_server, browser, width):
    """At 375 px "First to talk to" read "Orisento Sensi...": an answer's headline wraps."""
    page = browser.new_page(viewport={"width": width, "height": 812})
    page.goto(f"{sheets_server}/analyst")
    box = page.locator('[data-testid="stChatInputTextArea"]')
    box.wait_for(timeout=WAIT)
    box.fill("Which suppliers should we renegotiate first?")
    box.press("Enter")
    value = page.locator('[data-testid="stMetricValue"]').filter(has_text="Orisento").first
    value.wait_for(timeout=WAIT)
    page.wait_for_timeout(1500)
    shown = value.evaluate(
        "v => [...v.querySelectorAll('*'), v].every(e => e.scrollWidth <= e.clientWidth + 1)"
    )
    assert shown, f"the supplier's name is cut at {width} px"
    assert value.inner_text().strip() == "Orisento Sensing Co., Ltd."
    box_ = value.bounding_box()
    assert box_["x"] + box_["width"] <= width + 1
    page.close()


@pytest.mark.parametrize("width", [375, 1280, 1440])
def test_the_seven_suggested_questions_lay_out_cleanly(server, browser, width):
    """Seven chips, none over another or past the page; the quality question is one of them and
    answers with no key. On a phone Streamlit's pills end long questions in "..." (a tap still
    asks the whole question), so only the new, shorter one must show whole there."""
    from ai.saved import QUESTIONS

    page = browser.new_page(viewport={"width": width, "height": 812})
    page.goto(f"{server}/analyst")
    group = page.locator('[data-testid="stButtonGroup"]').first
    group.locator("button").first.wait_for(timeout=WAIT)
    page.wait_for_timeout(1000)
    chips = group.locator("button")
    assert chips.count() == len(QUESTIONS) == 7
    boxes = [chips.nth(i).bounding_box() for i in range(7)]
    for i, a in enumerate(boxes):
        assert a["x"] >= 0 and a["x"] + a["width"] <= width, f"chip {i + 1} is past the page"
        for b in boxes[:i]:
            side = a["x"] >= b["x"] + b["width"] - 1 or b["x"] >= a["x"] + a["width"] - 1
            above = a["y"] >= b["y"] + b["height"] - 1 or b["y"] >= a["y"] + a["height"] - 1
            apart = side or above
            assert apart, f"chip {i + 1} lies over another at {width} px"
    quality = chips.filter(has_text="quality problem right now")
    whole = quality.evaluate("c => [...c.querySelectorAll('*'), c].every("
                             "e => e.scrollWidth <= e.clientWidth + 1)")  # fmt: skip
    assert whole, f"the quality question is cut at {width} px"
    if width == 1280:
        quality.click()
        page.get_by_text("Saved answer, no live call").wait_for(timeout=WAIT)
        answer = page.locator('[data-testid="stChatMessage"]').last.inner_text()
        assert "Arneses Punta Brava S.A. de C.V." in answer
    page.close()
