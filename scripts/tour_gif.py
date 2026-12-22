"""docs/tour.gif: about 20 seconds of the 60 second tour, recorded in Chromium.

    uv run python scripts/tour_gif.py

It runs the app the same way as scripts/screenshots.py (its own data, a stored model and a stand-in
for Google Sheets, so nothing is sent anywhere), opens ?tour=1, presses each Next, then turns
Playwright's video into a GIF with ffmpeg. ffmpeg must be on the PATH; it is not a project
dependency, only a tool for this one picture.
"""

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import screenshots as shots  # noqa: E402

OUT = ROOT / "docs" / "tour.gif"
VIEW = {"width": 1280, "height": 800}
GIF_WIDTH, FPS = 880, 6
MAX_BYTES = 8 * 1024 * 1024


def walk(page: Page, address: str, start: float) -> list[tuple[float, float]]:
    """The tour as a visitor takes it. Returns the stretches of the video worth keeping, in
    seconds from `start`: each card once it is on screen, not the loading in between."""
    kept = []

    def hold(seconds: float) -> None:
        begin = time.monotonic() - start
        page.wait_for_timeout(seconds * 1000)
        kept.append((begin, time.monotonic() - start))

    page.goto(address + "/?tour=1")
    page.get_by_text("Before any answer", exact=False).first.wait_for(timeout=120_000)
    shots.settle(page)
    hold(3.5)  # step 1: the checks
    page.get_by_role("button", name="Next: what breaks").click()
    page.locator(".st-key-tour_drawer_next button").wait_for(timeout=60_000)
    shots.settle(page)
    hold(4.5)  # step 2: the order drawer and why it is at risk
    page.locator(".st-key-tour_drawer_next button").click()
    page.get_by_text("Saved answer, no live call").wait_for(timeout=60_000)
    shots.settle(page)
    page.mouse.move(700, 400)
    page.mouse.wheel(0, -4000)  # the page scrolls to the chat by itself: show the card first
    page.wait_for_timeout(400)
    hold(3)  # step 3: ask why
    page.mouse.wheel(0, 520)
    page.wait_for_timeout(300)
    hold(3)  # the answer and its Verified badge
    page.get_by_role("button", name="Next: hand off").first.click()
    shots.settle(page)
    hold(2)  # step 4: hand off
    page.locator(".st-key-tour_send button").click()
    page.get_by_role("dialog").wait_for(timeout=60_000)
    shots.settle(page)
    hold(4.5)  # the workbook, with its Check tab read back
    return kept


def to_gif(video: Path, kept: list[tuple[float, float]]) -> None:
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg is not on the PATH; install it to make the GIF.")
    keep = "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in kept)
    scale = (f"select='{keep}',setpts=N/FRAME_RATE/TB,fps={FPS},"
             f"scale={GIF_WIDTH}:-1:flags=lanczos")  # fmt: skip
    palette = video.with_suffix(".png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf",
                    f"{scale},palettegen=max_colors=96:stats_mode=diff", str(palette)],
                   check=True)  # fmt: skip
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(palette),
                    "-lavfi", f"{scale}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4"
                    ":diff_mode=rectangle", "-loop", "0", str(OUT)], check=True)  # fmt: skip


def main() -> None:
    port = shots.free_port()
    address = f"http://localhost:{port}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        app = subprocess.Popen([sys.executable, shots.__file__, "--serve", folder, str(port)])
        try:
            shots.wait_until_up(address, app)
            videos = Path(folder) / "video"
            with sync_playwright() as p:
                browser = p.chromium.launch()
                # Warm the app up first, so the recording starts on a page, not a loader.
                warm = browser.new_page(viewport=VIEW)
                warm.goto(address + "/")
                warm.get_by_text("Data health").first.wait_for(timeout=120_000)
                warm.close()
                context = browser.new_context(viewport=VIEW, record_video_dir=str(videos),
                                              record_video_size=VIEW)  # fmt: skip
                start = time.monotonic()
                page = context.new_page()  # the video starts with the page
                kept = walk(page, address, start)
                context.close()
                browser.close()
            to_gif(next(videos.glob("*.webm")), kept)
        finally:
            app.terminate()
            app.wait(timeout=20)
    size = OUT.stat().st_size
    print(f"Wrote {OUT}: {size / 1024 / 1024:.1f} MB")
    if size > MAX_BYTES:
        raise SystemExit("The GIF is over 8 MB: lower FPS or GIF_WIDTH.")


if __name__ == "__main__":
    main()
