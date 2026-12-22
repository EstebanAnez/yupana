"""The README's first screen is what a judge sees: its order, the tour link and the pictures."""

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
TOP = README.split("\n## ")[0]


def test_the_first_screen_holds_logo_tagline_line_tour_gif_and_scores_in_that_order():
    parts = [
        "assets/brand/yupana-lockup-animated.svg",
        "**The supply chain analyst that shows its work.**",
        "Yupana is an AI analyst for SAP supply chain data. It checks the data before it "
        "answers and shows the work behind every number.",
        "Built during ForgeHacks, Dec 20 to 27, 2026. First commit: [Dec 20, 8:46 PM ET]"
        "(https://github.com/EstebanAnez/yupana/commit/d1fba52).",
        "[Try it in 60 seconds](LIVE_URL?tour=1)",
        "(docs/tour.gif)",
        "| With metrics.yaml |",
    ]
    places = [TOP.find(part) for part in parts]
    assert -1 not in places, [p for p, at in zip(parts, places, strict=True) if at == -1]
    assert places == sorted(places)


def test_the_tour_gif_is_under_8_mb():
    gif = ROOT / "docs" / "tour.gif"
    assert gif.read_bytes()[:6] in (b"GIF87a", b"GIF89a")
    assert gif.stat().st_size < 8 * 1024 * 1024


def test_the_architecture_png_is_1600_wide_and_both_pictures_are_linked():
    png = (ROOT / "docs" / "architecture.png").read_bytes()
    width, _ = struct.unpack(">II", png[16:24])
    assert width == 1600
    assert "(docs/architecture.png)" in README
    assert "(docs/architecture.svg)" in README


def test_every_local_link_and_picture_exists():
    import re

    targets = re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", README)
    targets += re.findall(r'<img src="([^"]+)"', README)
    local = [t for t in targets if not t.startswith(("http", "LIVE_URL"))]
    missing = [t for t in local if not (ROOT / t).exists()]
    assert not missing


def test_forgehacks_is_named_once_with_the_dates():
    assert README.count("ForgeHacks") == 1
