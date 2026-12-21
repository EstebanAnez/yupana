"""The brand inside the product (docs/UI_DESIGN.md): one function per piece, and the CSS.

Every sentence and number these pieces show is passed in by a page, which takes it from the engine.
Nothing here knows a number of its own.
"""

import html
import re
from pathlib import Path

BRAND = Path(__file__).resolve().parent.parent / "assets" / "brand"
LOGO, MARK, ICON = (
    BRAND / "yupana-lockup.svg",
    BRAND / "yupana-mark.svg",
    BRAND / "yupana-icon-64.png",
)

INDIGO, INDIGO_400, INDIGO_200, INDIGO_100, INDIGO_50 = (
    "#2A2470", "#726EA1", "#BFBDD4", "#E1E0EB", "#F2F2F6"
)  # fmt: skip
NIGHT, CREAM, GOLD, GOLD_ON_LIGHT = "#17153A", "#F6F3EA", "#F5B700", "#E3A500"
GRAY = "#C5CDD4"
SANS, HEADING, MONO = "Inter", "'Space Grotesk'", "'JetBrains Mono'"

CSS = f"""
.stMainBlockContainer {{padding: 2.5rem 1rem 3rem}}
[data-testid="stMetricValue"] {{font-family: {HEADING}, sans-serif; font-weight: 600}}
.yp-mono {{font-family: {MONO}, monospace; font-size: 12px; color: #6A6D70}}
.yp-health {{border: 1px solid {INDIGO_100}; border-radius: 10px; padding: 12px 14px;
  background: #FFFFFF; font-size: 13px; color: {NIGHT}}}
.yp-health-top {{display: flex; justify-content: space-between; font-weight: 600}}
.yp-health-top span:last-child {{font-family: {MONO}, monospace; color: {INDIGO}}}
.yp-bar {{height: 5px; border-radius: 3px; background: {INDIGO_100}; margin: 8px 0 8px}}
.yp-bar > div {{height: 100%; border-radius: 3px; background: {INDIGO}}}
.yp-tag {{display: inline-block; margin-top: 6px; padding: 1px 9px; border-radius: 9px;
  background: {INDIGO_50}; border: 1px solid {INDIGO_100}; font-size: 12px}}
"""


def style() -> str:
    """The brand CSS as one <style> tag, injected once from app.py."""
    return f"<style>{CSS}</style>"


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
