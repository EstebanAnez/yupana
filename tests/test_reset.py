"""Demo reset (docs/POLISH.md 5.7): statuses, notes, scenarios and the tour go; the data stays."""

import pytest
from streamlit.testing.v1 import AppTest

from data import gen
from tests.conftest import DATES
from ui import data


@pytest.fixture(scope="module")
def app_data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("app")
    gen.write(DATES[0], folder)
    return folder


@pytest.fixture
def app(app_data, monkeypatch):
    monkeypatch.setattr(gen, "RAW_DIR", app_data)
    return AppTest.from_file("../app.py", default_timeout=60)


def test_reset_clears_the_session_and_returns_to_data_health(app):
    app.query_params["scenario"] = "d100633.10"
    app.run()
    app.switch_page("views/supply_risk.py").run()
    assert not app.exception
    version = data.version()
    assert "tour" not in app.session_state
    app.session_state["tracker"] = {"1000453": {"Status": "Done", "Owner": "", "Notes": "x"}}
    app.session_state["order_lines"] = {"1000453": ["4500002911/10"]}
    app.session_state["tour"] = 2
    assert any(str(k).startswith("wi_delay_") for k in app.session_state)  # the link's scenario
    next(b for b in app.button if b.key == "demo_reset").click().run()
    assert not app.exception
    kept = set(app.session_state)
    assert not {"tracker", "order_lines", "tour"} & kept
    assert not [k for k in kept if str(k).startswith(("take_", "wi_delay_", "wi_saved"))]
    assert "scenario" not in app.query_params
    assert any(m.value == "# Data health" for m in app.markdown)
    assert data.version() == version  # the data itself is never touched


def test_after_reset_the_link_does_not_bring_the_scenario_or_tour_back(app):
    app.query_params["tour"] = "1"
    app.run()
    assert app.session_state["tour"] == 1
    next(b for b in app.button if b.key == "demo_reset").click().run()
    app.run()
    assert "tour" not in app.session_state
