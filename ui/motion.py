"""Motion (docs/POLISH.md 1, design 07): tokens, keyframes and every piece, in CSS only.

Timings follow SAP Fiori's duration classes. Every animation answers a question: what changed, what
is loading, what was checked. It plays once; only the counting loader loops, and only while
something loads. Tables and numbers people compare never move. prefers-reduced-motion turns every
animation and transition off and shows the final state at once.
"""

import re

from ui.palette import GOLD_ON_LIGHT, INDIGO, INDIGO_100, NIGHT

# Token: (duration, easing, use). The durations are SAP Fiori's classes.
TOKENS = {
    "instant": ("100ms", "ease-out", "Hover, press, row highlight"),
    "small": ("200ms", "cubic-bezier(0, 0, .35, 1)", "Chips, badges, text reveal"),
    "large": ("350ms", "cubic-bezier(.5, 0, .5, 1)", "Drawer content, chain trace"),
    "continuous": ("500ms", "linear", "Counting loader, first start"),
}
LOADER_STEP_MS = 180  # the counters of the loader light this far apart
STAGGER_MS, STAGGER_CAP_MS = 30, 600  # counters fill this far apart, all within the cap
TRACE_MS, TRACE_MAX = 250, 6  # chain nodes appear this far apart, at most this many delayed
COUNT_MS = 500  # a headline KPI counts up from zero this long
TRACE = ".st-key-yp_trace"  # the container around the order drawer's chain

# Piece: (what it answers, the class or selector it animates). Each one is in the CSS below.
PIECES = {
    "counting loader": ("what is loading", ".yp-loader-mark i"),
    "analyst sentence": ("what changed", ".yp-say"),
    "headline count up": ("what the headline is", "[data-testid='stMetricValue']::after"),
    "verified stamp": ("what was checked", ".yp-stamp"),
    "counters fill": ("how many are flagged", ".yp-counters i"),
    "cause trace": ("why the order is at risk", "g.node"),
    "chart draw": ("what changed in the data", "st.echarts_chart, its own animation"),
}


# "<integer>" written with CSS escapes: st.html drops a whole <style> whose text has a "<".
INTEGER = "\\3C integer\\3E "


def _tokens() -> str:
    lines = [
        f"--yp-{name}: {ms}; --yp-ease-{name}: {ease};" for name, (ms, ease, _) in TOKENS.items()
    ]
    return ":root {" + " ".join(lines) + "}"


def _trace() -> str:
    """Graphviz numbers nodes and edges in the order the chain declares them: left to right."""
    rules = []
    for n in range(1, TRACE_MAX + 1):
        delay = (n - 1) * TRACE_MS
        rules.append(f"#node{n} {{animation-delay: {delay}ms}}")
        rules.append(f"#edge{n} {{animation-delay: {delay + TRACE_MS // 2}ms}}")
    trace = " ".join(f"{TRACE} {rule}" for rule in rules)
    return (
        f"{TRACE} g.node, {TRACE} g.edge {{animation: yp-appear var(--yp-large) "
        "var(--yp-ease-large) both}\n" + trace
    )


CSS = f"""
{_tokens()}
@keyframes yp-fade-up {{from {{opacity: 0; transform: translateY(8px)}} to {{opacity: 1}}}}
@keyframes yp-appear {{from {{opacity: 0}} to {{opacity: 1}}}}
@keyframes yp-light {{0% {{opacity: .18}} 12%, 70% {{opacity: 1}} 85%, 100% {{opacity: .18}}}}
@keyframes yp-fill {{from {{background: {INDIGO_100}; transform: scale(.6)}}
  to {{transform: scale(1)}}}}
@keyframes yp-stamp {{0% {{opacity: 0; transform: scale(.85)}} 70% {{opacity: 1;
  transform: scale(1.06)}} 100% {{opacity: 1; transform: scale(1)}}}}
@keyframes yp-checking {{0%, 75% {{opacity: 1; max-width: 360px}}
  100% {{opacity: 0; max-width: 0; margin-right: -6px}}}}
@keyframes yp-count {{from {{--yp-int: 0; --yp-dec: 0}}}}
@keyframes yp-shimmer {{from {{background-position: 200% 0}} to {{background-position: -200% 0}}}}
@property --yp-int {{syntax: "{INTEGER}"; inherits: false; initial-value: 0}}
@property --yp-dec {{syntax: "{INTEGER}"; inherits: false; initial-value: 0}}

button, [data-baseweb="tab"], [data-baseweb="select"] > div {{transition: background-color
  var(--yp-instant) var(--yp-ease-instant), border-color var(--yp-instant) var(--yp-ease-instant),
  color var(--yp-instant) var(--yp-ease-instant), box-shadow var(--yp-instant)
  var(--yp-ease-instant)}}
.yp-say {{animation: yp-fade-up 250ms var(--yp-ease-small) both}}
.yp-chip, .yp-read span {{animation: yp-appear var(--yp-small) var(--yp-ease-small) both}}
.yp-loader-mark {{position: relative; width: 34px; height: 34px; flex: none}}
.yp-loader-mark i {{position: absolute; border-radius: 50%; background: {INDIGO_100};
  animation: yp-light calc(6 * {LOADER_STEP_MS}ms + 360ms) var(--yp-ease-continuous) infinite;
  animation-delay: calc(var(--i) * {LOADER_STEP_MS}ms)}}
.yp-loader-mark i.on {{background: {INDIGO}}}
.yp-loader-mark i.gold {{background: {GOLD_ON_LIGHT}}}
.yp-counters i.yp-fill {{animation: yp-fill var(--yp-small) var(--yp-ease-small) both;
  animation-delay: calc(var(--i) * var(--yp-step, {STAGGER_MS}ms))}}
.yp-stamp {{animation: yp-stamp 300ms var(--yp-ease-small) 400ms both}}
.yp-checking {{display: inline-block; overflow: hidden; white-space: nowrap; vertical-align: middle;
  margin-right: 6px; animation: yp-checking 400ms var(--yp-ease-small) both}}
[data-testid="stDialog"] [role="dialog"] > div {{animation: yp-fade-up var(--yp-large)
  var(--yp-ease-large) both}}
.yp-skeleton i {{display: block; border-radius: 8px; background: linear-gradient(90deg,
  {INDIGO_100} 25%, #F7F7FA 50%, {INDIGO_100} 75%); background-size: 200% 100%;
  animation: yp-shimmer 1.4s var(--yp-ease-continuous) infinite}}
{_trace()}

@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{animation: none !important; transition: none !important;
    scroll-behavior: auto !important}}
  .yp-checking {{display: none !important}}
  .yp-loader-mark i {{opacity: 1 !important}}
}}
"""

VALUE = re.compile(r"^(?P<before>[^\d]*)(?P<int>\d{1,3})(?:\.(?P<dec>\d))?(?P<after>[^\d]*)$")


def count_up(key: str, value: str) -> str:
    """CSS that makes the metric in container `key` count up to `value` once, or "" if it can't.

    The real text stays in the page for tests and screen readers, painted transparent; a pseudo
    element shows the count on top of it and ends on the same text. "$11.9M", "96.5%" and "130"
    count; "3,763" and "4 of 4" stay still. Without motion the pseudo element shows the end at once.
    """
    found = VALUE.match(value.strip())
    if not found:
        return ""
    quote = lambda words: '"' + words.replace("\\", "\\\\").replace('"', '\\"') + '"'  # noqa: E731
    parts = [quote(found["before"]), "counter(yp-int)"]
    if found["dec"] is not None:
        parts += ['"."', "counter(yp-dec)"]
    parts.append(quote(found["after"]))
    target = f".st-key-{key} [data-testid='stMetricValue']"
    return (
        f"{target} {{position: relative}} {target} * {{color: transparent}}\n"
        f"{target}::after {{content: {' '.join(parts)}; position: absolute; left: 0; top: 0;"
        f" color: {NIGHT}; --yp-int: {int(found['int'])}; --yp-dec: {int(found['dec'] or 0)};"
        f" counter-reset: yp-int var(--yp-int) yp-dec var(--yp-dec);"
        f" animation: yp-count {COUNT_MS}ms var(--yp-ease-continuous) both}}"
    )


def stagger(count: int) -> int:
    """Milliseconds between counters filling: 30 ms, less when many must fill within 600 ms."""
    return min(STAGGER_MS, STAGGER_CAP_MS // max(count, 1))
