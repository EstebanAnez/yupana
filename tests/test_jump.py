"""Jump to anything (docs/POLISH.md 5.2): orders, PO lines and suppliers, each opening its drawer."""

import pytest
from streamlit.testing.v1 import AppTest

from data import gen
from tests.conftest import DATES
from ui import jump, queries, text
from ui.queries import Filters


@pytest.fixture(scope="module")
def con(one_world):
    return one_world.con


@pytest.fixture(scope="module")
def found(con):
    return queries.jump(con)


def test_it_finds_every_order_of_the_horizon_with_its_status(con, found):
    summary = queries.supply_risk(con, Filters())
    orders = found[found["group"] == "Order"]
    assert len(orders) == summary["orders_in_horizon"]
    at_risk = set(orders.loc[orders["status"] == text.AT_RISK, "id"])
    assert at_risk == set(summary["orders"]["AUFNR"].astype(str))


def test_it_finds_open_po_lines_and_opens_their_suppliers_lines(found):
    pos = found[found["group"] == "PO"]
    assert len(pos) and (pos["status"] == "Open").all()
    assert all(t[0] == "supplier" and t[2] == "PO lines" for t in pos["target"])


def test_suppliers_carry_the_status_of_supply_risk(found):
    vendors = found[found["group"] == "Supplier"].set_index("id")
    assert vendors.loc["Orisento Sensing Co., Ltd.", "status"] == text.REASONS["late_supplier"]
    assert (
        vendors.loc["Arneses Punta Brava S.A. de C.V.", "status"] == text.REASONS["quality_drift"]
    )


def test_labels_are_unique_so_each_opens_one_record(found):
    labels = [jump.label(row) for row in found.itertuples()]
    assert len(labels) == len(set(labels))


@pytest.fixture(scope="module")
def app_data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("app")
    gen.write(DATES[0], folder)
    return folder


@pytest.fixture
def app(app_data, monkeypatch):
    monkeypatch.setattr(gen, "RAW_DIR", app_data)
    return AppTest.from_file("../app.py", default_timeout=60)


@pytest.mark.parametrize("group", ["Order", "PO", "Supplier"])
def test_choosing_one_opens_its_drawer_and_clears_the_search(app, found, group):
    app.run()
    row = next(found[found["group"] == group].itertuples())
    app.selectbox(key=jump.KEY).select(jump.label(row)).run()
    assert not app.exception
    assert app.selectbox(key=jump.KEY).value is None
    shown = " ".join(m.value for m in app.markdown)
    shown += " ".join(str(h.proto.body) for h in app.get("html"))
    shown += " ".join(t.label for t in app.tabs)
    assert (row.id if group != "PO" else "PO lines") in shown
