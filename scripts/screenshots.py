"""Takes the pictures in docs/screenshots: uv run python scripts/screenshots.py [name ...]

Starts the app on a free port with data as of Dec 20, 2026, the date of the README. The suggested
questions replay their saved answers (data/demo_answers.json); any other question gets the stored
plans of eval/reference.py instead of an AI provider. Google Sheets is the in-memory stand in of
tests/fake_sheets.py. It needs no key and no .env file, and leaves data/raw alone.
Needs the browser once: uv run playwright install chromium --only-shell
"""

import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable
from datetime import date
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "docs" / "screenshots"
AS_OF = date(2026, 12, 20)
WIDTH, HEIGHT = 1440, 900
DEMO_QUESTION = "Which production orders next month are at risk, and why?"
# Stands in for the AI's why sentence after the lead. The app still runs it through its filter.
DEMO_WHY = "Each waits for a radar module from Orisento, which delivers late and has no contract."
ROW, HEADER = 32, 32  # pixels of a row of the orders table and its header


def open_first_order(page: Page) -> None:
    """Tables are drawn on a canvas, so the Open button of a row is a place, not an element."""
    table = page.locator("[data-testid=stDataFrame]").first  # the orders table comes first
    table.scroll_into_view_if_needed()
    place = table.bounding_box()
    page.mouse.click(place["x"] + 28, place["y"] + HEADER + ROW // 2)
    page.get_by_role("dialog").wait_for()


def ask_demo_question(page: Page) -> None:
    page.get_by_text(DEMO_QUESTION).click()
    page.get_by_text("Definitions used").wait_for()


def hand_off(page: Page) -> None:
    page.get_by_role("button", name="Hand off to Sheets").click()
    page.get_by_text("Check tab:").wait_for(timeout=120_000)


def tour_step(number: int) -> Callable[[Page], None]:
    """Walk the tour from ?tour=1 to step `number`. An open drawer closes first, as a visitor
    would close it, because it covers the card's buttons."""
    labels = ["Next: what breaks", "Next: ask why", "Next: hand off"][: number - 1]

    def walk(page: Page) -> None:
        for label in labels:
            if page.get_by_role("dialog").count():
                page.keyboard.press("Escape")
                page.get_by_role("dialog").wait_for(state="detached")
            page.get_by_role("button", name=label).first.click()  # step 3 shows it twice
            settle(page)
        if number == 2:
            page.get_by_role("dialog").wait_for()

    return walk


def open_value_at_risk_how(page: Page) -> None:
    page.get_by_role("button", name="ƒx how?").nth(1).click()  # Value at risk
    page.get_by_text("Value at risk · how it's calculated").wait_for()


def open_harness_quality(page: Page) -> None:
    """The harness supplier in drift, found with Jump to anything as a visitor would, on its
    Quality tab: the monthly p chart with its control limits."""
    page.locator("[data-testid=stSidebar] [data-testid=stSelectbox]").first.click()
    page.keyboard.type("Supplier Arneses")  # its label; the search matches loosely
    page.keyboard.press("Enter")
    page.get_by_role("dialog").wait_for()
    page.get_by_role("dialog").get_by_role("tab", name="Quality").click()
    page.get_by_text("Defects went over the limit").wait_for()
    page.wait_for_timeout(1500)  # the chart draws its lines a moment after it arrives


# Picture -> (address, what to do before taking it).
PICTURES: dict[str, tuple[str, Callable[[Page], None] | None]] = {
    "data_health": ("/", None),
    "supply_risk": ("/supply-risk", None),
    "supply_risk_drawer": ("/supply-risk", open_first_order),
    "supplier_quality": ("/supply-risk", open_harness_quality),
    # The radar supplier ships 10 days later and its first open PO is expedited to Dec 29, at the
    # prefilled quote. The app computes everything else.
    "what_if": ("/supply-risk?scenario=d100633.10~e4500002911.10.20261229.12800", None),
    "kpi_popover": ("/supply-risk", open_value_at_risk_how),
    "analyst": ("/analyst", None),
    "analyst_answer": ("/analyst", ask_demo_question),
    "sheets_dialog": ("/analyst", hand_off),
    "tour_1": ("/?tour=1", None),
    "tour_2": ("/?tour=1", tour_step(2)),
    "tour_3": ("/?tour=1", tour_step(3)),
    "tour_4": ("/?tour=1", tour_step(4)),
    "spend": ("/spend", None),
    "suppliers": ("/suppliers", None),
}


# -------------------------------------------------------------------- the app


def demo_model():
    """The stored plans of the evaluation. The demo question gets the plan the real model wrote
    for it (data/demo_answers.json), which visitors without a key see too, and a written why."""
    import yaml

    from ai import agent, llm, saved
    from eval import reference

    questions = yaml.safe_load((ROOT / "eval/questions.yaml").read_text(encoding="utf-8"))
    stored = reference.fake_llm(questions["questions"])
    demo = saved.load()[DEMO_QUESTION]["plan"]

    def reply(system, messages, schema):
        if DEMO_QUESTION in messages[0]["content"]:
            if schema is agent.Explanation:
                return schema(text=DEMO_WHY)
            return agent.Plan.model_validate(demo)
        return stored.reply(system, messages, schema)

    return llm.FakeLLM(reply)


def serve(folder: str, port: str) -> None:
    """Runs in its own process: the real app.py with other data and a stored model."""
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    from streamlit.web import bootstrap

    from ai import llm
    from data import gen
    from sheets import client
    from tests.fake_sheets import FakeClient

    model = demo_model()
    llm.from_env = lambda: model
    sheets = FakeClient()
    book = sheets.create("Yupana")
    client.connect = lambda: sheets
    client.settings = lambda: client.Settings(book.id, "")
    client.missing = lambda: ""
    gen.RAW_DIR = Path(folder)
    gen.write(AS_OF, gen.RAW_DIR)
    options = {
        "server.port": int(port), "server.address": "localhost", "server.headless": True,
        "server.fileWatcherType": "none",
    }  # fmt: skip
    bootstrap.load_config_options(options)
    bootstrap.run("app.py", False, [], options)


def free_port() -> int:
    with socket.socket() as one:
        one.bind(("localhost", 0))
        return one.getsockname()[1]


def wait_until_up(address: str, app: subprocess.Popen) -> None:
    for _ in range(120):
        if app.poll() is not None:
            raise SystemExit("The app stopped before it was ready.")
        try:
            urllib.request.urlopen(f"{address}/_stcore/health", timeout=1)
            return
        except OSError:
            time.sleep(0.5)
    raise SystemExit("The app did not start within a minute.")


# -------------------------------------------------------------------- the pictures


def settle(page: Page) -> None:
    """Wait until the script has run and nothing is still being drawn."""
    page.locator("h1, h2, h3").first.wait_for(timeout=60_000)
    page.wait_for_function(
        """() => !document.querySelector('[data-testid="stStatusWidget"]')
            && !document.querySelector('[data-testid="stSkeleton"]')
            && !document.querySelector('[data-testid="stSpinner"]')
            && !document.querySelector('[data-stale="true"]')"""
    )
    page.wait_for_timeout(1200)  # charts and tables draw a moment after they arrive


def take(page: Page, address: str, name: str) -> None:
    path, prepare = PICTURES[name]
    page.set_viewport_size({"width": WIDTH, "height": HEIGHT})
    page.goto(address + path)
    settle(page)
    if prepare:
        prepare(page)
        settle(page)
    # Streamlit scrolls inside the page, so the window has to grow to show all of it.
    # With an open drawer only the drawer counts. Tables and SQL boxes keep their own scrolling.
    drawer = page.get_by_role("dialog")
    hidden = (drawer if drawer.count() else page.locator("main")).evaluate(
        """start => Math.max(0, ...[start, ...start.querySelectorAll("div")]
            .filter(e => ["auto", "scroll"].includes(getComputedStyle(e).overflowY)
                && !e.closest("[data-testid=stDataFrame], [data-testid=stCode]"))
            .map(e => e.scrollHeight - e.clientHeight))"""
    )
    height = HEIGHT + hidden
    page.set_viewport_size({"width": WIDTH, "height": height})
    page.mouse.move(0, 0)
    settle(page)
    page.screenshot(path=FOLDER / f"{name}.png")
    print(f"{name}.png  {WIDTH} x {height}")


def main(names: list[str]) -> None:
    if unknown := set(names) - set(PICTURES):
        raise SystemExit(f"No picture {', '.join(unknown)}. There are: {', '.join(PICTURES)}")
    FOLDER.mkdir(parents=True, exist_ok=True)
    port = free_port()
    address = f"http://localhost:{port}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        app = subprocess.Popen([sys.executable, __file__, "--serve", folder, str(port)])
        try:
            wait_until_up(address, app)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                for name in names or PICTURES:
                    page = browser.new_page()  # a new visitor: no filters or answers left over
                    take(page, address, name)
                    page.close()
                browser.close()
        finally:
            app.terminate()
            app.wait(timeout=20)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--serve"]:
        serve(*sys.argv[2:4])
    else:
        main(sys.argv[1:])
