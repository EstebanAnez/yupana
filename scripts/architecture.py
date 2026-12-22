"""docs/architecture.svg and docs/architecture.png: how a question becomes a checked answer.

    uv run python scripts/architecture.py

The picture holds no numbers on purpose: every number Yupana shows comes from the engine, so a
drawing could only go stale. Brand colors from ui/palette.py; gold only on the Verified badge.
The PNG is the SVG rendered in Chromium with the brand fonts, 1600 px wide.
"""

import html
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ui.palette import CREAM, GOLD, INDIGO, INDIGO_50, INDIGO_100, INDIGO_400, NIGHT  # noqa: E402

GRAY_TEXT, GRAY_LINE = "#6A6D70", "#7A8B99"  # BRAND.md: secondary text, the gray chart series
WIDTH, HEIGHT = 1600, 860
COLUMN, GAP, LEFT, TOP = 236, 29, 22, 158
ROW = 62  # one item and the space under it
FONTS = (
    "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600"
    "&family=Space+Grotesk:wght@500;600;700&family=JetBrains+Mono:wght@400;500&display=swap"
)

# (step, title, what it does, items, kind of items): mono items are SAP or view names.
COLUMNS = [
    ("1 · RAW", "SAP tables", "As extracted, never edited",
     ["EKKO · EKPO", "EKET · EKBE", "LFA1 · MARD", "AFKO · RESB", "QALS · EINA"], "mono"),
    ("2 · CHECK", "Data health", "Flag, show, then exclude or merge",
     ["Duplicate supplier", "Price unit error", "Receipt before PO", "No promised date"], "text"),
    ("3 · CLEAN", "Clean views", "The only input to any metric",
     ["clean_vendors", "clean_EKPO", "clean_EKBE", "clean_EKET"], "mono"),
    ("4 · DEFINE", "Engine", "One metrics.yaml for code and the AI",
     ["Spend, savings", "Delivery, quality", "Order risk", "What-if"], "text"),
    ("5 · ANSWER", "Analyst", "Plans in words, checks in Python", [], "analyst"),
    ("6 · HAND OFF", "Hand off", "Live formulas, checked against the app",
     ["Five app pages", "Google Sheets", "Check tab", ".xlsx download", "Supplier brief"],
     "text"),
]  # fmt: skip

# The Analyst column: each step and who does it. The model never produces a number.
ANALYST = [
    ("Plan the question", "the model"),
    ("Guard the SQL", "Python · read only"),
    ("Run in DuckDB", "DuckDB"),
    ("Check numbers", "Python · every one"),
    ("Explain why", "the model"),
]


def e(words: str) -> str:
    return html.escape(words)


def wrap(words: str, width: int) -> list[str]:
    """Words in lines of at most `width` characters."""
    lines, line = [], ""
    for word in words.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return [*lines, line] if line else lines


INNER = COLUMN - 32  # the width of an item box


def item(x: int, y: int, words: str, kind: str) -> str:
    font = "mono" if kind == "mono" else "label"
    return (
        f'<rect x="{x}" y="{y}" width="{INNER}" height="48" rx="10" fill="white" '
        f'stroke="{INDIGO_100}" stroke-width="1.5"/>'
        f'<text x="{x + 14}" y="{y + 31}" class="{font}">{e(words)}</text>'
    )


def analyst_steps(x: int, y: int) -> str:
    parts = []
    for i, (words, who) in enumerate(ANALYST):
        top = y + i * 80
        model = who == "the model"
        dash = ' stroke-dasharray="7 5"' if model else ""
        stroke = INDIGO_400 if model else INDIGO
        parts.append(
            f'<rect x="{x}" y="{top}" width="{INNER}" height="56" rx="10" fill="white" '
            f'stroke="{stroke}" stroke-width="2.2"{dash}/>'
            f'<text x="{x + 14}" y="{top + 25}" class="label strong">{e(words)}</text>'
            f'<text x="{x + 14}" y="{top + 46}" class="tag">{e(who)}</text>'
        )
        if i < len(ANALYST) - 1:
            mid = x + INNER / 2
            parts.append(
                f'<line x1="{mid}" y1="{top + 58}" x2="{mid}" y2="{top + 76}" '
                f'stroke="{GRAY_LINE}" stroke-width="2" marker-end="url(#tip)"/>'
            )
    badge_y = y + len(ANALYST) * 80
    parts.append(
        f'<rect x="{x}" y="{badge_y}" width="{INNER}" height="46" rx="23" fill="{GOLD}"/>'
        f'<text x="{x + INNER / 2}" y="{badge_y + 30}" class="badge" '
        f'text-anchor="middle">✓ Verified</text>'
    )
    return "".join(parts)


def column(index: int) -> str:
    step, title, what, items, kind = COLUMNS[index]
    x = LEFT + index * (COLUMN + GAP)
    analyst = kind == "analyst"
    body_top = TOP + 136
    parts = [
        f'<rect x="{x}" y="{TOP}" width="{COLUMN}" height="{HEIGHT - TOP - 92}" rx="16" '
        f'fill="{CREAM if analyst else INDIGO_50}"/>',
        f'<text x="{x + 16}" y="{TOP + 34}" class="step">{e(step)}</text>',
        f'<text x="{x + 16}" y="{TOP + 70}" class="title">{e(title)}</text>',
    ]
    for n, line in enumerate(wrap(what, 23)[:2]):
        parts.append(f'<text x="{x + 16}" y="{TOP + 98 + n * 22}" class="note">{e(line)}</text>')
    if analyst:
        parts.append(analyst_steps(x + 16, body_top))
    else:
        for n, words in enumerate(items):
            parts.append(item(x + 16, body_top + n * ROW, words, kind))
    if index < len(COLUMNS) - 1:
        y = body_top + 2 * ROW + 24
        parts.append(
            f'<line x1="{x + COLUMN + 4}" y1="{y}" x2="{x + COLUMN + GAP - 6}" y2="{y}" '
            f'stroke="{GRAY_LINE}" stroke-width="3" marker-end="url(#tip)"/>'
        )
    return "".join(parts)


def svg(embed_fonts: bool = True) -> str:
    fonts = f"@import url('{FONTS.replace('&', '&amp;')}');" if embed_fonts else ""
    legend_y = HEIGHT - 38
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" \
width="{WIDTH}" height="{HEIGHT}" role="img" aria-labelledby="t d">
<title id="t">How Yupana answers a question</title>
<desc id="d">Raw SAP tables go through data health checks into clean views. The engine computes \
every metric as metrics.yaml defines it. The Analyst plans with the model, then Python guards \
the SQL, runs it, checks every number and marks the answer Verified. The results go to the app \
pages, Google Sheets and an .xlsx file.</desc>
<defs>
<style>{fonts}
.h {{font: 700 44px 'Space Grotesk', Inter, sans-serif; fill: {NIGHT}}}
.sub {{font: 400 23px Inter, sans-serif; fill: {GRAY_TEXT}}}
.step {{font: 500 16px 'JetBrains Mono', monospace; fill: {INDIGO_400}; letter-spacing: 1px}}
.title {{font: 600 30px 'Space Grotesk', Inter, sans-serif; fill: {INDIGO}}}
.note {{font: 400 18px Inter, sans-serif; fill: {GRAY_TEXT}}}
.label {{font: 500 19px Inter, sans-serif; fill: {NIGHT}}}
.strong {{font-weight: 600}}
.mono {{font: 500 18.5px 'JetBrains Mono', monospace; fill: {INDIGO}}}
.tag {{font: 400 15px 'JetBrains Mono', monospace; fill: {GRAY_TEXT}}}
.badge {{font: 700 21px Inter, sans-serif; fill: {NIGHT}}}
.legend {{font: 400 19px Inter, sans-serif; fill: {GRAY_TEXT}}}
</style>
<marker id="tip" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" \
orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{GRAY_LINE}"/></marker>
</defs>
<rect width="{WIDTH}" height="{HEIGHT}" fill="white"/>
<text x="{LEFT}" y="66" class="h">How Yupana answers a question</text>
<text x="{LEFT}" y="110" class="sub">The model plans, writes SQL and explains. \
Every number comes from DuckDB or Python, and is checked before it is shown.</text>
{"".join(column(i) for i in range(len(COLUMNS)))}
<rect x="{LEFT}" y="{legend_y - 20}" width="36" height="26" rx="7" fill="white" \
stroke="{INDIGO}" stroke-width="2"/>
<text x="{LEFT + 48}" y="{legend_y}" class="legend">Python or DuckDB computes</text>
<rect x="{LEFT + 330}" y="{legend_y - 20}" width="36" height="26" rx="7" fill="white" \
stroke="{INDIGO_400}" stroke-width="2" stroke-dasharray="6 5"/>
<text x="{LEFT + 378}" y="{legend_y}" class="legend">\
The model writes words and SQL, never a number</text>
</svg>
"""


def main() -> None:
    from playwright.sync_api import sync_playwright

    out = ROOT / "docs" / "architecture.svg"
    out.write_text(svg(), encoding="utf-8", newline="\n")
    page_html = (
        f'<html><head><link rel="stylesheet" href="{FONTS}"></head>'
        f'<body style="margin:0">{svg(embed_fonts=False)}</body></html>'
    )
    with sync_playwright() as p:
        page = p.chromium.launch().new_page(viewport={"width": WIDTH, "height": HEIGHT})
        page.set_content(page_html, wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.locator("svg").screenshot(path=str(out.with_suffix(".png")))
    print(f"Wrote {out} and {out.with_suffix('.png')}")


if __name__ == "__main__":
    main()
