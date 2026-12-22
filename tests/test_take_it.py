"""Status, Owner and Note in the order drawer (docs/POLISH.md 5.3), synced to the workbook."""

import io

import openpyxl
import pytest
from streamlit.testing.v1 import AppTest

from data import gen
from sheets import client as sheets_client
from sheets import workbook as wb
from sheets import xlsx
from tests.conftest import DATES
from ui import queries
from ui.queries import Filters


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


def first_orders(con, n: int = 2) -> list[str]:
    return list(queries.supply_risk(con, Filters())["orders"]["AUFNR"].astype(str))[:n]


def lines_of(con, aufnr: str) -> list[str]:
    incoming = queries.order_detail(con, aufnr)["incoming"]
    return [f"{n}/{i}" for n, i in zip(incoming["EBELN"], incoming["EBELP"], strict=True)]


def open_order(app, aufnr: str):
    app.run()
    app.switch_page("views/supply_risk.py").run()
    app.session_state["drawer"] = ("order", aufnr)
    app.run()
    assert not app.exception
    return app


def take(app, aufnr: str, status: str, owner: str, note: str):
    app.button_group(key=f"take_status_{aufnr}").set_value(status).run()
    app.selectbox(key=f"take_owner_{aufnr}").select(owner).run()
    app.text_input(key=f"take_note_{aufnr}").input(note).run()
    assert not app.exception


def test_the_drawer_keeps_status_owner_and_note(app, con):
    aufnr = first_orders(con, 1)[0]
    owner = sorted(queries.options(con)["buyer"].values())[0]
    open_order(app, aufnr)
    take(app, aufnr, "In progress", owner, "Asked for a split shipment")
    kept = app.session_state["tracker"][aufnr]
    assert kept == {"Status": "In progress", "Owner": owner, "Notes": "Asked for a split shipment"}
    assert app.session_state["order_lines"][aufnr] == lines_of(con, aufnr)
    # Opened again, the drawer shows what was kept.
    app.session_state["drawer"] = ("order", aufnr)
    app.run()
    assert app.text_input(key=f"take_note_{aufnr}").value == "Asked for a split shipment"


def tracker_rows(book, con) -> dict[str, list[str]]:
    keys = list(wb.exceptions(wb.po_lines(con))["key"])
    rows = book.worksheet("Open_PO_Exceptions").get_all_values()
    start = len(wb.EXCEPTION_HEADERS)
    return {key: rows[i + 1][start : start + 3] for i, key in enumerate(keys) if i + 1 < len(rows)}


def test_send_to_sheets_writes_them_beside_the_orders_po_lines(app, con, monkeypatch):
    from tests.fake_sheets import FakeClient

    fake = FakeClient()
    book = fake.create("Yupana")
    monkeypatch.setattr(sheets_client, "connect", lambda: fake)
    monkeypatch.setattr(sheets_client, "settings", lambda: sheets_client.Settings(book.id, ""))
    first, second = first_orders(con)
    owner = sorted(queries.options(con)["buyer"].values())[0]
    open_order(app, first)
    take(app, first, "In progress", owner, "Split shipment")
    app.session_state["drawer"] = ("order", second)
    app.run()
    take(app, second, "Done", "", "Moved to week 2")
    next(b for b in app.button if b.key == "send_workbook").click().run()
    assert not app.exception
    rows = tracker_rows(book, con)
    shared = set(lines_of(con, first)) & set(lines_of(con, second)) & set(rows)
    only_first = (set(lines_of(con, first)) - set(lines_of(con, second))) & set(rows)
    assert shared or only_first
    for key in shared:  # the order changed last sets Owner and Status; notes are joined
        assert rows[key] == [
            "",
            "Done",
            f"Order {first}: Split shipment; Order {second}: Moved to week 2",
        ]
    for key in only_first:
        assert rows[key] == [owner, "In progress", f"Order {first}: Split shipment"]
    untouched = set(rows) - set(lines_of(con, first)) - set(lines_of(con, second))
    assert all(rows[key] == ["", "Open", ""] for key in untouched)


def test_the_xlsx_carries_the_same_values(con):
    aufnr = first_orders(con, 1)[0]
    keys = [k for k in lines_of(con, aufnr) if k in set(wb.exceptions(wb.po_lines(con))["key"])]
    assert keys
    typed = {k: ["Owner A", "In progress", f"Order {aufnr}: note"] for k in keys}
    sheet = openpyxl.load_workbook(io.BytesIO(xlsx.write(con, typed=typed)))["Open_PO_Exceptions"]
    start = len(wb.EXCEPTION_HEADERS)
    found = {row[0]: list(row[start : start + 3]) for row in sheet.iter_rows(2, values_only=True)}
    for key in keys:
        assert found[key] == typed[key]
