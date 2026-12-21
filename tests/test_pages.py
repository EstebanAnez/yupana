"""Smoke tests: every page's data functions, then the real app with Streamlit's test runner."""

import pytest
from streamlit.testing.v1 import AppTest

from data import gen
from engine import quality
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
    assert set(units) == {"Set the price unit to 100"}


def test_filters_shorten_the_fix_list_but_not_the_score(con):
    everything = queries.data_health(con, Filters())
    fasteners = queries.data_health(con, Filters(category=("FAST",)))
    assert 0 < len(fasteners["fixes"]) < len(everything["fixes"])
    assert fasteners["score"] == everything["score"]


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
    assert risk["delivery"]["status"].iloc[0] == text.AT_RISK
    assert set(risk["sql"]) >= {"production_order_risk", "lead_time_trend", "on_time_trend"}


def test_supply_risk_follows_the_filters(con):
    assert len(queries.supply_risk(con, Filters(category=("HARN",)))["orders"]) == 2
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
    ("page", "first_kpi"),
    [
        ("data_health", "Health score"),
        ("supply_risk", "Orders at risk, next 30 days"),
        ("spend", "12 month spend"),
    ],
)
def test_page_renders(app, page, first_kpi):
    show(app, page)
    assert app.metric[0].label == first_kpi
    assert len(app.metric) == 4


@pytest.mark.parametrize("page", ["data_health", "supply_risk", "spend"])
def test_page_survives_a_filter_without_matches(app, page):
    app.session_state["buyer"] = ["N05"]
    app.session_state["category"] = ["SENS"]
    show(app, page)
    assert any(i.value for i in app.info), "an empty table must say why it is empty"


def test_drawers_open_one_after_the_other(app, con):
    order = queries.supply_risk(con, Filters())["orders"]["AUFNR"][0]
    show(app, "supply_risk")
    app.session_state["drawer"] = ("order", order)
    app.run()
    assert not app.exception
    assert any(order in m.value for m in app.markdown)
    next(b for b in app.button if b.label.startswith("Open supplier")).click().run()
    assert not app.exception
    assert any("12 month spend" in m.value for m in app.markdown)
