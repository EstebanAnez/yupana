"""Brand pieces (docs/UI_DESIGN.md): right classes, engine numbers only, gold only when checked."""

import base64
import re

from ui import brand


def drawn(html: str) -> str:
    """The HTML with each image's SVG written out, so tests can read what the image draws."""
    return re.sub(
        r"data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)",
        lambda m: base64.b64decode(m.group(1)).decode("utf-8"),
        html,
    )


def test_the_health_card_shows_the_score_it_is_given():
    card = brand.health_card(0.9654, "Dec 20, 2026")
    assert "yp-health" in card and "96.5%" in card and "width:96.5%" in card
    assert "91.2%" in brand.health_card(0.912, "Dec 20, 2026")


def test_the_mark_is_read_from_the_brand_file():
    counters = brand.mark_counters()
    assert len(counters) == 6 and counters[-1][2] > counters[0][2]  # the answer is the big one


def test_each_piece_has_its_class():
    assert 'class="yp-say"' in brand.say("**5 of 68 orders** are at risk.", ["AFKO", "RESB"])
    assert "<strong>5 of 68 orders</strong>" in brand.say("**5 of 68 orders** are at risk.", [])
    assert "AFKO · RESB" in brand.say("x", ["AFKO", "RESB"])
    assert 'class="yp-chip"' in brand.chip("needs_review")
    assert "Step 2 of 4 · Find" in brand.steps(2) and brand.steps(2).count("<i ") == 4
    assert brand.counters(3, 10).count("<i ") == 10
    assert brand.counters(40).count("<i ") == 25  # one counter per record, at most 25
    assert 'class="yp-loader"' in brand.loader(3, 5, "Counting… reading EKET")
    merge = drawn(brand.merge_story([11, 13], 4, "x"))
    assert "#11" in merge and "#13" in merge and ">#4<" in merge
    assert "<svg" not in brand.merge_story([11, 13], 4, "x"), "st.html removes inline SVG"
    assert 'class="yp-bubble"' in brand.bubble("Which orders?")
    assert 'class="yp-tabs"' in brand.tab_list([("README", "How to use this workbook")])


def test_text_is_escaped():
    assert "<script>" not in brand.say("<script>alert(1)</script>", ["<b>"])
    assert "<img" not in brand.chip("ok", "<img src=x>")


def test_severity_words_are_fixed():
    words = {kind: brand.chip(kind) for kind in ("at_risk", "needs_review", "ok", "no_data")}
    for kind, word in [("at_risk", "At risk"), ("needs_review", "Needs review"), ("ok", "OK"),
                       ("no_data", "No data")]:  # fmt: skip
        assert f">{word}</span>" in words[kind]
    card = brand.check_card("Price unit error", 12, "line", "$4.47M as keyed", "Why.", 25)
    assert "Needs review" in card and "At risk" not in card
    assert ">OK</span>" in brand.check_card("Receipt before PO", 0, "line", "$0", "Why.", 25)


def test_gold_only_when_the_check_passed():
    assert brand.verified(True, "matches Supply risk").count("Verified · matches Supply risk") == 1
    for failed in (False, None, 0, 1, "yes"):
        assert brand.verified(failed, "matches Supply risk") == ""
        assert brand.checks_passed(failed) == ""
    assert "Checks passed" in brand.checks_passed(True)
    assert 'class="gold"' not in brand.loader(4, 5, "")  # the answer waits for the end
    assert 'class="gold"' in brand.loader(5, 5, "")


def test_page_sentences_come_from_the_engine(one_world):
    from ui import queries, sentences
    from ui.queries import Filters

    health = queries.data_health(one_world.con, Filters())
    said, sources = sentences.data_health(health)
    assert f"**{health['score']['score']:.1%} healthy**" in said
    assert f"{health['score']['total_lines']:,} PO lines" in sources[0]
    changed = {**health, "score": {**health["score"], "score": 0.9123}}
    assert "91.2% healthy" in sentences.data_health(changed)[0]
    clean = {**health, "checks": {k: {**c, "count": 0} for k, c in health["checks"].items()}}
    assert "All four checks pass." in sentences.data_health(clean)[0]

    risk = queries.supply_risk(one_world.con, Filters())
    said, _ = sentences.supply_risk(risk, 30, 0.965)
    orders = len(risk["orders"])
    assert f"**{orders} of {risk['orders_in_horizon']} orders**" in said
    assert "Orisento, whose on time rate fell from 95% to 70%" in said
    fewer = {**risk, "orders": risk["orders"].iloc[:2], "value_at_risk": 1_000_000.0}
    assert (
        "**2 of" in sentences.supply_risk(fewer, 30, 0.965)[0]
        and "$1.00M" in (sentences.supply_risk(fewer, 30, 0.965)[0])
    )
    none = {**risk, "orders": risk["orders"].iloc[:0]}
    assert sentences.supply_risk(none, 30, 0.965)[0].startswith("No orders")


def test_kpi_cards_wrap_their_labels_and_shrink_their_values_instead_of_cutting_them():
    """At about 1,000 pixels the cards read "Health sc..." and "$55...": checked in Chromium at
    900, 1024, 1280 and 1440 pixels with these rules, nothing is cut off."""
    css = " ".join(brand.CSS.split())
    assert '[data-testid="stColumn"] [data-testid="stMetric"] {container-type: inline-size}' in css
    label = css.split('[data-testid="stColumn"] [data-testid="stMetricLabel"] * {')[1].split("}")[0]
    assert "white-space: normal" in label and "text-overflow: clip" in label
    assert "font-size: min(2.25rem, 23cqi)" in css, "the value shrinks with its card, to 36px"
    assert "overflow-wrap: anywhere" in css.split(".yp-mono {")[1].split("}")[0]
    assert "flex-wrap: wrap" in css.split(".yp-card-top {")[1].split("}")[0], "chip under the name"


def test_the_order_risk_sentence_agrees_with_the_suppliers_involved(one_world):
    """Two reviewers read "All wait on Orisento" beside "Suppliers involved: 2": the page's line now
    names the other supplier too, with how many orders need it."""
    from ui import queries, sentences, text
    from ui.queries import Filters

    risk = queries.supply_risk(one_world.con, Filters())
    assert len(risk["suppliers_involved"]) == 2
    said, _ = sentences.supply_risk(risk, 30, 0.965)
    assert said.endswith(
        "All wait on Orisento, whose on time rate fell from 95% to 70%; 2 also need parts from "
        "Arneses."
    )
    assert text.also_from([("Arneses Punta Brava", 1), ("Voltamere Cells", 3)]) == (
        "; 1 also needs parts from Arneses, 3 from Voltamere"
    )
