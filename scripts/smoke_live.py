"""Smoke test of the live demo, which also keeps it awake.

    uv run python scripts/smoke_live.py              the deployed app and the landing page
    uv run python scripts/smoke_live.py --out smoke  also a screenshot of each step, in smoke/

It opens the app on its tour. If Community Cloud has put the app to sleep, it presses the wake up
button and waits up to 3 minutes. Then it walks the 4 tour steps, pressing the tour card's Next
while step 2's drawer is open and the drawer's own Finish at step 4. It checks that step 1 says
what Yupana is, that step 3 shows a saved Analyst answer with its Verified badge, that step 4's
"Open the real workbook" opens the view-only workbook in a new tab, and that the
tour ends on the Analyst with "Your turn" above its chips. Then it loads the landing page with
its links and pictures.
It fails on a Streamlit exception, error text or a missing element. No model is called (the tour's
answer is a saved one) and no secret is needed. .github/workflows/live-check.yml runs it every 6
hours, by hand, and after each push to main.
"""

import argparse
import sys
from pathlib import Path

from playwright.sync_api import Error, FrameLocator, Page, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402  the public view-only link, no secret

APP = "https://yupana.streamlit.app/?tour=1"
SITE = "https://yupana-analyst.vercel.app"
WAKE = "Yes, get this app back up"  # Community Cloud's button on a sleeping app
WAKING = 180_000  # milliseconds a sleeping app gets to start
STEP = 90_000  # milliseconds for one page of the app to draw
ERRORS = ("Traceback", "Error running app", "Oh no.", "Exception:", "StreamlitAPIException")


class Smoke:
    def __init__(self, page: Page, out: Path | None):
        self.page, self.out, self.problems = page, out, []

    def shot(self, name: str) -> None:
        if self.out:
            self.page.screenshot(path=str(self.out / f"{name}.png"))

    def fail(self, what: str) -> None:
        self.problems.append(what)
        print(f"  FAIL {what}")

    def ok(self, what: str) -> None:
        print(f"  ok   {what}")


def app(page: Page) -> FrameLocator:
    """Community Cloud draws the app in an iframe under /~/+/."""
    return page.frame_locator("iframe[src*='/~/+/']")


def wake(smoke: Smoke) -> None:
    page = smoke.page
    page.goto(APP, wait_until="domcontentloaded", timeout=STEP)
    button = page.get_by_role("button", name=WAKE)
    try:
        button.wait_for(timeout=15_000)
    except Error:
        smoke.ok("the app was awake")
        return
    button.click()
    smoke.ok("the app was asleep: pressed the wake up button")


def no_errors(smoke: Smoke, frame: FrameLocator, where: str) -> None:
    if frame.locator("[data-testid='stException']").count():
        smoke.fail(f"{where}: a Streamlit exception is on the page")
    words = frame.locator("body").inner_text(timeout=STEP)
    seen = [word for word in ERRORS if word in words]
    if seen:
        smoke.fail(f"{where}: error text {seen}")


def expect(smoke: Smoke, frame: FrameLocator, text: str, where: str, timeout: int = STEP) -> bool:
    try:
        frame.get_by_text(text, exact=False).first.wait_for(timeout=timeout)
    except Error:
        smoke.fail(f"{where}: missing {text!r}")
        return False
    smoke.ok(f"{where}: {text!r}")
    return True


def settle(smoke: Smoke, frame: FrameLocator) -> None:
    """Wait until the app has stopped running, and a drawer it opens has opened."""
    for _ in range(STEP // 500):
        if not frame.locator("[data-testid='stStatusWidget']").count():
            break
        smoke.page.wait_for_timeout(500)
    smoke.page.wait_for_timeout(3000)


def click(smoke: Smoke, frame: FrameLocator, label: str, where: str) -> bool:
    """The button a visitor sees: in an open drawer first (step 4 opens the brief), else on the
    page."""
    settle(smoke, frame)
    drawer = frame.get_by_role("dialog").get_by_role("button", name=label)
    button = drawer.first if drawer.count() else frame.get_by_role("button", name=label).first
    try:
        button.click(timeout=STEP)
    except Error:
        smoke.fail(f"{where}: no {label!r} button")
        return False
    return True


def click_card(smoke: Smoke, frame: FrameLocator, label: str, where: str) -> bool:
    """The tour card's own button while the drawer is open over the page: the drawer must not
    cover it or make it inert (step 2 opens the order at risk)."""
    settle(smoke, frame)
    if not frame.get_by_role("dialog").count():
        smoke.fail(f"{where}: the drawer is not open")
        return False
    try:
        frame.locator(".st-key-yp_tour").get_by_role("button", name=label).click(timeout=20_000)
    except Error:
        smoke.fail(f"{where}: the drawer covers the tour card's {label!r}")
        return False
    smoke.ok(f"{where}: the tour card's {label!r} works with the drawer open")
    return True


def real_workbook(smoke: Smoke, frame: FrameLocator, where: str) -> None:
    """Step 4 with no Google key: the card's "Open the real workbook" opens the view-only
    workbook in a new tab, on the Sheet itself, not a sign-in page."""
    link = frame.locator(".st-key-yp_tour").get_by_role("link", name="Open the real workbook")
    try:
        href = link.first.get_attribute("href", timeout=STEP)
        with smoke.page.context.expect_page(timeout=STEP) as opened:
            link.first.click(timeout=20_000)
        tab = opened.value
        tab.wait_for_load_state("load", timeout=STEP)
    except Error:
        smoke.fail(f"{where}: no working 'Open the real workbook' on the tour card")
        return
    landed = tab.url
    tab.close()
    if href != settings.SHEETS_VIEW_URL:
        smoke.fail(f"{where}: 'Open the real workbook' links somewhere else")
    elif not landed.startswith("https://docs.google.com/spreadsheets/d/"):
        smoke.fail(f"{where}: the real workbook did not open signed out (landed off the Sheet)")
    else:
        smoke.ok(f"{where}: 'Open the real workbook' opens the view-only workbook in a new tab")


def tour(smoke: Smoke) -> None:
    frame = app(smoke.page)
    if not expect(smoke, frame, "TOUR · 1 OF 4", "step 1, Check", timeout=WAKING):
        smoke.shot("1_check")
        return
    for text in ("Four steps, about 60 seconds", "Data health", "Health score", "The data is"):
        expect(smoke, frame, text, "step 1, Check")
    no_errors(smoke, frame, "step 1")
    smoke.shot("1_check")
    steps = [
        ("Next: what breaks", "step 2, Find", ("TOUR · 2 OF 4", "Supply risk", "at risk")),
        ("Next: ask why", "step 3, Explain", ("TOUR · 3 OF 4", "Saved answer", "Verified")),
        ("Next: hand off", "step 4, Hand off", ("TOUR · 4 OF 4", "Finish tour")),
    ]
    for number, (label, where, texts) in enumerate(steps, start=2):
        press = click_card if number == 3 else click  # step 2's drawer is open: the card
        if not press(smoke, frame, label, where):
            smoke.shot(f"{number}_missing")
            return
        for text in texts:
            expect(smoke, frame, text, where)
        if number == 3:  # the gold badge itself, drawn after the answer's checks have run
            try:
                frame.locator(".yp-verified").first.wait_for(timeout=STEP)
                smoke.ok(f"{where}: the gold Verified badge")
            except Error:
                smoke.fail(f"{where}: the saved answer has no Verified badge")
        if number == 4 and frame.get_by_role("dialog").count():  # no Google key: the brief
            real_workbook(smoke, frame, where)
        no_errors(smoke, frame, where)
        smoke.shot(f"{number}_{where.split(', ')[1].lower().replace(' ', '_')}")
    if click(smoke, frame, "Finish tour", "the end"):
        for text in ("Tour done. Start it again anytime from the sidebar.", "Your turn:"):
            expect(smoke, frame, text, "the end, on the Analyst")
        if frame.get_by_role("dialog").count():
            smoke.fail("the end: the drawer is still open")
        no_errors(smoke, frame, "after the tour")
        smoke.shot("5_your_turn")


def landing(smoke: Smoke) -> None:
    page = smoke.page
    response = page.goto(SITE, wait_until="load", timeout=STEP)
    if response is None or response.status != 200:
        smoke.fail(f"landing page: status {response.status if response else 'none'}")
        return
    smoke.ok("landing page: status 200")
    for _ in range(12):  # scroll down so pictures that load lazily load
        page.mouse.wheel(0, 900)
        page.wait_for_timeout(250)
    page.wait_for_load_state("networkidle", timeout=STEP)
    launch = page.get_by_role("link", name="Launch the app")
    if not launch.count() or not (launch.first.get_attribute("href") or "").startswith(APP):
        smoke.fail("landing page: Launch the app does not open the app's tour")
    else:
        smoke.ok("landing page: Launch the app opens the tour")
    broken = page.evaluate(
        "() => [...document.images].filter(i => !i.complete || i.naturalWidth === 0)"
        ".map(i => i.getAttribute('src'))"
    )
    if broken:
        smoke.fail(f"landing page: pictures that did not load {broken}")
    else:
        smoke.ok(f"landing page: all {page.evaluate('document.images.length')} pictures load")
    smoke.shot("6_landing")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, help="a folder for a screenshot of each step")
    options = parser.parse_args()
    if options.out:
        options.out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        smoke = Smoke(browser.new_page(viewport={"width": 1440, "height": 900}), options.out)
        print(f"App: {APP}")
        wake(smoke)
        tour(smoke)
        print(f"Landing page: {SITE}")
        landing(smoke)
        browser.close()
    if smoke.problems:
        raise SystemExit(f"{len(smoke.problems)} problems: " + "; ".join(smoke.problems))
    print("All good.")


if __name__ == "__main__":
    sys.exit(main())
