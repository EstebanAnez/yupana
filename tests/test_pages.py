"""Smoke tests: every page's data functions, then the real app with Streamlit's test runner."""

import json

import pytest
from streamlit.testing.v1 import AppTest

from data import gen
from engine import metrics, quality, risk, scores
from tests.conftest import DATES
from ui import queries, text
from ui.drawers import order_chain
from ui.queries import Filters

SENSORS = Filters(category=("SENS",), months=6)
NOTHING = Filters(buyer=("N05",), category=("SENS",))  # that group never buys sensors


@pytest.fixture(scope="module")
def con(one_world):
    return one_world.con


def test_filter_options(con):
    options = queries.options(con)
    assert len(options["buyer"]) == 8 and len(options["category"]) == 14
    assert "VEHC" not in options["category"], "vehicles are built, not bought"


def test_data_health(con):
    health = queries.data_health(con, Filters())
    assert len(health["checks"]) == 4
    assert len(health["fixes"]) == sum(c["count"] for c in health["checks"].values())
    price = health["checks"]["price_unit_error"]
    assert price["spend_at_stake"] > 50 * price["expected_spend"]
    assert list(health["fixes"]["spend"]) == sorted(health["fixes"]["spend"], reverse=True)
    units = health["fixes"].query("check == 'price_unit_error'")["fix"]
    assert set(units) == {"Price unit to 100"}
    score = health["score"]  # the card names the duplicate's lines, which the list shows as records
    assert 0 < score["duplicate_lines"] < score["flagged_lines"]


def test_filters_shorten_the_fix_list_but_not_the_score(con):
    everything = queries.data_health(con, Filters())
    fasteners = queries.data_health(con, Filters(category=("FAST",)))
    assert 0 < len(fasteners["fixes"]) < len(everything["fixes"])
    assert fasteners["score"] == everything["score"]


def test_the_duplicate_supplier_stays_under_its_own_category_and_name(con):
    everything = queries.data_health(con, Filters())["fixes"]
    duplicates = everything[everything["check"] == "duplicate_vendor"]
    golden = duplicates["LIFNR"].iloc[0]
    for filters in (Filters(category=("CAST",)), Filters(vendor=(golden,))):
        fixes = queries.data_health(con, filters)["fixes"]
        assert (fixes["check"] == "duplicate_vendor").sum() == 2


def test_fix_list_total_counts_each_line_once_like_the_kpi(con):
    health = queries.data_health(con, Filters())
    keyed, expected = queries.fix_list_totals(health["fixes"])
    assert keyed == pytest.approx(health["stake"]["spend_at_stake"])
    assert expected == pytest.approx(health["stake"]["expected_spend"])


@pytest.mark.parametrize("check", sorted(text.CHECKS))
def test_every_flagged_record_opens(con, check):
    if check == "duplicate_vendor":
        detail = queries.flagged_record(con, check, None, None)
        assert detail["rank"]["rank_after"].min() < detail["rank"]["rank_before"].min()
    else:
        row = quality.run_check(con, check).rows.iloc[0]
        detail = queries.flagged_record(con, check, row["EBELN"], int(row["EBELP"]))
        assert detail["line"]["spend"] == pytest.approx(row["spend"])
    assert detail["golden"] and detail["sql"]


def test_supply_risk(con):
    risk = queries.supply_risk(con, Filters())
    assert len(risk["orders"]) == 5
    assert risk["value_at_risk"] == pytest.approx(risk["orders"]["value_at_risk"].sum())
    # Suppliers need review; "At risk" is kept for production orders (docs/BRAND.md).
    assert risk["delivery"]["status"].iloc[0] == text.NEEDS_REVIEW
    assert text.AT_RISK not in set(risk["delivery"]["status"])
    assert set(risk["sql"]) >= {"production_order_risk", "lead_time_trend", "on_time_trend"}


def test_every_supplier_that_is_not_ok_says_why(con):
    delivery = queries.supply_risk(con, Filters())["delivery"]
    for row in delivery.itertuples():
        assert (row.why == text.OK) == (row.status == text.OK)
        if row.status == text.NEEDS_REVIEW:
            assert row.why in text.REASONS.values(), "a supplier that needs review says why"
    drifting = delivery[delivery["quality_drift"] & (delivery["on_time_recent"] > 0.9)]
    assert set(drifting["why"]) == {text.REASONS["quality_drift"]}


def test_otif_has_a_colored_chip_and_a_word():
    assert text.otif(0.838) == "Needs review 83.8%"
    assert text.chip_color("Needs review 83.8%") == "orange"
    assert text.otif(0.9) == "OK 90.0%" and text.chip_color("OK 90.0%") == "green"
    assert text.otif(float("nan")) == text.NO_DATA


def test_no_emoji_in_status_words():
    words = [*text.REASONS.values(), *text.CONTRACTS.values(), text.OTHER_REASON, text.COVERED,
             text.AT_RISK, text.NEEDS_REVIEW, text.OK, text.NO_DATA]  # fmt: skip
    assert all(word.isascii() for word in words)
    assert text.chip_color(text.AT_RISK) == "red" and text.chip_color(text.NEEDS_REVIEW) == "orange"


def test_short_names_of_products_and_parts():
    assert text.short_product("Kestrova Pallas SUV long range AWD") == "Pallas SUV"
    assert text.short_parts(["Front radar module 77GHz"]) == "Front radar module"
    assert text.short_parts(["Front radar module 77GHz", "Harness"]) == "Front radar module +1"
    assert text.short_parts([]) == ""


def test_sparklines_leave_out_the_two_partial_months(con):
    spend = queries.spend_and_savings(con, Filters())
    whole = spend["by"]["month"]["spend"].iloc[1:-1]
    assert spend["trends"]["spend"] == pytest.approx(whole.tolist())
    assert set(spend["pareto"]["spend_by_month"].map(len)) == {len(whole)}


def test_supply_risk_follows_the_filters(con):
    everything = queries.supply_risk(con, Filters())
    assert len(everything["covered"]) + 5 == everything["orders_in_horizon"]
    harness = queries.supply_risk(con, Filters(category=("HARN",)))
    assert len(harness["orders"]) == 2
    # A chosen order keeps its whole story: every short part, supplier and reason together.
    for row in harness["orders"].to_dict("records"):
        same = everything["orders"].set_index("AUFNR").loc[row["AUFNR"]]
        assert row["suppliers"] == same["suppliers"] and len(row["suppliers"]) == 2
        assert row["reasons"] == same["reasons"] and "quality_drift" in row["reasons"]
        assert len(row["short_components"]) == harness["short_components"] == 2
    assert len(harness["suppliers_involved"]) == 2
    nothing = queries.supply_risk(con, NOTHING)
    assert nothing["orders"].empty and nothing["value_at_risk"] == 0


def test_every_at_risk_order_opens_with_its_chain(con):
    for aufnr in queries.supply_risk(con, Filters())["orders"]["AUFNR"]:
        detail = queries.order_detail(con, aufnr)
        chain = order_chain(detail)
        for part in detail["parts"].itertuples():
            assert f'"{part.MATNR}" -> "{part.LIFNR}"' in chain
            assert all(f"{part.LIFNR}-{reason}" in chain for reason in part.reasons)


def test_spend_and_savings(con):
    spend = queries.spend_and_savings(con, Filters())
    assert spend["spend"] == pytest.approx(spend["pareto"]["spend"].sum())
    for by, frame in spend["by"].items():
        assert spend["spend"] == pytest.approx(frame["spend"].sum()), by
    for kind in ("hard_savings", "cost_avoidance"):
        assert spend[kind] == pytest.approx(spend["savings"][kind].sum())
    months = spend["pareto"]["spend_by_month"].map(len)
    assert months.nunique() == 1, "months without orders must stay in the sparkline"
    problems = spend["actions"]["problem"].str
    assert problems.contains("No contract").any() and problems.contains("ends in 45 days").any()


@pytest.mark.parametrize("filters", [SENSORS, NOTHING], ids=["sensors", "nothing"])
def test_spend_follows_the_filters(con, filters):
    spend = queries.spend_and_savings(con, filters)
    assert set(spend["by"]["category"]["MATKL"]) <= {"SENS"}
    assert (spend["spend"] == 0) == (filters == NOTHING)


def test_lead_time_history(con):
    vendor = queries.supply_risk(con, Filters())["suppliers_involved"][0]
    history = queries.lead_time_history(con, (vendor,), 6)
    assert set(history["lead_time"]["LIFNR"]) == {vendor}
    assert vendor in history["normal"].index


def test_every_supplier_opens(con):
    for lifnr in queries.options(con)["vendor"]:
        profile = queries.supplier_profile(con, lifnr)
        assert profile["contract"]["contract_status"] in text.CONTRACTS


# -------------------------------------------------------------------- the app itself


DEFAULT = tuple(scores.default_weights().items())


def test_suppliers_are_ranked_with_reasons_in_words(con):
    page = queries.suppliers(con, Filters(), DEFAULT)
    engine = scores.negotiation_priority(con)
    assert page["ranked"]["LIFNR"].tolist() == engine["LIFNR"].tolist()
    first = page["ranked"].iloc[0]
    assert "No agreement" in first["reasons"] and "by spend" in first["reasons"]
    assert sum(points for _, _, points in first["factors"]) == pytest.approx(first["score"])
    without = engine[(engine["contract_status"] == "none") & ~engine["has_info_record"]]
    count, spend = page["no_agreement"]
    assert count == len(without) and spend == pytest.approx(without["annual_spend"].sum())


def test_filters_choose_suppliers_but_never_change_a_score(con):
    everyone = queries.suppliers(con, Filters(), DEFAULT)["ranked"].set_index("LIFNR")
    sensors = queries.suppliers(con, SENSORS, DEFAULT)["ranked"].set_index("LIFNR")
    assert 0 < len(sensors) < len(everyone)
    assert (sensors["score"] == everyone.loc[sensors.index, "score"]).all()
    assert (sensors["rank"] == everyone.loc[sensors.index, "rank"]).all()
    assert queries.suppliers(con, NOTHING, DEFAULT)["ranked"].empty


def test_every_factor_has_words_for_every_supplier(con):
    for factors in queries.negotiation(con, DEFAULT)["factors"]:
        for name, words, _ in factors:
            assert name in text.FACTORS and words and "nan" not in words


@pytest.fixture(scope="module")
def app_data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("app")
    gen.write(DATES[0], folder)
    return folder


@pytest.fixture
def app(app_data, monkeypatch):
    """The real app on its own generated data."""
    monkeypatch.setattr(gen, "RAW_DIR", app_data)
    return AppTest.from_file("../app.py", default_timeout=60)


def show(app, page: str = "data_health"):
    app.run()
    if page != "data_health":
        app.switch_page(f"views/{page}.py").run()
    assert not app.exception
    return app


@pytest.mark.parametrize(
    ("page", "kpis"),
    [
        (
            "data_health",
            lambda con: [
                ("Health score", text.percent(quality.data_health_score(con)["score"])),
                ("Spend at stake", text.money(quality.spend_at_stake(con)["spend_at_stake"])),
            ],
        ),
        (
            "supply_risk",
            lambda con: [
                ("Orders at risk, next 30 days", "5"),
                ("Value at risk", text.money(risk.risk_summary(con)["value_at_risk"].sum())),
            ],
        ),
        (
            "spend",
            lambda con: [
                ("12 month spend", text.money(metrics.spend(con)["spend"][0])),
                ("Hard savings", text.money(metrics.hard_savings(con)["hard_savings"][0])),
                ("Cost avoidance", text.money(metrics.cost_avoidance(con)["cost_avoidance"][0])),
            ],
        ),
        (
            "suppliers",
            lambda con: [
                ("Talk to first", scores.negotiation_priority(con)["vendor_name"][0].split()[0]),
                ("Contracts ending in 90 days", "2"),
                ("Strategic categories", "3 of 12"),
            ],
        ),
    ],
)
def test_page_shows_the_engine_numbers(app, con, page, kpis):
    show(app, page)
    shown = {m.label: m.value for m in app.metric}
    assert len(shown) == 4
    for label, value in kpis(con):
        assert shown[label] == value


@pytest.mark.parametrize(
    ("page", "words"),
    [
        ("data_health", "No flagged records for these filters."),
        ("supply_risk", "No orders at risk in the next 30 days for these filters."),
        ("spend", "No purchase orders match these filters."),
        ("suppliers", "No supplier matches these filters."),
    ],
)
def test_page_says_why_it_is_empty(app, page, words):
    app.session_state["buyer"] = ["N05"]
    app.session_state["category"] = ["SENS"]
    show(app, page)
    assert any(words in i.value for i in app.info)


@pytest.mark.parametrize("page", ["data_health", "supply_risk", "spend", "suppliers"])
def test_page_works_for_three_months_of_one_category(app, page):
    app.session_state["category"] = ["HARN"]
    app.session_state["period"] = 3
    show(app, page)


def test_a_status_stays_with_its_record_when_the_list_changes(app, con):
    show(app, "spend")
    supplier = queries.spend_and_savings(con, Filters())["actions"]["LIFNR"][0]
    app.session_state["tracker"] = {f"agreement:{supplier}": {"Status": "Done"}}
    for months in (12, 6):
        app.session_state["period"] = months
        app.run()
        actions = queries.spend_and_savings(con, Filters(months=months))["actions"]
        table = next(d.value for d in app.dataframe if "Why it matters" in d.proto.columns)
        done = [s == "Done" for s in table["Status"]]
        assert done == [v == supplier for v in actions["LIFNR"]]


def test_saved_view_sets_the_filters_and_lets_go_when_one_changes(app):
    show(app, "spend")  # a page with a Period box
    app.selectbox(key="view").set_value("Sensors, last 6 months").run()
    assert app.multiselect(key="category").value == ["SENS"]
    assert app.selectbox(key="period").value == 6
    app.multiselect(key="category").set_value(["FAST"]).run()
    assert app.selectbox(key="view").value is None
    app.button(key="clear_filters").click().run()
    assert app.multiselect(key="category").value == []


def test_data_health_has_no_period_box_and_says_what_each_number_covers(app):
    """The Period box changed nothing on Data health, and the bar said "Last 12 months" over
    check cards that count all the data (20 lines, 2 of them older than 12 months)."""
    show(app)
    assert "period" not in [box.key for box in app.selectbox]
    showing = next(c.value for c in app.caption if c.value.startswith("Showing:"))
    assert showing == (
        "Showing: All records · the filters choose the fix list. The checks cover "
        "all the data; the health score and flagged lines, the last 12 months"
    )


def test_supplier_drawer_of_an_uninspected_supplier_has_no_nan(app, con):
    supplier = (
        metrics.spend(con, by=["vendor", "category"]).query("MATKL == 'ITSW'")["LIFNR"].iloc[0]
    )
    show(app)
    app.session_state["drawer"] = ("supplier", supplier)
    app.run()
    assert not app.exception
    words = [m.value for m in app.markdown]
    assert any("Not inspected" in w for w in words)
    assert not any("nan" in w.lower().split() or "**nan**" in w.lower() for w in words)


def test_drawers_open_one_after_the_other(app, con):
    order = queries.supply_risk(con, Filters())["orders"]["AUFNR"][0]
    show(app, "supply_risk")
    app.session_state["drawer"] = ("order", order)
    app.run()
    assert not app.exception
    assert any(order in h.proto.body and "At risk" in h.proto.body for h in app.get("html"))
    next(b for b in app.button if b.label.startswith("Open supplier")).click().run()
    assert not app.exception
    assert any("12 month spend" in m.value for m in app.markdown)


def test_a_weight_slider_changes_the_ranking_and_reset_brings_it_back(app, con):
    def first():
        return next(m.value for m in app.metric if m.label == "Talk to first")

    show(app, "suppliers")
    top = text.short_name(scores.negotiation_priority(con)["vendor_name"][0])
    assert first() == top
    for name in scores.default_weights():
        app.slider(key=f"weight_{name}").set_value(100 if name == "high_defect_ppm" else 0)
    app.run()
    worst = metrics.defect_ppm(con, by="vendor").nlargest(1, "defect_ppm")["vendor_name"].iloc[0]
    assert first() == text.short_name(worst) != top
    next(b for b in app.button if b.label == "Reset weights").click().run()
    assert first() == top and not app.exception


def test_all_weights_at_zero_fall_back_to_the_defaults(app, con):
    show(app, "suppliers")
    for name in scores.default_weights():
        app.slider(key=f"weight_{name}").set_value(0)
    app.run()
    top = scores.negotiation_priority(con)["vendor_name"][0]
    assert app.metric[0].value == text.short_name(top) and not app.exception
    assert any("default weights are used" in c.value for c in app.caption)


def test_own_weights_are_named_and_kept_in_the_drawers_of_other_pages(app, con):
    show(app, "suppliers")
    app.slider(key="weight_annual_spend").set_value(100).run()
    assert any("own weights" in c.value for c in app.caption)
    weights = tuple(
        (n, 1.0 if n == "annual_spend" else w) for n, w in scores.default_weights().items()
    )
    top = queries.negotiation(con, weights).iloc[0]
    show(app, "supply_risk")
    app.session_state["drawer"] = ("supplier", top["LIFNR"], "Priority")
    app.run()
    assert any(f"{top['score']:.1f} of 100 points" in m.value for m in app.markdown)


def test_a_link_brings_the_weights_along(app):
    app.query_params["weight_annual_spend"] = "100"
    show(app, "suppliers")
    assert app.slider(key="weight_annual_spend").value == 100
    assert any("own weights" in c.value for c in app.caption)


@pytest.mark.parametrize("page", ["data_health", "supply_risk", "spend", "suppliers"])
def test_the_column_of_open_buttons_is_headed_details(app, page):
    """The first column of a table was unlabeled, with "Open" in every row: it is "Details", with
    a tooltip, on every table that opens a row in the side panel."""
    show(app, page)
    headed = [json.loads(d.proto.columns).get("open") for d in app.dataframe]
    headed = [h for h in headed if h]
    assert headed, "this page has a table with Open buttons"
    for header in headed:
        assert header["label"] == "Details"
        assert header["help"] == "Open this row in the side panel"


def test_the_suppliers_page_says_what_the_score_is_out_of(app, con):
    """The score is 0 to 100 (data/metrics.yaml): the card reads "74.6 of 100", not "74.6
    points", and the table's header says the scale."""
    show(app, "suppliers")
    top = scores.negotiation_priority(con).iloc[0]
    notes = " ".join(h.proto.body for h in app.get("html") if "yp-kpi-note" in h.proto.body)
    assert f"{top['score']:.1f} of 100" in notes and " points" not in notes
    table = json.loads(app.dataframe[0].proto.columns)
    assert table["score"]["label"] == "Priority score (0 to 100)"


def test_the_priority_tab_explains_the_score(app, con):
    show(app, "suppliers")
    top = scores.negotiation_priority(con).iloc[0]
    app.session_state["drawer"] = ("supplier", top["LIFNR"], "Priority")
    app.run()
    assert not app.exception
    assert any(f"{top['score']:.1f} of 100 points" in m.value for m in app.markdown)


def test_send_to_sheets_without_credentials_says_what_to_do(app, monkeypatch):
    from sheets import client as sheets_client

    def missing():
        raise sheets_client.NotSetUp("Google Sheets is not set up yet. See docs/SHEETS_SETUP.md.")

    monkeypatch.setattr(sheets_client, "connect", missing)
    monkeypatch.setattr(sheets_client, "has_key", lambda: True)  # a key, but not all the settings
    show(app)
    send = next(b for b in app.button if b.label == "Send fix list to Sheets")
    send.click().run()
    assert not app.exception
    assert any("SHEETS_SETUP.md" in i.value for i in app.info)


def test_send_to_sheets_writes_the_table_as_shown(app, monkeypatch):
    from sheets import client as sheets_client
    from tests.fake_sheets import FakeClient

    fake = FakeClient()
    book = fake.create("workbook")
    monkeypatch.setattr(sheets_client, "connect", lambda: fake)
    monkeypatch.setattr(sheets_client, "settings", lambda: sheets_client.Settings(book.id, ""))
    show(app, "supply_risk")
    app.button(key="orders_at_risk_sheets").click().run()
    assert not app.exception
    assert app.toast[0].value.startswith("Sent to Sheets · tab Table Orders at risk")
    rows = book.worksheet("Table Orders at risk").get_all_values()
    assert rows[1][:3] == ["Order", "Starts", "Product"] and len(rows) == 2 + 5


def test_send_to_sheets_sits_in_the_supply_risk_title_row(app, monkeypatch):
    from ui import sheets

    sent = []
    monkeypatch.setattr(sheets, "send_workbook", lambda con: sent.append(con))
    show(app, "supply_risk")
    titled = [b for b in app.button if b.label == "Send to Sheets"]
    assert titled[0].key == "send_workbook" and titled[0].proto.type != "primary"
    titled[0].click().run()
    assert not app.exception and len(sent) == 1


def test_the_order_drawer_sends_its_short_components_to_sheets(app, con, monkeypatch):
    from ui import sheets

    sent = []
    monkeypatch.setattr(sheets, "send_table", lambda title, frame, _: sent.append((title, frame)))
    order = queries.supply_risk(con, Filters())["orders"]["AUFNR"][0]
    show(app, "supply_risk")
    app.session_state["drawer"] = ("order", order)
    app.run()
    app.button(key="order_to_sheets").click().run()
    assert not app.exception
    title, frame = sent[0]
    assert title == f"Order {order}" and set(frame["Order"]) == {order}
    assert {"Component", "Supplier", "Missing"} <= set(frame.columns)


def test_the_sidebar_card_shows_the_engines_health_score(app, con):
    show(app)
    cards = [h.proto.body for h in app.sidebar.get("html") if "yp-health" in h.proto.body]
    score = quality.data_health_score(con)["score"]
    assert len(cards) == 1 and f"{score:.1%}" in cards[0] and "Dec 20, 2026" in cards[0]


def test_the_workbook_dialog_shows_its_tabs_and_the_check_read_back(app, monkeypatch):
    from sheets import client as sheets_client
    from sheets import export
    from tests.fake_sheets import FakeClient

    fake = FakeClient()
    book = fake.create("Yupana")
    monkeypatch.setattr(sheets_client, "connect", lambda: fake)
    monkeypatch.setattr(sheets_client, "settings", lambda: sheets_client.Settings(book.id, ""))
    show(app)
    next(b for b in app.button if b.label == "Send fix list to Sheets").click().run()
    assert not app.exception
    shown = " ".join(h.proto.body for h in app.get("html"))
    assert all(tab in shown for tab in export.ORDER)
    compared = sum(1 for row in book.worksheet("Check").get_all_values()[3:] if row[0])
    assert f"Check tab: {compared} of {compared} totals match the app" in shown
    assert "Verified" in shown
    assert "Download .xlsx" in [b.label for b in app.get("download_button")]


def test_a_failed_read_back_of_the_check_tab_is_a_calm_warning(app, monkeypatch):
    from sheets import client as sheets_client
    from tests.fake_sheets import FakeClient
    from ui import sheets as ui_sheets

    fake = FakeClient()
    book = fake.create("Yupana")
    monkeypatch.setattr(sheets_client, "connect", lambda: fake)
    monkeypatch.setattr(sheets_client, "settings", lambda: sheets_client.Settings(book.id, ""))

    def lost(book):
        raise ConnectionError("network lost")

    monkeypatch.setattr(ui_sheets.verify, "tally", lost)
    show(app)
    next(b for b in app.button if b.label == "Send fix list to Sheets").click().run()
    assert not app.exception and "Couldn't reach Google Sheets" in app.warning[0].value
    assert "download the .xlsx" in app.warning[0].value
    assert "Download .xlsx" in [b.label for b in app.get("download_button")]


def test_without_google_sheets_the_workbook_is_offered_as_xlsx(app):
    from ui import sheets as ui_sheets

    show(app)
    next(b for b in app.button if b.label == "Send fix list to Sheets").click().run()
    # The live demo has no key on purpose: a visitor reads that, not setup steps
    assert not app.exception and app.info[0].value == ui_sheets.NO_GOOGLE[True]
    assert "no Google account connected" in app.info[0].value
    assert "SHEETS_SETUP" not in app.info[0].value
    assert "Download .xlsx" in [b.label for b in app.get("download_button")]


def _kpis(app) -> list[str]:
    return [m.value for m in app.metric]


def test_a_what_if_scenario_shows_before_and_after_and_saving_keeps_the_baseline(app):
    show(app, "supply_risk")
    baseline = _kpis(app)
    assert any("Move a control to try a scenario" in h.proto.body for h in app.get("html"))
    line = app.selectbox(key="wi_line")
    line.select(line.options[0]).run()
    assert not app.exception
    bodies = [h.proto.body for h in app.get("html")]
    assert any("yp-ba-row" in b and "<s>" in b for b in bodies), "before struck through"
    assert any(b.startswith('<div class="yp-say">') and "expedite" in b for b in bodies)
    cost = next(b for b in bodies if "Expedite cost" in b)  # value off the list is not a saving
    assert "off the risk list" in cost and "saves" not in cost
    assert app.query_params["scenario"][0].startswith("e")
    app.button(key="save_scenario").click().run()
    assert any("yp-scenarios" in h.proto.body and "<b>A</b>" in h.proto.body
               for h in app.get("html"))  # fmt: skip
    assert _kpis(app) == baseline, "saving a scenario never changes the page's baseline"
    app.button(key="wi_reset").click().run()
    assert "scenario" not in app.query_params and _kpis(app) == baseline


def test_a_scenario_in_the_link_sets_the_controls(app, con):
    from engine.scenario import Scenario

    vendor = risk.production_order_risk(con)["LIFNR"].iloc[0]
    app.query_params["scenario"] = Scenario(delay=((vendor, 12),)).text()
    show(app, "supply_risk")
    assert app.slider(key=f"wi_delay_{vendor}").value == 12
    assert app.button(key="save_scenario").label == "Save scenario"


@pytest.mark.parametrize("page", ["data_health", "supply_risk", "spend", "suppliers", "analyst"])
def test_every_header_says_the_date_of_the_data_not_only_the_sidebar(app, con, page):
    show(app, page)
    day = text.day(con.execute("SELECT as_of()").fetchall()[0][0])
    heads = [h.proto.body for h in app.get("html") if 'class="yp-head"' in h.proto.body]
    assert len(heads) == 1, "one header line above the title"
    assert f"Data as of <b>{day}</b> · synthetic" in heads[0]
    assert "count from" in heads[0], "it says the relative dates count from this day"
    assert ("Step " in heads[0]) == (page in ("data_health", "supply_risk", "analyst"))


@pytest.mark.parametrize("point", ["Spend was $45.0M [F1][F2].", "Spend was $45.0M [F1, F2]."])
def test_two_sources_side_by_side_read_as_two(point):
    """A reviewer read "F1F2" in a brief: the model wrote [F1][F2], and the two links touched."""
    from ui.drawers import _cite

    assert _cite(point).endswith("[F1](#source-f1) [F2](#source-f2).")


def test_the_supplier_drawer_names_otif_and_on_time_apart(app, con):
    """A reviewer read "On time and in full 91.7%" above "Halvorsen delivers 96% on time" as one
    number. Each now says its metric (otif, on_time in data/metrics.yaml) and its window."""
    from ui.drawers import on_time_title

    trend = metrics.on_time_trend(con)
    row = trend[trend["vendor_name"].str.startswith("Halvorsen")].iloc[0]
    title = on_time_title("Halvorsen", row)
    assert title == f"Halvorsen on time, last 90 days: {row['on_time_recent']:.0%}"
    show(app)
    app.session_state["drawer"] = ("supplier", row["LIFNR"])
    app.run()
    assert not app.exception
    words = " ".join(m.value for m in app.markdown)
    assert ":gray[On time in full (OTIF), 12 months]" in words
    assert "On time and in full" not in words and "in full" not in title
