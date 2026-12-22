"""The "ƒx how?" popover on every KPI (docs/POLISH.md 5.1): formula, arithmetic, rows and SQL."""

import pytest
from streamlit.testing.v1 import AppTest

from data import gen
from engine.config import definitions
from tests.conftest import DATES
from ui import queries, text
from ui.queries import Filters, Weights

PAGES = ["data_health", "supply_risk", "spend", "suppliers"]


@pytest.fixture(scope="module")
def con(one_world):
    return one_world.con


@pytest.fixture(scope="module")
def app_data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("app")
    gen.write(DATES[0], folder)
    return folder


@pytest.fixture
def app(app_data, monkeypatch):
    monkeypatch.setattr(gen, "RAW_DIR", app_data)
    return AppTest.from_file("../app.py", default_timeout=60)


def show(app, page: str):
    app.run()
    if page != "data_health":
        app.switch_page(f"views/{page}.py").run()
    assert not app.exception
    return app


def htmls(app) -> str:
    return " ".join(str(h.proto.body) for h in app.get("html"))


@pytest.mark.parametrize("page", PAGES)
def test_every_kpi_has_a_how_popover_with_its_arithmetic(app, page):
    show(app, page)
    found = htmls(app)
    assert found.count('class="yp-how"') == 4
    assert found.count("<b>= ") == 4


def test_the_arithmetic_quotes_the_engine(app, con):
    show(app, "data_health")
    score = queries.data_health(con, Filters())["score"]
    assert (
        f"1 − {score['flagged_lines']:,} ÷ {score['total_lines']:,} = "
        f"{text.percent(score['score'])}" in htmls(app)
    )
    app.switch_page("views/supply_risk.py").run()
    risk = queries.supply_risk(con, Filters())
    units = int(risk["orders"]["PSMNG"].sum())
    assert f"{units:,} units on {len(risk['orders'])} orders" in htmls(app)
    assert f"= ${risk['value_at_risk']:,.0f}" in htmls(app)


def test_the_formula_comes_from_metrics_yaml(app):
    show(app, "data_health")
    formula = definitions()["data_quality_checks"]["data_health_score"]["formula"]
    assert " ".join(formula.split()) in htmls(app)


def test_the_negotiation_score_is_the_sum_of_its_points(con):
    ranked = queries.suppliers(con, Filters(), Weights())["ranked"]
    first = ranked.iloc[0]
    points = [first[c] for c in ranked.columns if c.startswith("points_")]
    assert sum(points) == pytest.approx(first["score"], abs=0.05)


def test_spend_under_management_is_managed_over_addressable(con):
    spend = queries.spend_and_savings(con, Filters())
    assert spend["managed_spend"] / spend["addressable_spend"] == pytest.approx(
        spend["spend_under_management"]
    )


def test_open_the_rows_shows_the_rows_behind_the_number(app, con):
    show(app, "supply_risk")
    orders = queries.supply_risk(con, Filters())["orders"]
    label = f"Open the {text.count(len(orders), 'row')}"
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception
    shown = [d.value for d in app.dataframe if "Order" in d.value.columns]
    assert any(list(frame["Order"]) == list(orders["AUFNR"]) for frame in shown)
