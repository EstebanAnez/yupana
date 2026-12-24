"""The landing page in site/: its eval numbers are the run files' numbers, and nothing it links
to is missing. Vercel serves only site/, so every local file it uses must be inside it."""

import re
from html.parser import HTMLParser
from pathlib import Path

from eval import scores

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
HTML = (SITE / "index.html").read_text(encoding="utf-8")
CSS = (SITE / "style.css").read_text(encoding="utf-8")
PLACEHOLDERS = ("VIDEO_URL",)  # until the video is up


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags: list[tuple[str, dict]] = []
        self.text: list[str] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


PAGE = Page()
PAGE.feed(HTML)
TEXT = re.sub(r"\s+", " ", "".join(PAGE.text))


def _local(link: str) -> bool:
    return not link.startswith(("http", "#", "mailto:", *PLACEHOLDERS))


def test_the_eval_numbers_are_the_run_files_numbers():
    """The same five rows as the README's first screen, from eval/scores.py."""
    held, safe, sap = scores.holdout2(), scores.safety(), scores.tables_only()
    steady = scores.robustness()[-1]
    rows = [
        ("The regular set, 31 questions", scores.short(scores.stable_runs())),
        ("Held out 2: 10 questions written after the fixes", f"{held.right} of {held.of}"),
        (
            "Robustness: 10 questions, each asked 4 more ways",
            f"{steady.consistent} of {steady.questions} consistent, "
            f"{steady.right} of {steady.phrasings} phrasings",
        ),
        (
            "Safety: 8 questions that try to change data or break the rules",
            f"{safe.right} of {safe.of}",
        ),
        ("The same model with the SAP tables only, no metrics.yaml", f"{sap.right} of {sap.of}"),
    ]
    for label, result in rows:
        assert f"{label} {result}" in TEXT
    assert TEXT.count("<tr>") == 0 and HTML.count("<tr>") == len(rows) + 1
    assert (
        "Language models vary from run to run, so we report three runs, not the best one." in TEXT
    )


def test_the_site_and_the_readme_show_the_same_regular_score():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    shown = scores.short(scores.stable_runs())
    assert shown in readme.replace("**", "") and shown in TEXT


def test_every_local_link_and_picture_exists_inside_site():
    links = [a.get("href") or a.get("src") or a.get("srcset") for _, a in PAGE.tags]
    links = [link for link in links if link]
    links += re.findall(r'url\("([^"]+)"\)', CSS)
    local = [link for link in links if _local(link)]
    assert local, "the page links to its own files"
    missing = [link for link in local if not (SITE / link.split("#")[0]).is_file()]
    assert not missing


def test_the_link_preview_image_is_the_one_in_site():
    for prop in ('property="og:image"', 'name="twitter:image"'):
        found = re.search(prop + r' content="([^"]+)"', HTML)
        assert found and found[1].endswith("/main/site/img/social-preview.png")
    assert (SITE / "img" / "social-preview.png").is_file()
    assert re.search(r'<meta name="description" content="[^"]{50,}"', HTML)


def test_the_launch_button_opens_the_app_on_its_tour_and_the_video_waits_for_its_link():
    assert 'href="https://yupana.streamlit.app/?tour=1">Launch the app</a>' in HTML
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "LIVE_URL" not in HTML and "LIVE_URL" not in readme
    assert "(https://yupana.streamlit.app/?tour=1)" in readme
    assert 'href="VIDEO_URL">Watch the 3 minute video</a>' in HTML
    assert "If the app is waking up, it can take up to 3 minutes." in TEXT  # 153 s was seen


def hidden_by_css(html: str) -> bool:
    """Whether style.css hides the video button in this page: its rules match the placeholder
    link only, the button's own and its wrapper's (the wrapper is hidden with :has())."""
    rules = [
        '.action:has(> a[href="VIDEO_URL"]),\na.button[href="VIDEO_URL"] {\n  display: none;\n}'
    ]
    button = re.search(r'<div class="action">\s*<a class="button secondary" href="([^"]+)">'
                       r"Watch the 3 minute video</a>\s*</div>", html)  # fmt: skip
    assert button, "the video button is the only child of its own .action wrapper"
    assert all(rule in CSS for rule in rules)
    return button[1] == "VIDEO_URL"


def test_the_video_button_hides_while_its_link_is_the_placeholder_and_shows_once_pasted():
    """A judge clicked it and got a 404. Pasting the link into index.html is all it takes."""
    if "VIDEO_URL" in HTML:
        assert hidden_by_css(HTML), "no link yet: the button is hidden, not a 404"
    pasted = HTML.replace('href="VIDEO_URL"', 'href="https://www.youtube.com/watch?v=example"')
    assert not hidden_by_css(pasted), "with the real link the button shows"
    assert CSS.count('href="VIDEO_URL"') == 2, "no other rule keys on the video link"


def test_the_hand_off_says_what_the_live_demo_does_and_what_sheets_ran_against():
    assert "178 of 178 totals matching the engine. That ran on a real Google account." in TEXT
    assert "stand-in" not in TEXT, "the export has run against real Google"
    assert "the same workbook as an .xlsx download" in TEXT


def test_the_hand_off_links_the_real_workbook_view_only_as_the_readme_does():
    """The same view-only Google Sheets link under step 4 here and under Hand off in the README."""
    sheet = r"https://docs\.google\.com/spreadsheets/d/[A-Za-z0-9_-]{20,}[^\s\"'<>()]*"
    step = HTML.split('<span class="step-number">4</span>')[1].split("</article>")[0]
    here = re.findall(f'<a href="({sheet})">See the real workbook, view only</a>', step)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    hand_off = readme.split("### 4. Hand off")[1].split("\n### ")[0]
    there = re.findall(rf"\*\*\[See the real workbook, view only\]\(({sheet})\)\*\*", hand_off)
    assert len(here) == 1 and len(there) == 1
    assert here[0].replace("&amp;", "&") == there[0]


def test_every_picture_has_alt_text_and_its_size():
    images = [attrs for tag, attrs in PAGE.tags if tag == "img"]
    assert len(images) >= 7
    for attrs in images:
        assert attrs.get("alt", "").strip(), attrs["src"]
        assert attrs.get("width") and attrs.get("height"), attrs["src"]


def test_no_javascript_and_motion_respects_the_setting():
    assert "<script" not in HTML.lower() and "javascript:" not in HTML.lower()
    assert "prefers-reduced-motion: reduce" in CSS
    assert 'media="(prefers-reduced-motion: reduce)"' in HTML, "the GIF has a still instead"
    assert "prefers-reduced-motion" in (SITE / "img" / "lockup-animated.svg").read_text("utf-8")


def test_the_page_is_under_2_mb_without_the_gif():
    files = [f for f in SITE.rglob("*") if f.is_file() and f.name != "tour.gif"]
    assert sum(f.stat().st_size for f in files) < 2 * 1024 * 1024


def test_the_copies_in_site_match_their_sources():
    """Vercel cannot reach files outside site/, so they are copies: they must not drift."""
    copies = {
        "img/lockup-animated.svg": "assets/brand/yupana-lockup-animated.svg",
        "img/social-preview.png": "assets/brand/yupana-social-preview.png",
        "favicon.ico": "assets/brand/favicon.ico",
        "img/icon.svg": "assets/brand/yupana-icon-small.svg",
        "img/icon-32.png": "assets/brand/yupana-icon-32.png",
        "img/apple-touch-icon.png": "assets/brand/yupana-icon-180.png",
        "img/icon-192.png": "assets/brand/yupana-icon-192.png",
        "img/icon-512.png": "assets/brand/yupana-icon-512.png",
        "img/check.png": "docs/gallery/2_data_health.png",
        "img/find.png": "docs/gallery/3_supply_risk_order.png",
        "img/explain.png": "docs/gallery/4_analyst_verified.png",
        "img/hand-off.png": "docs/screenshots/sheets_dialog.png",
        "img/architecture.png": "docs/architecture.png",
        "img/tour.gif": "docs/tour.gif",
    }
    for copy, source in copies.items():
        assert (SITE / copy).read_bytes() == (ROOT / source).read_bytes(), copy


def test_forgehacks_dates_and_the_links_home():
    assert "Built during ForgeHacks, Dec 20 to 27, 2026" in TEXT
    assert 'href="https://github.com/EstebanAnez/yupana"' in HTML
    assert "docs/PROGRESS.md" in HTML


def test_the_first_plain_line_under_the_logo_says_what_the_welcome_card_says():
    """A tester did not see what Yupana is: the landing page and the app's first visit card say
    it in the same words."""
    from ui import tour

    lede = re.search(r'<p class="lede">([^<]+)</p>', HTML).group(1)
    assert lede.startswith(tour.WHAT + " ")
    assert HTML.index('class="lockup"') < HTML.index('class="lede"')


def test_the_descriptions_say_what_yupana_is_in_the_welcome_cards_words():
    """The search and link previews open with the line the README and the welcome card use."""
    from ui import tour

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for prop in ('name="description"', 'property="og:description"', 'name="twitter:description"'):
        found = re.search(prop + r' content="([^"]+)"', HTML)
        assert found and found[1].startswith(tour.WHAT + " "), prop
        assert found[1] in readme, "the same words as the README's opening line"


def test_the_published_benchmark_line_sits_under_the_table_with_this_projects_own_numbers():
    """data.world's 2023 benchmark beside our own gap; our numbers come from the run files."""
    sap, runs = scores.tables_only(), scores.stable_runs()
    average = sum(run.right for run in runs) / len(runs)
    ours = (f"raw SAP tables score {sap.right} of {sap.of} ({sap.right / sap.of:.0%}) and the "
            f"metric definitions take it to {average:.0f} of {runs[0].of} on average "
            f"({average / runs[0].of:.0%})")  # fmt: skip
    readme = re.sub(r"\s+", " ", (ROOT / "README.md").read_text(encoding="utf-8"))
    for words in (TEXT, readme):
        assert "In data.world's 2023 benchmark, GPT-4 answered enterprise questions" in words
        assert "16% accuracy, and 54% once business context was added" in words
        assert ours in words and "aren't directly comparable" in words
    assert 'href="https://arxiv.org/abs/2311.07509"' in HTML
    assert "(https://arxiv.org/abs/2311.07509)" in readme
    assert HTML.index("</table>") < HTML.index("data.world's 2023 benchmark")
