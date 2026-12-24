"""The brand inside the product (docs/UI_DESIGN.md): one function per piece, and the CSS.

Every sentence and number these pieces show is passed in by a page, which takes it from the engine.
Nothing here knows a number of its own.
"""

import base64
import html
import re
from pathlib import Path

from ui import motion
from ui.palette import (  # noqa: F401 (pages and charts read the colors from brand)
    CREAM,
    GOLD,
    GOLD_ON_LIGHT,
    GRAY,
    HEADING,
    INDIGO,
    INDIGO_50,
    INDIGO_100,
    INDIGO_200,
    INDIGO_400,
    MONO,
    NIGHT,
    SANS,
)

BRAND = Path(__file__).resolve().parent.parent / "assets" / "brand"
LOGO, MARK, ICON = (
    BRAND / "yupana-lockup.svg",
    BRAND / "yupana-mark.svg",
    BRAND / "yupana-icon-64.png",
)

# The tour card while a drawer is open (steps 2 and 4 open one). The drawer is a dialog whose
# backdrop covers the page, so the card's buttons could not be clicked, and its panel covered the
# card's right side. Lifted above the backdrop, the card sits left of the 640 px panel on a wide
# screen; on a narrower one, where the panel fills the screen, its dots and buttons stay at the
# bottom and the drawer gets room to scroll its end above them.
TOUR_LIFT = 'body:has([data-testid="stDialog"] .st-key-yp_drawer) .st-key-yp_tour'
TOUR_OVER_DRAWER = f"""
{TOUR_LIFT} {{position: fixed; z-index: 1000060; margin: 0}}
@media (min-width: 1000px) {{
  {TOUR_LIFT} {{top: 16px; left: 16px; width: min(640px, calc(100vw - 640px - 48px))}}
}}
@media (max-width: 999.98px) {{
  {TOUR_LIFT} {{left: 8px; right: 8px; bottom: 8px; width: auto; max-width: none;
    padding: 12px 16px}}
  {TOUR_LIFT} .stElementContainer:has(.yp-tour-head), {TOUR_LIFT} .stElementContainer:has(.yp-asof)
    {{display: none}}
  body:has(.st-key-yp_tour) [data-testid="stDialog"] .st-key-yp_drawer {{padding-bottom: 200px}}
}}
"""

CSS = f"""
.stMainBlockContainer {{padding: 3.1rem 1rem 3rem}}
[data-testid="stHeader"] {{background: transparent}}
/* Below 1000 px the sidebar folds away and its logo sits in the header, which stays while the
   page scrolls under it: there the header is white, so the logo never overlaps a title, and the
   page starts below its 56 px */
@media (max-width: 999.98px) {{
  [data-testid="stHeader"] {{background: #FFFFFF}}
  .stMainBlockContainer {{padding-top: 3.75rem}}
}}
[data-testid="stMetricValue"] {{font-family: {HEADING}, sans-serif; font-weight: 600}}
/* KPI cards in four columns, from 900 to 1440 pixels: a label wraps to a second line instead of
   "Health sc...", and the value gets smaller with its card instead of "$55..." */
[data-testid="stColumn"] [data-testid="stMetric"] {{container-type: inline-size}}
[data-testid="stColumn"] [data-testid="stMetricLabel"],
[data-testid="stColumn"] [data-testid="stMetricLabel"] * {{white-space: normal; overflow: visible;
  text-overflow: clip; height: auto}}
[data-testid="stColumn"] [data-testid="stMetricValue"] {{font-size: min(2.25rem, 23cqi)}}
[data-testid="stColumn"] [data-testid="stMetricValue"] * {{overflow: visible; text-overflow: clip}}
/* An answer's headline is as wide as its words: a long one, such as a supplier's full name on a
   phone, wraps to a second line instead of "Orisento Sensi..." */
[data-testid="stChatMessage"] [data-testid="stMetric"] {{max-width: 100%; min-width: 0}}
[data-testid="stChatMessage"] [data-testid="stMetricValue"],
[data-testid="stChatMessage"] [data-testid="stMetricValue"] * {{white-space: normal;
  overflow: visible; text-overflow: clip; overflow-wrap: break-word; height: auto}}
.yp-mono {{font-family: {MONO}, monospace; font-size: 12px; color: #6A6D70;
  overflow-wrap: anywhere}}
.yp-health {{border: 1px solid {INDIGO_100}; border-radius: 10px; padding: 12px 14px;
  background: #FFFFFF; font-size: 13px; color: {NIGHT}}}
.yp-health-top {{display: flex; justify-content: space-between; font-weight: 600}}
.yp-health-top span:last-child {{font-family: {MONO}, monospace; color: {INDIGO}}}
.yp-bar {{height: 5px; border-radius: 3px; background: {INDIGO_100}; margin: 8px 0 8px}}
.yp-bar > div {{height: 100%; border-radius: 3px; background: {INDIGO}}}
.yp-tag {{display: inline-block; margin-top: 6px; padding: 1px 9px; border-radius: 9px;
  background: {INDIGO_50}; border: 1px solid {INDIGO_100}; font-size: 12px}}
.yp-steps {{display: flex; align-items: center; gap: 10px; font-size: 11.5px; font-weight: 600;
  letter-spacing: .09em; text-transform: uppercase; color: {NIGHT}}}
.yp-steps i {{display: inline-block; width: 7px; height: 7px; border-radius: 50%;
  margin-right: 3px}}
.yp-head {{display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
  gap: 4px 16px}}
.yp-asof {{font-size: 13px; color: #4A4D50}}
.yp-asof b {{font-weight: 600; color: {NIGHT}; white-space: nowrap}}
.yp-say {{display: flex; gap: 18px; align-items: flex-start; background: {CREAM};
  border-radius: 14px; padding: 18px 24px}}
.yp-say img {{width: 34px; height: 34px; margin-top: 3px; flex: none}}
.yp-say-text {{font-family: {HEADING}, sans-serif; font-size: 21px; line-height: 28px;
  font-weight: 500; color: {NIGHT}}}
.yp-say-text strong {{color: {INDIGO}; font-weight: 700}}
.yp-sources {{display: flex; flex-wrap: wrap; align-items: center; gap: 14px; margin-top: 8px;
  font-family: {MONO}, monospace; font-size: 12.5px; color: #4A4D50}}
.yp-chip {{display: inline-flex; align-items: center; gap: 6px; padding: 1px 10px;
  border-radius: 999px; font-size: 13px; font-weight: 600; white-space: nowrap;
  vertical-align: middle}}
.yp-chip::before {{content: ""; width: 7px; height: 7px; border-radius: 50%;
  background: var(--dot)}}
.yp-verified {{display: inline-flex; align-items: center; gap: 6px; padding: 2px 12px 2px 5px;
  border-radius: 999px; background: {GOLD}; color: {NIGHT}; font-size: 13px; font-weight: 600;
  font-family: {SANS}, sans-serif; white-space: nowrap; vertical-align: middle}}
.yp-counters {{display: flex; flex-wrap: wrap; gap: 4px; margin: 6px 0}}
.yp-counters i {{display: inline-block; width: 11px; height: 11px; border-radius: 50%}}
.yp-card-name {{font-weight: 600; font-size: 15px; line-height: 20px}}
.yp-card-top {{display: flex; flex-wrap: wrap; justify-content: space-between;
  align-items: flex-start; gap: 4px 8px}}
.yp-card-count {{font-family: {HEADING}, sans-serif; font-size: 22px; font-weight: 600;
  margin-top: 8px}}
.yp-card-why {{font-size: 13px; color: #4A4D50; line-height: 18px}}
.yp-loader {{display: flex; align-items: center; gap: 14px; color: #4A4D50}}
.yp-loader b {{color: {NIGHT}; font-weight: 500}}
.yp-merge {{display: flex; align-items: center; gap: 22px}}
.st-key-merge {{background: {INDIGO_50}}}
.yp-kpi-note {{color: #55585B; font-size: 14px; margin-top: -4px}}
.yp-how {{font-family: {MONO}, monospace; font-size: 12.5px; line-height: 20px;
  background: {INDIGO_50}; border-radius: 8px; padding: 10px 12px; color: {NIGHT}}}
.yp-how b {{display: block; margin-top: 4px; font-weight: 600}}
.yp-merge svg {{flex: none}}
.yp-bubble {{margin-left: auto; width: fit-content; max-width: 75%; background: {INDIGO};
  color: #FFFFFF; border-radius: 14px 14px 4px 14px; padding: 10px 18px; font-size: 15px}}
.yp-tabs {{margin: 2px 0 6px}}
.yp-tabs div {{display: flex; justify-content: space-between; gap: 18px; padding: 7px 0;
  border-bottom: 1px solid {INDIGO_100}; font-size: 13.5px}}
.yp-tabs div span:first-child {{font-family: {MONO}, monospace}}
.yp-tabs div span:last-child {{color: #4A4D50; text-align: right}}
.yp-record {{display: flex; align-items: center; gap: 12px; margin-top: 2px}}
.yp-record > span:first-child {{font-family: {HEADING}, sans-serif; font-size: 28px;
  font-weight: 700; line-height: 34px}}
.yp-panel {{background: {CREAM}; border-radius: 12px; padding: 14px 18px; font-family: {HEADING},
  sans-serif; font-size: 17px; line-height: 24px; color: {NIGHT}}}
.yp-panel strong {{color: {INDIGO}}}
.yp-formula {{background: {INDIGO_50}; border-radius: 10px; padding: 12px 16px;
  font-family: {MONO}, monospace; font-size: 13px; line-height: 20px}}
.yp-read {{display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 14px}}
.yp-read span {{border: 1px solid {INDIGO_200}; border-radius: 999px; padding: 1px 11px;
  color: {INDIGO}; font-size: 13px}}
.yp-checks div {{padding: 4px 0; font-size: 14px}}
.yp-state {{display: flex; gap: 14px; align-items: flex-start}}
.yp-state img {{width: 30px; height: 30px; flex: none}}
.yp-ba-row {{display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px}}
.yp-ba {{border: 1px solid {INDIGO_100}; border-radius: 10px; padding: 14px 18px; background: #FFF}}
.yp-ba-label {{font-size: 14px; color: {NIGHT}}}
.yp-ba-value {{font-family: {HEADING}, sans-serif; font-weight: 600; font-size: 34px;
  color: {NIGHT}; margin: 2px 0 6px}}
.yp-ba-value s {{font-size: 22px; color: {INDIGO_400}; font-weight: 500}}
.yp-scenarios {{border: 1px solid {INDIGO_100}; border-radius: 10px; background: #FFF;
  padding: 6px 14px}}
.yp-scenarios div {{display: flex; justify-content: space-between; gap: 12px; padding: 5px 0;
  font-size: 14px}}
.yp-scenarios div span:last-child {{font-family: {MONO}, monospace; white-space: nowrap}}
.st-key-what_if_panel {{background: {INDIGO_50}}}
/* On the tinted panels a caption at Streamlit's 60% opacity is short of 4.5:1; the secondary
   gray at full opacity is 4.7:1 */
.st-key-what_if_panel [data-testid="stCaptionContainer"],
.st-key-merge [data-testid="stCaptionContainer"] {{color: #6A6D70; opacity: 1}}
.st-key-what_if_panel [data-testid="stCaptionContainer"] p,
.st-key-merge [data-testid="stCaptionContainer"] p {{color: #6A6D70; opacity: 1}}
/* On a phone the tabs fill the width, so a table's floating toolbar (show, download, search)
   would cover the tab names: the table starts a toolbar lower there */
@media (max-width: 640px) {{
  [data-testid="stTabPanel"] .stElementContainer:has([data-testid="stDataFrame"])
    {{margin-top: 2rem}}
}}
.yp-first-start {{border: 1px solid {INDIGO_100}; border-radius: 14px; padding: 18px 22px;
  max-width: 640px; background: #FFFFFF}}
.yp-first-start .yp-skeleton {{display: flex; flex-direction: column; gap: 12px; margin-top: 18px}}
.yp-skeleton-row {{display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px}}
.st-key-yp_brief_card {{background: {CREAM}; border-radius: 14px; padding: 18px 22px}}
.yp-brief-head {{display: flex; justify-content: space-between; align-items: center; gap: 12px;
  font-family: {HEADING}, sans-serif; font-size: 19px; font-weight: 600; color: {NIGHT}}}
.st-key-yp_tour {{background: #FFFFFF; border: 1px solid {INDIGO_100}; border-radius: 16px;
  padding: 18px 22px; max-width: 640px; box-shadow: 0 12px 32px rgba(23, 21, 58, .16);
  margin-bottom: 8px; animation: yp-fade-up var(--yp-large) var(--yp-ease-large) both}}
{TOUR_OVER_DRAWER}
.yp-your-turn {{font-size: 15px; line-height: 22px; color: {NIGHT}; margin: 4px 0 2px}}
.yp-your-turn b {{color: {INDIGO}; font-weight: 600}}
.yp-tour-intro {{font-size: 13.5px; line-height: 19px; color: {INDIGO}; font-weight: 600;
  margin-bottom: 6px}}
.yp-tour-head {{font-family: {HEADING}, sans-serif; font-size: 22px; line-height: 28px;
  font-weight: 600; color: {NIGHT}}}
.yp-tour-body {{font-size: 15.5px; line-height: 23px; color: {NIGHT}; margin-top: 8px}}
.st-key-yp_welcome {{background: {INDIGO_50}; border: 1px solid {INDIGO_100}; border-radius: 14px;
  padding: 16px 20px; margin-bottom: 4px;
  animation: yp-fade-up var(--yp-small) var(--yp-ease-small) both}}
.yp-welcome-head {{font-family: {HEADING}, sans-serif; font-size: 21px; line-height: 27px;
  font-weight: 600; color: {NIGHT}}}
.yp-welcome-line {{font-size: 15px; line-height: 22px; color: {NIGHT}; margin-top: 6px}}
.yp-welcome-small {{font-size: 13px; line-height: 18px; color: #6A6D70; margin-top: 6px}}
.st-key-yp_welcome_top {{flex-wrap: nowrap}}  /* Hide stays at the top right, beside the words */
.st-key-yp_welcome_top > .stElementContainer:first-child {{min-width: 0}}
.st-key-welcome_hide button p {{color: #6A6D70; font-size: 13px}}
@media (max-width: 640px) {{
  .st-key-yp_welcome {{padding: 12px 14px}}
  .yp-welcome-head {{font-size: 18px; line-height: 24px}}
  .yp-welcome-line {{font-size: 14px; line-height: 20px}}
}}
.st-key-tour_start button {{border: 1.5px dashed {INDIGO_200}; background: transparent;
  color: {INDIGO}; padding-left: 8px; padding-right: 8px}}
.st-key-tour_start button p {{white-space: nowrap; font-size: 13px; font-weight: 600}}
"""


# The tour's ring on the page's analyst sentence (POLISH.md section 4), only while a step shows.
def tour_ring(answer: int | None = None) -> str:
    """The ring on the page's analyst sentence; on the Analyst, on the tour's answer alone, not on
    a question the visitor asked before the tour."""
    ring = f"box-shadow: 0 0 0 4px {INDIGO_200}; border-radius: 16px"
    css = f".st-key-yp_say {{{ring}}}"
    if answer is not None:
        css += f" .st-key-yp_say_{answer} {{{ring}; padding: 8px 12px; border-radius: 10px}}"
    return f"<style>{css}</style>"


def style() -> str:
    """The brand CSS as one <style> tag, injected once from app.py."""
    return f"<style>{CSS}{motion.CSS}</style>"


def e(value) -> str:
    """Text made safe for HTML."""
    return html.escape(str(value))


def health_card(score: float, as_of: str) -> str:
    """Sidebar card: the data health score from the engine, its bar and the data date."""
    width = max(0.0, min(1.0, score)) * 100
    return (
        '<div class="yp-health">'
        f'<div class="yp-health-top"><span>Data health</span><span>{score:.1%}</span></div>'
        f'<div class="yp-bar"><div style="width:{width:.1f}%"></div></div>'
        f"<div>Data as of {e(as_of)}</div>"
        '<span class="yp-tag">Synthetic demo data</span>'
        "</div>"
    )


def mark_counters() -> list[tuple[float, float, float]]:
    """The six counters of the mark (cx, cy, r), read from the brand file: the answer is last."""
    found = re.findall(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"', MARK.read_text("utf-8"))
    return [(float(x), float(y), float(r)) for x, y, r in found]


# -------------------------------------------------------------------- pieces

SEVERITY = {  # the fixed words of BRAND.md, Voice 7: (word, text color, dot, fill)
    "at_risk": ("At risk", "#BB0000", "#BB0000", "#FBE9E9"),
    "needs_review": ("Needs review", NIGHT, "#E9730C", "#FDF1E6"),
    "ok": ("OK", "#107E3E", "#107E3E", "#E7F2EB"),
    "no_data": ("No data", "#55585B", "#6A6D70", "#EEEFF0"),
}
STEPS = ("Check", "Find", "Explain", "Hand off")
CHECK_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
    f'<circle cx="8" cy="8" r="8" fill="{NIGHT}"/>'
    f'<path d="M4.6 8.2l2.2 2.2 4.6-4.7" stroke="{GOLD}" stroke-width="1.8" fill="none" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg>'
)


def image(svg: str, label: str = "") -> str:
    """An SVG as an <img>: st.html removes inline SVG, but keeps images with data addresses."""
    size = re.search(r'width="([\d.]+)" height="([\d.]+)"', svg)
    width, height = size.groups() if size else ("16", "16")
    data = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    alt = f' alt="{e(label)}"' if label else ' alt="" aria-hidden="true"'
    return (
        f'<img src="data:image/svg+xml;base64,{data}" width="{width}" height="{height}"{alt} '
        'style="vertical-align: middle; flex: none">'
    )


CHECK_ICON = image(CHECK_SVG)


def _bold(sentence: str) -> str:
    """Escape a sentence and turn **key numbers** into <strong>."""
    parts = e(sentence).split("**")
    return "".join(f"<strong>{p}</strong>" if i % 2 else p for i, p in enumerate(parts))


def mark(lit: int = 6, gold: bool = True, size: int = 34) -> str:
    """The mark as counters: the first `lit` in Indigo, the rest pale; the answer gold if `gold`."""
    counters = mark_counters()
    dots = []
    for index, (x, y, r) in enumerate(counters):
        answer = index == len(counters) - 1
        on = index < lit
        color = (
            (GOLD_ON_LIGHT if gold else INDIGO) if answer and on else INDIGO if on else INDIGO_100
        )
        dots.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>')
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 48 48">{"".join(dots)}</svg>'
    )
    return image(svg, "Yupana")


def say(sentence: str, sources: list[str], badge: str = "") -> str:
    """The analyst sentence: Cream panel, mark, the sentence with **key numbers**, sources in mono.

    `badge` is an already checked badge (checks_passed() or verified()), or nothing.
    """
    line = " · ".join(e(s) for s in sources if s)
    return (
        f'<div class="yp-say">{mark()}<div><div class="yp-say-text">{_bold(sentence)}</div>'
        f'<div class="yp-sources"><span>{line}</span>{badge}</div></div></div>'
    )


def chip(kind: str, label: str = "") -> str:
    """A status chip with its colored dot. The word is fixed unless a reason is named."""
    word, color, dot, fill = SEVERITY[kind]
    return (
        f'<span class="yp-chip" style="color:{color};background:{fill};--dot:{dot}">'
        f"{e(label or word)}</span>"
    )


def verified(passed: bool, detail: str = "", checking: str = "") -> str:
    """The gold Verified badge, only when its check really passed; otherwise nothing at all.

    With `checking` ("totals against Supply risk") the stamp lands after that line fades: the one
    moment of motion a passed check earns. Without motion the badge shows at once.
    """
    if passed is not True:
        return ""
    words = "Verified" + (f" · {e(detail)}" if detail else "")
    line = f'<span class="yp-checking yp-mono">checking {e(checking)}…</span>' if checking else ""
    return f'{line}<span class="yp-verified yp-stamp">{CHECK_ICON}{words}</span>'


def brief_head(title: str, passed: bool) -> str:
    """The brief card's title, with the gold "Numbers checked" badge only when its check passed."""
    badge = ""
    if passed is True:
        badge = f'<span class="yp-verified">{CHECK_ICON}Numbers checked</span>'
    return f'<div class="yp-brief-head"><span>{e(title)}</span>{badge}</div>'


def checks_passed(passed: bool) -> str:
    """The gold "Checks passed" badge under a page sentence, only when every check passed."""
    if passed is not True:
        return ""
    return f'<span class="yp-verified">{CHECK_ICON}Checks passed</span>'


def steps(current: int, tour: bool = False) -> str:
    """Eyebrow: four dots and "STEP 2 OF 4 · FIND". Done steps Indigo 400, the current Indigo.

    In the tour's card it reads "TOUR · 2 OF 4 · FIND".
    """
    colors = [INDIGO_400 if n < current else INDIGO if n == current else INDIGO_200
              for n in range(1, len(STEPS) + 1)]  # fmt: skip
    dots = "".join(f'<i style="background:{color}"></i>' for color in colors)
    words = "Tour · " if tour else "Step "
    return (
        f'<div class="yp-steps"><span>{dots}</span>'
        f"<span>{words}{current} of {len(STEPS)} · {STEPS[current - 1]}</span></div>"
    )


def as_of(day: str, then: str = "") -> str:
    """ "Data as of Dec 20, 2026 · synthetic": on every page's header and in the tour card.

    "Next 30 days", "in 5 days" and "last 12 months" all count from this date, not from today.
    """
    tip = f"Next 30 days, in 5 days and last 12 months count from {day}, the date of the data."
    more = f" · {e(then)}" if then else ""
    return (
        f'<span class="yp-asof" title="{e(tip)}">'
        f"Data as of <b>{e(day)}</b> · synthetic{more}</span>"
    )


def header(day: str, step: int = 0) -> str:
    """The line above a page's title: the step eyebrow (pages 1 to 3) and the data date."""
    return f'<div class="yp-head">{steps(step) if step else "<span></span>"}{as_of(day)}</div>'


def welcome(headline: str, line: str, small: str) -> str:
    """The first visit card on Data health: what Yupana is, one line on how, and the demo note."""
    return (
        f'<div class="yp-welcome-head">{e(headline)}</div>'
        f'<div class="yp-welcome-line">{e(line)}</div>'
        f'<div class="yp-welcome-small">{e(small)}</div>'
    )


def tour_text(headline: str, body: str, intro: str = "") -> str:
    """The tour card's headline and its sentence with the engine's numbers, and on step 1 a
    line above them that says what Yupana is."""
    above = f'<div class="yp-tour-intro">{e(intro)}</div>' if intro else ""
    return (
        f'{above}<div class="yp-tour-head">{e(headline)}</div>'
        f'<div class="yp-tour-body">{e(body)}</div>'
    )


def counters(
    flagged: int, total: int | None = None, kind: str = "needs_review", most: int = 25
) -> str:
    """A strip of counters: one per flagged record, at most `most`; the rest of `total` pale."""
    total = flagged if total is None else max(total, flagged)
    shown = min(total, most)
    on = min(flagged, shown)
    color = SEVERITY[kind][2]
    dots = [f'<i class="yp-fill" style="background:{color};--i:{i}"></i>' for i in range(on)] + [
        f'<i style="background:{INDIGO_100}"></i>'
    ] * (shown - on)
    step = f"--yp-step:{motion.stagger(on)}ms"
    return (
        f'<div class="yp-counters" style="{step}" title="{flagged:,} of {total:,}">'
        f"{''.join(dots)}</div>"
    )


def check_card(name: str, flagged: int, noun: str, stake: str, why: str, scale: int) -> str:
    """One data quality check: name, chip, count, dollars, a strip of counters and why it matters.

    `scale` is the largest count of the four checks, so the strips compare at a glance.
    """
    kind = "needs_review" if flagged else "ok"
    count = f"{flagged:,} {noun if flagged == 1 else noun + 's'}"
    return (
        f'<div class="yp-card-top"><span class="yp-card-name">{e(name)}</span>{chip(kind)}</div>'
        f'<div class="yp-card-count">{e(count)}</div><div>{e(stake)}</div>'
        f"{counters(flagged, scale, kind)}"
        f'<div class="yp-card-why">{e(why)}</div>'
    )


def loader_mark(lit: int = 6, size: int = 34) -> str:
    """The mark as six HTML counters that light one by one, the gold one last, while work runs.

    Without motion the first `lit` counters show lit and stay still.
    """
    scale = size / 48
    dots = []
    found = mark_counters()
    for index, (x, y, r) in enumerate(found):
        kind = ("gold" if index == len(found) - 1 else "on") if index < lit else ""
        place = (
            f"left:{(x - r) * scale:.1f}px;top:{(y - r) * scale:.1f}px;"
            f"width:{2 * r * scale:.1f}px;height:{2 * r * scale:.1f}px;--i:{index}"
        )
        dots.append(f'<i class="{kind}" style="{place}"></i>')
    return f'<span class="yp-loader-mark" role="img" aria-label="Working">{"".join(dots)}</span>'


def loader(step: int, of: int, words: str) -> str:
    """The counting loader: counters light up one by one, the gold one last, with real words."""
    lit = round(6 * step / of) if of else 0
    return f'<div class="yp-loader">{loader_mark(lit)}<span>{_bold(words)}</span></div>'


def first_start() -> str:
    """Design 10, 6: while the demo data builds, the page's outline shimmers under the loader."""
    cards = "".join('<i style="height:64px"></i>' for _ in range(4))
    return (
        '<div class="yp-first-start">'
        f'<div class="yp-loader">{loader_mark(6)}<span><b>Building the demo data</b><br>'
        "About 5 seconds, only the first time</span></div>"
        '<div class="yp-skeleton"><i style="height:14px;width:55%"></i>'
        f'<div class="yp-skeleton-row">{cards}</div>'
        '<i style="height:14px"></i><i style="height:14px;width:85%"></i></div></div>'
    )


def merge_story(before: list[int], after: int, sentence: str) -> str:
    """Two gray counters (the duplicate's ranks) join into one Indigo counter (the merged rank)."""
    top, bottom = (before + before)[:2]
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="70" viewBox="0 0 200 70" '
        'font-family="Inter, sans-serif">'
        f'<path d="M14 18 C 90 18, 110 35, 172 35 M14 52 C 90 52, 110 35, 172 35" '
        f'stroke="{INDIGO_200}" stroke-width="2.4" fill="none"/>'
        f'<circle cx="14" cy="18" r="7" fill="{INDIGO_200}"/>'
        f'<circle cx="14" cy="52" r="7" fill="{INDIGO_200}"/>'
        f'<text x="28" y="12" font-size="11" fill="#55585B">#{top}</text>'
        f'<text x="28" y="66" font-size="11" fill="#55585B">#{bottom}</text>'
        f'<circle cx="174" cy="35" r="14" fill="{INDIGO}"/>'
        f'<text x="174" y="39.5" font-size="12" font-weight="700" fill="#FFFFFF" '
        f'text-anchor="middle">#{after}</text></svg>'
    )
    return f'<div class="yp-merge">{image(svg)}<div>{_bold(sentence)}</div></div>'


def bubble(question: str) -> str:
    """The visitor's question, as an Indigo bubble on the right."""
    return f'<div class="yp-bubble">{e(question)}</div>'


def tab_list(tabs: list[tuple[str, str]]) -> str:
    """Workbook tabs, one line each: name in mono, what it holds on the right."""
    lines = "".join(f"<div><span>{e(n)}</span><span>{e(w)}</span></div>" for n, w in tabs)
    return f'<div class="yp-tabs">{lines}</div>'


def spent_line(words: str) -> str:
    """The quiet line under an Analyst answer: JetBrains Mono, the secondary text gray."""
    return f'<div class="yp-mono yp-spent">{html.escape(words)}</div>'


def your_turn(words: str) -> str:
    """The line above the Analyst's chips when the tour has just ended there."""
    head, _, rest = words.partition(": ")
    return f'<div class="yp-your-turn"><b>{e(head)}:</b> {e(rest)}</div>'


def state(title: str, words: str) -> str:
    """A first run, empty or limit state: the mark, a bold first line, one more line."""
    return (
        f'<div class="yp-state">{mark()}<div><strong>{e(title)}</strong><br>'
        f"<span>{_bold(words)}</span></div></div>"
    )


def record_header(number: str, status: str = "") -> str:
    """Drawer header under the drawer's title: the record's number large, and a status chip."""
    badge = chip(status) if status else ""
    return f'<div class="yp-record"><span>{e(number)}</span>{badge}</div>'


def panel(sentence: str) -> str:
    """A short Cream sentence inside a drawer, with **key numbers** in Indigo."""
    return f'<div class="yp-panel">{_bold(sentence)}</div>'


def formula(lines: list[str], sources: str) -> str:
    """How a number was calculated, as the actual arithmetic in mono, with its sources."""
    body = "<br>".join(e(line).replace(" ", "&nbsp;") for line in lines)
    return f'<div class="yp-formula"><div>{body}</div><div class="yp-mono">{e(sources)}</div></div>'


def reading(chips: list[str]) -> str:
    """ "I read this as" followed by outlined chips: how the question was understood."""
    spans = "".join(f"<span>{e(c)}</span>" for c in chips if c)
    return f'<div class="yp-read">I read this as {spans}</div>'


def check_list(lines: list[tuple[bool, str]]) -> str:
    """Checks an answer went through: a chip and one line each."""
    rows = "".join(
        f"<div>{chip('ok' if passed else 'needs_review')} {e(words)}</div>"
        for passed, words in lines
    )
    return f'<div class="yp-checks">{rows}</div>'


def before_after(cards: list[tuple[str, str, str, str, str]]) -> str:
    """KPI cards that show a scenario: label, value before (struck through), value after, a note
    and its kind ("needs_review", "ok" or "" for gray)."""
    shown = []
    for label, before, after, note, kind in cards:
        chip_html = chip(kind, note) if kind else f'<span class="yp-tag">{e(note)}</span>'
        changed = before != after
        shown.append(
            f'<div class="yp-ba"><div class="yp-ba-label">{e(label)}</div><div class="yp-ba-value">'
            + (f"<s>{e(before)}</s> " if changed else "")
            + f"<span>{e(after)}</span></div>{chip_html if note else ''}</div>"
        )
    return f'<div class="yp-ba-row">{"".join(shown)}</div>'


def scenario_list(rows: list[tuple[str, str, str]]) -> str:
    """Saved scenarios with their totals: (letter or "Baseline", what changed, totals)."""
    lines = "".join(
        f"<div><span><b>{e(name)}</b> {e(words)}</span><span>{e(totals)}</span></div>"
        for name, words, totals in rows
    )
    return f'<div class="yp-scenarios">{lines}</div>'
