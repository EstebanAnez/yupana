"""Brand pieces (docs/UI_DESIGN.md): right classes, engine numbers only, gold only when checked."""

from ui import brand


def test_the_health_card_shows_the_score_it_is_given():
    card = brand.health_card(0.9654, "Dec 20, 2026")
    assert "yp-health" in card and "96.5%" in card and "width:96.5%" in card
    assert "91.2%" in brand.health_card(0.912, "Dec 20, 2026")


def test_the_mark_is_read_from_the_brand_file():
    counters = brand.mark_counters()
    assert len(counters) == 6 and counters[-1][2] > counters[0][2]  # the answer is the big one
