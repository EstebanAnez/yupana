"""Motion (docs/POLISH.md 1): the tokens, every piece, and reduced motion turning it all off."""

import re

import pytest

from ui import brand, motion


def test_the_tokens_follow_the_fiori_duration_classes():
    assert {name: ms for name, (ms, _, _) in motion.TOKENS.items()} == {
        "instant": "100ms", "small": "200ms", "large": "350ms", "continuous": "500ms",
    }  # fmt: skip
    for name, (ms, ease, _) in motion.TOKENS.items():
        assert f"--yp-{name}: {ms}; --yp-ease-{name}: {ease};" in motion.CSS


@pytest.mark.parametrize("piece", [p for p in motion.PIECES if p != "chart draw"])
def test_every_piece_has_its_animation(piece):
    selector = motion.PIECES[piece][1].split(" ")[0]
    css = motion.CSS + motion.count_up("yp_kpi", "$11.9M")  # the count up is made per headline
    rules = [rule for rule in css.split("}") if selector in rule and "animation" in rule]
    assert rules, f"{piece}: no animation on {selector}"


def test_only_the_loaders_loop():
    looping = re.findall(r"([^{}]+)\{[^{}]*infinite", motion.CSS)
    assert {s.strip().split(" ")[0] for s in looping} == {".yp-loader-mark", ".yp-skeleton"}


def test_reduced_motion_turns_every_animation_off():
    css = motion.CSS[motion.CSS.index("@media (prefers-reduced-motion: reduce)") :]
    assert "*, *::before, *::after {animation: none !important; transition: none !important" in css
    assert ".yp-checking {display: none !important}" in css, "the final state shows at once"


def test_the_motion_css_reaches_the_page_in_one_style_tag():
    style = brand.style()
    assert motion.CSS in style and style.count("<style>") == 1
    assert "<" not in style[len("<style>") : -len("</style>")], "st.html drops a style with a <"


@pytest.mark.parametrize(
    "value, end", [("$11.9M", (11, 9)), ("96.5%", (96, 5)), ("130", (130, 0)), ("5", (5, 0))]
)
def test_a_headline_counts_up_to_its_own_text(value, end):
    css = motion.count_up("yp_kpi", value)
    assert f"--yp-int: {end[0]}; --yp-dec: {end[1]};" in css
    shown = re.search(r"content: (.*?);", css)[1]
    words = shown.replace('"', "").replace(" counter(yp-int) ", str(end[0]))
    words = words.replace(" counter(yp-dec) ", str(end[1]))
    assert words.replace(" ", "") == value, "it ends on the same text as the metric"


@pytest.mark.parametrize("value", ["3,763", "4 of 4", "$1,234.5M", "–"])
def test_a_value_it_cannot_count_stays_still(value):
    assert motion.count_up("yp_kpi", value) == ""


def test_counters_fill_within_600_ms():
    for flagged in (1, 2, 12, 20, 25, 40):
        assert motion.stagger(flagged) * flagged <= motion.STAGGER_CAP_MS
    strip = brand.counters(12, 25)
    assert strip.count('class="yp-fill"') == 12 and "--yp-step:30ms" in strip


def test_the_loader_lights_its_counters_and_the_gold_one_last():
    mark = brand.loader_mark(6)
    assert mark.count("<i ") == 6 and mark.count('class="on"') == 5
    assert mark.rindex('class="gold"') > mark.rindex('class="on"')
    assert brand.loader_mark(0).count('class=""') == 6


def test_the_verified_stamp_lands_only_on_a_passed_check():
    assert brand.verified(False, "matches Supply risk", "totals against Supply risk") == ""
    stamp = brand.verified(True, "matches Supply risk", "totals against Supply risk")
    assert "yp-stamp" in stamp and "checking totals against Supply risk…" in stamp
    assert stamp.index("yp-checking") < stamp.index("yp-stamp")


def test_the_cause_trace_steps_left_to_right():
    delays = [int(d) for d in re.findall(r"#node\d+ \{animation-delay: (\d+)ms", motion.CSS)]
    assert delays == sorted(delays) and delays[1] - delays[0] == motion.TRACE_MS
