"""Share the view (docs/POLISH.md 5.5): the link carries the page, the filters and the scenario."""

import pytest
from streamlit.testing.v1 import AppTest

from data import gen
from tests.conftest import DATES
from ui import share

PAGES = {"supply-risk", "analyst", "spend", "suppliers"}


@pytest.mark.parametrize(
    ("address", "page", "params", "expected"),
    [
        ("http://localhost:8501/", "", {}, "http://localhost:8501/"),
        ("http://localhost:8501/supply-risk", "spend", {"category": ["SENS"], "period": ["6"]},
         "http://localhost:8501/spend?category=SENS&period=6"),
        ("https://demo.example.app/analyst", "supply-risk", {"vendor": ["100633", "100932"]},
         "https://demo.example.app/supply-risk?vendor=100633&vendor=100932"),
        ("https://host.example/yupana/suppliers", "", {}, "https://host.example/yupana/"),
        ("http://localhost:8501/supply-risk", "supply-risk",
         {"scenario": ["d100633.10"], "tour": ["1"]},
         "http://localhost:8501/supply-risk?scenario=d100633.10"),
    ],
)  # fmt: skip
def test_the_link_names_this_page_with_its_filters(address, page, params, expected):
    assert share.link(address, page, params, PAGES) == expected


@pytest.fixture(scope="module")
def app_data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("app")
    gen.write(DATES[0], folder)
    return folder


def test_the_share_popover_shows_the_link_with_the_filters(app_data, monkeypatch):
    monkeypatch.setattr(gen, "RAW_DIR", app_data)
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    app.switch_page("views/supply_risk.py").run()
    app.multiselect(key="category").set_value(["SENS"]).run()
    assert not app.exception
    bound = app.query_params["category"]  # Streamlit writes the option's label
    assert bound
    shown = [c.value.rstrip() for c in app.code if c.value.startswith("/supply-risk")]
    assert shown == [f"/supply-risk?category={bound}"]
