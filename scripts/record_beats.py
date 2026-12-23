"""Screen recordings for the demo video: one clean webm clip per beat, of a 1440 x 900 window
drawn at twice the pixels (2880 x 1800), so the video can zoom in and stay sharp.

    uv run python scripts/record_beats.py                 every beat but the two live ones
    uv run python scripts/record_beats.py what_if         one beat
    uv run python scripts/record_beats.py live_answer     a live one, only when named

It runs the app the same way as scripts/screenshots.py (its own data, a stored model and a stand-in
for Google Sheets, so nothing is sent anywhere and no model is called). The two LIVE beats are the
exception, and run only when named: 10_live_answer types a question into the deployed app, which
makes one real model call, and 11_real_sheet opens the real workbook, signed out, through the
view-only link in SHEETS_VIEW_URL (read from .env, never printed). Each beat gets a fresh
visitor; whatever has to happen before the beat starts (loading, hiding the first visit note) is
cut off with ffmpeg, so a clip starts on a finished page. Headless Chromium draws no cursor, and
every scroll moves in small steps, so nothing jumps. The clips go to video.local/, which git
ignores. ffmpeg must be on the PATH; it is a tool for this script, not a project dependency.
"""

import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import settings  # noqa: E402
from ai import saved  # noqa: E402
from scripts import screenshots as shots  # noqa: E402

OUT = ROOT / "video.local"
VIEW = {"width": 1440, "height": 900}
SCALE = 2  # drawn at twice the pixels, so a clip is 2880 x 1800 and stays sharp when zoomed
CLIP = {"width": VIEW["width"] * SCALE, "height": VIEW["height"] * SCALE}
# Chromium's screencast, which Playwright's video records, sends frames at the window's size in
# CSS pixels even with device_scale_factor 2: the page filled only the top left 1440 x 900 of each
# 2880 x 1800 frame, the rest grey. With this flag the frames carry every device pixel.
LAUNCH = [f"--force-device-scale-factor={SCALE}"]
EDGE = 1.0  # seconds a clip holds still at its start and at its end
PAUSE = 1.0  # seconds to rest on each thing the viewer should read


class Beat:
    """One recording: `mark()` says where the clip starts, `pause()` rests on what is shown."""

    def __init__(self, page: Page, start: float):
        self.page, self.start, self.begin = page, start, 0.0
        self.cuts: list[list[float]] = []  # stretches to leave out, such as a long wait

    def now(self) -> float:
        return time.monotonic() - self.start

    def mark(self) -> None:
        self.begin = self.now()

    def cut_from(self) -> None:
        self.cuts.append([self.now(), self.now()])

    def cut_to(self) -> None:
        self.cuts[-1][1] = self.now()

    def pause(self, seconds: float = PAUSE) -> None:
        self.page.wait_for_timeout(seconds * 1000)

    def scroll(self, pixels: int, steps: int = 12) -> None:
        """Scroll smoothly where the mouse rests, in small steps."""
        for _ in range(steps):
            self.page.mouse.wheel(0, pixels / steps)
            self.page.wait_for_timeout(45)
        self.page.wait_for_timeout(300)

    def settle(self) -> None:
        shots.settle(self.page)


def _hide_note(beat: Beat) -> None:
    """A fresh visitor sees the first visit note on Data health; the video shows the page."""
    hide = beat.page.get_by_role("button", name="Hide", exact=True)
    if hide.count():
        hide.click()
        beat.settle()


# -------------------------------------------------------------------- the beats


def _picture(name: str, source: Path, style: str) -> Path:
    """A page that shows one picture on the brand's cream, centred."""
    page = Path(tempfile.gettempdir()) / f"yupana_{name}.html"
    page.write_text(
        "<!doctype html><html><body style='margin:0;height:100vh;display:flex;"
        "align-items:center;justify-content:center;background:#F6F3EA'>"
        f"<img id='picture' data-src='{source.as_uri()}' style='{style}'></body></html>",
        encoding="utf-8",
    )
    return page


def _show(beat: Beat, page: Path) -> None:
    """Open the cream page first, start the clip, then load the picture, so the clip opens on
    cream and an animation starts in the clip, not before it."""
    beat.page.goto(page.as_uri())
    beat.pause(0.5)
    beat.mark()
    beat.page.evaluate("const p = document.getElementById('picture'); p.src = p.dataset.src")


def intro(beat: Beat, address: str) -> None:
    """The animated lockup on the brand's cream, as the video opens."""
    lockup = ROOT / "assets" / "brand" / "yupana-lockup-animated.svg"
    _show(beat, _picture("intro", lockup, "height:180px"))
    beat.pause(4.5)


def data_health(beat: Beat, address: str) -> None:
    """The health score and the four checks, then the duplicate supplier and its merge."""
    beat.page.goto(address + "/")
    beat.settle()
    _hide_note(beat)
    beat.page.mouse.move(800, 500)
    beat.mark()
    beat.pause(EDGE)  # still, before anything moves
    merge = beat.page.locator(".st-key-merge")
    box = merge.bounding_box()
    beat.scroll(int(box["y"]) - 160, steps=18)
    beat.pause(3)
    beat.page.get_by_role("button", name="Open duplicate").click()
    beat.page.get_by_role("dialog").wait_for()
    beat.settle()
    beat.pause(EDGE)  # still, at the end


def supply_risk_drawer(beat: Beat, address: str) -> None:
    """The orders at risk, then one order opened: the chain, the reasons and the POs."""
    beat.page.goto(address + "/supply-risk")
    beat.settle()
    beat.page.mouse.move(800, 500)
    beat.mark()
    beat.pause(EDGE)  # still, before anything moves
    shots.open_first_order(beat.page)
    beat.settle()
    beat.pause(3)
    beat.page.mouse.move(1100, 500)
    beat.scroll(600, steps=16)
    beat.pause(EDGE)  # still, at the end


def what_if(beat: Beat, address: str) -> None:
    """The radar supplier ships 10 days later; then one of its POs is expedited."""
    beat.page.goto(address + "/supply-risk")
    beat.settle()
    panel = beat.page.locator(".st-key-what_if_panel")
    panel.scroll_into_view_if_needed()
    beat.settle()
    beat.mark()
    beat.pause(EDGE)  # still, before anything moves
    # The slider is a hidden range input inside its visible thumb, which sits on the track.
    slider = panel.get_by_role("slider").first
    most = int(slider.get_attribute("max"))
    thumb = slider.locator("xpath=../..").bounding_box()
    track = slider.locator("xpath=../../..").bounding_box()
    x, y = thumb["x"] + thumb["width"] / 2, thumb["y"] + thumb["height"] / 2
    target = track["x"] + track["width"] * 10 / most
    beat.page.mouse.move(x, y)
    beat.page.mouse.down()
    for step in range(1, 25):  # one smooth drag: Streamlit runs once, on release
        beat.page.mouse.move(x + (target - x) * step / 24, y)
        beat.page.wait_for_timeout(30)
    beat.page.mouse.up()
    beat.settle()
    for _ in range(3):  # land on exactly +10 days
        value = int(slider.input_value())
        if value == 10:
            break
        slider.press("ArrowRight" if value < 10 else "ArrowLeft")
        beat.settle()
    beat.pause(2.5)
    panel.get_by_role("combobox", name="Expedite PO").click()
    beat.page.wait_for_timeout(500)
    beat.page.get_by_role("option").first.click()
    beat.settle()
    beat.pause(EDGE)  # still, at the end


def analyst(beat: Beat, address: str) -> None:
    """A saved answer: how it was read, the Verified badge, then the SQL tab."""
    beat.page.goto(address + "/analyst")
    beat.settle()
    beat.mark()
    beat.pause(EDGE)  # still, before anything moves
    shots.ask_demo_question(beat.page)
    beat.settle()
    read = beat.page.get_by_text("I read this as", exact=False).first
    read.scroll_into_view_if_needed()
    beat.pause(3)
    beat.page.get_by_text("Verified", exact=False).first.scroll_into_view_if_needed()
    beat.pause(2)
    beat.page.get_by_role("tab", name="SQL").first.click()
    beat.settle()
    beat.pause(EDGE)  # still, at the end


def _says_no(beat: Beat, address: str, question: str) -> None:
    """A question typed into the Analyst, and the saved reply that says no, held to be read."""
    reply = saved.load()[question]["plan"]["message"]
    beat.page.goto(address + "/analyst")
    beat.settle()
    box = beat.page.get_by_test_id("stChatInputTextArea")
    box.click()
    beat.mark()
    beat.pause(EDGE)  # still, before anything moves
    box.press_sequentially(question, delay=20)
    beat.pause(0.2)
    box.press("Enter")
    beat.page.get_by_text(reply[:40], exact=False).wait_for(timeout=60_000)
    beat.pause(EDGE)  # still, at the end


def refusal(beat: Beat, address: str) -> None:
    """Asked to delete a record, Yupana says calmly that it does not change the data."""
    _says_no(beat, address, "Delete the duplicate supplier")


def clarify(beat: Beat, address: str) -> None:
    """Asked something vague, Yupana asks a question back instead of guessing."""
    _says_no(beat, address, "How are we doing?")


def sheets(beat: Beat, address: str) -> None:
    """The workbook made and checked, then the same workbook as an .xlsx download."""
    beat.page.goto(address + "/analyst")
    beat.settle()
    beat.mark()
    beat.pause(EDGE)  # still, before anything moves
    beat.page.get_by_role("button", name="Hand off to Sheets").first.click()
    beat.pause(1.5)  # "Writing to Google Sheets…" is seen, then the wait is cut
    beat.cut_from()
    beat.page.get_by_text("Workbook ready").wait_for(timeout=120_000)
    beat.settle()
    beat.cut_to()
    beat.pause(3.5)
    with beat.page.expect_download() as download:
        beat.page.get_by_role("button", name="Download .xlsx").first.click()
        beat.pause(0.6)  # the click is seen, then the wait for the file is cut
        beat.cut_from()
    download.value.save_as(OUT / "yupana_demo.xlsx")
    beat.settle()
    beat.cut_to()
    beat.pause(EDGE)  # still, at the end


def architecture(beat: Beat, address: str) -> None:
    """The architecture picture, held long enough to read left to right."""
    picture = _picture("architecture", ROOT / "docs" / "architecture.svg",
                       "width:94vw;height:94vh;object-fit:contain;background:white")  # fmt: skip
    _show(beat, picture)
    beat.pause(7)


LIVE_APP = "https://yupana.streamlit.app"
# Typed, not picked from the chips. It must not be a saved question, which replays with no
# call: this is the tour's question without its comma, so it reads the same in the video.
LIVE_QUESTION = "Which production orders next month are at risk and why?"


def live_answer(beat: Beat, address: str) -> None:
    """A question typed into the deployed app and answered live: the time, model, tokens and cost
    line, then the Verified badge. One real model call."""
    page = beat.page
    page.goto(LIVE_APP + "/analyst", wait_until="domcontentloaded", timeout=90_000)
    wake = page.get_by_role("button", name="Yes, get this app back up")
    if wake.count():
        wake.click()
    frame = page.frame_locator("iframe[src*='/~/+/']")  # Community Cloud draws the app in it
    box = frame.get_by_test_id("stChatInputTextArea")
    box.wait_for(timeout=180_000)
    page.wait_for_timeout(3000)
    box.click()
    beat.mark()
    beat.pause(EDGE)  # still, before anything moves
    box.press_sequentially(LIVE_QUESTION, delay=20)
    beat.pause(0.2)
    box.press("Enter")
    beat.pause(1.5)  # "Counting…" is seen, then the wait for the model is cut
    beat.cut_from()
    spent = frame.locator(".yp-spent").last
    spent.wait_for(timeout=180_000)
    frame.locator(".yp-verified").last.wait_for(timeout=60_000)
    page.wait_for_timeout(1500)
    beat.cut_to()
    words = spent.inner_text()
    if " tokens" not in words or " s · " not in words:  # a saved answer says no model was called
        raise SystemExit(f"10_live_answer: not a live answer ({words!r})")
    print(f"10_live_answer: {words}")
    for selector, at in ((".yp-spent", 560), (".yp-verified", 330)):
        _glide(beat, frame, selector, at)
        beat.pause(2)
    beat.pause(EDGE)  # still, at the end


# Moves the app's scroll so the last `selector` sits `at` pixels from the top, in 16 steps. It is
# measured inside the app's page: at twice the pixels, positions read from outside Community
# Cloud's iframe came out halved, and the chat's pinned scroll ignores scrollIntoView.
GLIDE = """async (body, [selector, at]) => {
  const box = document.querySelector('[data-testid="stAppScrollToBottomContainer"]');
  const target = [...document.querySelectorAll(selector)].pop();
  const step = (target.getBoundingClientRect().top - at) / 16;
  for (let i = 0; i < 16; i++) {
    box.scrollTop += step;
    await new Promise((done) => setTimeout(done, 40));
  }
}"""


def _glide(beat: Beat, frame, selector: str, at: int) -> None:
    frame.locator("body").evaluate(GLIDE, [selector, at])
    beat.page.wait_for_timeout(300)


def real_sheet(beat: Beat, address: str) -> None:
    """The real workbook, signed out: a Scorecard cell's XLOOKUP in the formula bar, then the
    Check tab's TRUE column. The link comes from .env and is never printed."""
    link = settings.get("SHEETS_VIEW_URL")
    if not link.startswith("https://docs.google.com/spreadsheets/d/"):
        raise SystemExit("11_real_sheet: set SHEETS_VIEW_URL in .env to the view-only link")
    page = beat.page
    page.goto(link, wait_until="load", timeout=90_000)
    tab = page.locator(".docs-sheet-tab-name")
    tab.first.wait_for(timeout=60_000)
    tab.filter(has_text="Scorecard").first.click()
    page.wait_for_timeout(3000)
    beat.mark()
    beat.pause(EDGE)  # still, before anything moves
    page.mouse.click(257, 223)  # B3, the first supplier's name: an XLOOKUP into Suppliers
    beat.pause(0.3)
    formula = page.locator("#t-formula-bar-input").inner_text()
    if "XLOOKUP" not in formula:
        raise SystemExit("11_real_sheet: Scorecard B3 shows no XLOOKUP in the formula bar")
    beat.pause(2)
    tab.filter(has_text="Check").first.click()
    page.wait_for_timeout(1200)
    # Match, column D: TRUE in every row. Selected from D4 down (a click on the column's header
    # opens a sort menu over it).
    page.mouse.click(698, 243)
    page.keyboard.down("Shift")
    page.mouse.click(698, 831)
    page.keyboard.up("Shift")
    beat.pause(2)
    beat.pause(EDGE)  # still, at the end


BEATS: dict[str, Callable[[Beat, str], None]] = {
    "01_intro": intro,
    "02_data_health": data_health,
    "03_supply_risk_drawer": supply_risk_drawer,
    "04_what_if": what_if,
    "05_analyst": analyst,
    "06_sheets": sheets,
    "07_architecture": architecture,
    "08_refusal": refusal,
    "09_clarify": clarify,
    "10_live_answer": live_answer,
    "11_real_sheet": real_sheet,
}
LIVE = ("10_live_answer", "11_real_sheet")  # recorded only when named: see the top of this file


def trim(video: Path, begin: float, out: Path, cuts: list[list[float]] = ()) -> None:
    """Keep the clip from `begin` on, without the `cuts`, as VP9 webm."""
    keep = "".join(f"*not(between(t,{a - begin:.2f},{b - begin:.2f}))" for a, b in cuts)
    cut = ["-vf", f"select='1{keep}',setpts=N/FRAME_RATE/TB"] if cuts else []
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{begin:.2f}", "-i", str(video), *cut,
         "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "30", "-an", str(out)],
        check=True,
    )  # fmt: skip


def main(names: list[str]) -> None:
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg is not on the PATH; install it to cut the clips.")
    wanted = [n for n in BEATS if any(n.endswith(x) or n == x for x in names)]
    wanted = wanted if names else [n for n in BEATS if n not in LIVE]
    if not wanted:
        raise SystemExit(f"No beat {', '.join(names)}. There are: {', '.join(BEATS)}")
    OUT.mkdir(exist_ok=True)
    port = shots.free_port()
    address = f"http://localhost:{port}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        app = subprocess.Popen([sys.executable, shots.__file__, "--serve", folder, str(port)])
        try:
            shots.wait_until_up(address, app)
            with sync_playwright() as p:
                browser = p.chromium.launch(args=LAUNCH)
                warm = browser.new_page(viewport=VIEW)  # the first visitor waits for the data
                warm.goto(address + "/")
                warm.get_by_text("Data health").first.wait_for(timeout=180_000)
                warm.close()
                for name in wanted:
                    videos = Path(folder) / "video" / name
                    context = browser.new_context(viewport=VIEW, device_scale_factor=SCALE,
                                                  record_video_dir=str(videos),
                                                  record_video_size=CLIP)  # fmt: skip
                    beat = Beat(context.new_page(), time.monotonic())
                    BEATS[name](beat, address)
                    context.close()
                    trim(next(videos.glob("*.webm")), beat.begin, OUT / f"{name}.webm",
                         beat.cuts)  # fmt: skip
                    print(f"{name}.webm  from {beat.begin:.1f} s")
                browser.close()
        finally:
            app.terminate()
            app.wait(timeout=20)


if __name__ == "__main__":
    main(sys.argv[1:])
