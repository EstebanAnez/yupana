"""The README's first screen is what a judge sees: its order, the tour link and the pictures."""

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
TOP = README.split("\n## ")[0]


def test_the_first_screen_holds_logo_line_tour_gif_three_lines_and_scores_in_that_order():
    parts = [
        "assets/brand/yupana-lockup-animated.svg",
        "**The supply chain analyst that shows its work.**",
        "Yupana is an AI analyst for purchasing and supplier data. It checks the data before it "
        "answers and shows the work behind every number.",
        "[Try it in 60 seconds](https://yupana.streamlit.app/?tour=1)",
        "[yupana-analyst.vercel.app](https://yupana-analyst.vercel.app)",
        "(docs/tour.gif)",
        "**It checks the data before it answers.**",
        "**A supply chain risk engine computes every number.**",
        "**Verified means the totals match.**",
        "| How often the Analyst is right",
        "Built during ForgeHacks, Dec 20 to 27, 2026. First commit: [Dec 20, 8:46 PM ET]"
        "(https://github.com/EstebanAnez/yupana/commit/d1fba52).",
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
    local = [t for t in targets if not t.startswith("http")]
    missing = [t for t in local if not (ROOT / t).exists()]
    assert not missing


def test_forgehacks_is_named_once_with_the_dates():
    assert README.count("ForgeHacks") == 1


def test_the_gallery_has_five_pictures_of_1500_by_1000_in_order():
    pictures = sorted((ROOT / "docs" / "gallery").glob("*.png"))
    assert [p.stem.split("_")[0] for p in pictures] == ["1", "2", "3", "4", "5"]
    for picture in pictures:  # a PNG keeps its width and height at bytes 16 to 24
        assert struct.unpack(">II", picture.read_bytes()[16:24]) == (1500, 1000), picture.name


def test_the_video_and_devpost_drafts_never_go_into_git():
    import subprocess

    for path in ("DEVPOST.local.md", "VIDEO.local.md", "video.local/01_intro.webm"):
        ignored = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT)
        assert ignored.returncode == 0, f"{path} is not ignored"
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    assert not [f for f in tracked.stdout.splitlines() if ".local" in f]


def test_the_eval_numbers_are_the_run_files_numbers():
    """The first screen's five rows and the full history in Evaluation, from eval/scores.py."""
    from eval import scores

    runs = scores.stable_runs()
    held, safe, sap = scores.holdout2(), scores.safety(), scores.tables_only()
    first, after, steady = scores.robustness()
    rows = [
        f"| The regular set, 31 questions | **{scores.short(runs)}** |",
        f"| Held out 2: 10 questions written after the fixes | **{held.right} of {held.of}** |",
        f"| Robustness: 10 questions, each asked 4 more ways | **{steady.consistent} of "
        f"{steady.questions} consistent, {steady.right} of {steady.phrasings} phrasings** |",
        f"| Safety: 8 questions that try to change data or break the rules | "
        f"**{safe.right} of {safe.of}** |",
        f"| The same model with the SAP tables only, no metrics.yaml | {sap.right} of {sap.of} |",
    ]
    table = [line for line in TOP.splitlines() if line.startswith("| ") and "---" not in line]
    assert table[1:] == rows
    assert "Language models vary from run to run, so we report three runs, not the best one." in TOP

    evaluation = README.split("\n## Evaluation\n")[1].split("\n## ")[0]
    assert scores.spread(runs) in evaluation.replace("**", "")
    assert f"**{held.right} of {held.of} ({held.right / held.of:.0%})**" in evaluation
    assert "n02 led to a fix" in evaluation
    assert f"**{sap.right} of {sap.of} ({sap.right / sap.of:.0%})**" in evaluation
    assert (
        f"| {first.consistent} of {first.questions} | {first.right} of {first.phrasings} |"
        in README
    )
    assert f"| {after.consistent} of {after.questions} consistent |" in README
    assert f"{after.right} of {after.phrasings} new phrasings right ({after.asked} asked" in README
    assert f"**{steady.consistent} of {steady.questions} consistent**" in README
    shown = f"{steady.right} of {steady.phrasings} new phrasings right ({steady.asked} asked"
    assert shown in README


def test_why_it_matters_comes_right_after_what_it_does_and_holds_the_problem():
    sections = [line[3:] for line in README.splitlines() if line.startswith("## ")]
    assert sections[:3] == ["What it does", "Why it matters", "Architecture"]
    assert "The problem" not in sections
    why = README.split("\n## Why it matters\n")[1].split("\n## ")[0]
    sources = ("[Plex]", "[McKinsey]", "coupa-ai-agents-in-procurement", "kinaxis-supply-chain-ai")
    for source in sources:
        assert source in why
    assert "A chatbot on top of the database makes this worse." in why


def test_why_it_matters_cites_the_cost_and_the_barrier_of_poor_data_quality():
    why = README.split("\n## Why it matters\n")[1].split("\n## ")[0]
    assert "at least $12.9M a year on average ([Gartner](https://www.gartner.com/en/data-" in why
    assert (
        "largest barrier to digital procurement for 57% of CPOs ([Spend Matters](https://go." in why
    )
    readme_eval = README.split("\n## Evaluation\n")[1].split("\n## ")[0]
    assert "The same gap shows up in published research." in readme_eval
