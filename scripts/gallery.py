"""The five Devpost gallery images, 1500 x 1000, into docs/gallery/.

    uv run python scripts/gallery.py

In order: the architecture picture, Data health, Supply risk with an order open, an Analyst answer
with its Verified badge, and the what-if with Orisento 10 days later and one PO expedited. It runs
the app the same way as scripts/screenshots.py: its own data, a stored model, nothing sent.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import record_beats as beats  # noqa: E402
from scripts import screenshots as shots  # noqa: E402

OUT = ROOT / "docs" / "gallery"
VIEW = {"width": 1500, "height": 1000}


def architecture(page: Page, address: str) -> None:
    fit = "width:94vw;height:94vh;object-fit:contain;background:white"
    picture = beats._picture("gallery_architecture", ROOT / "docs" / "architecture.svg", fit)
    page.goto(picture.as_uri())
    page.evaluate("const p = document.getElementById('picture'); p.src = p.dataset.src")
    page.wait_for_timeout(1000)


def data_health(page: Page, address: str) -> None:
    page.goto(address + "/")
    shots.settle(page)
    hide = page.get_by_role("button", name="Hide", exact=True)
    if hide.count():
        hide.click()
        shots.settle(page)


def supply_risk(page: Page, address: str) -> None:
    page.goto(address + "/supply-risk")
    shots.settle(page)
    shots.open_first_order(page)
    shots.settle(page)
    page.wait_for_timeout(2500)  # the diagram draws its reasons in after the drawer settles


def analyst(page: Page, address: str) -> None:
    page.goto(address + "/analyst")
    shots.settle(page)
    shots.ask_demo_question(page)
    shots.settle(page)
    page.get_by_text("I read this as", exact=False).first.scroll_into_view_if_needed()
    page.mouse.wheel(0, -120)  # the question above the answer stays in view
    page.wait_for_timeout(500)


def what_if(page: Page, address: str) -> None:
    page.goto(address + "/supply-risk")
    shots.settle(page)
    panel = page.locator(".st-key-what_if_panel")
    slider = panel.get_by_role("slider").first
    slider.focus()
    for _ in range(10):  # no video here, so keys are fine
        slider.press("ArrowRight")
    shots.settle(page)
    panel.get_by_role("combobox", name="Expedite PO").click()
    page.get_by_role("option").first.click()
    shots.settle(page)
    panel.scroll_into_view_if_needed()
    page.mouse.wheel(0, -40)
    page.wait_for_timeout(500)


PICTURES = {
    "1_architecture": architecture,
    "2_data_health": data_health,
    "3_supply_risk_order": supply_risk,
    "4_analyst_verified": analyst,
    "5_what_if": what_if,
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    port = shots.free_port()
    address = f"http://localhost:{port}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        app = subprocess.Popen([sys.executable, shots.__file__, "--serve", folder, str(port)])
        try:
            shots.wait_until_up(address, app)
            with sync_playwright() as p:
                browser = p.chromium.launch()
                warm = browser.new_page(viewport=VIEW)
                warm.goto(address + "/")
                warm.get_by_text("Data health").first.wait_for(timeout=180_000)
                warm.close()
                for name, make in PICTURES.items():
                    page = browser.new_context(viewport=VIEW).new_page()  # a fresh visitor
                    make(page, address)
                    page.screenshot(path=OUT / f"{name}.png")
                    page.context.close()
                    print(f"docs/gallery/{name}.png")
                browser.close()
        finally:
            app.terminate()
            app.wait(timeout=20)


if __name__ == "__main__":
    main()
