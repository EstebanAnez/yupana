"""The .xlsx download: the same builder as Google Sheets, formulas where Excel has them."""

import io
import re
from datetime import date, datetime

import pytest
from openpyxl import load_workbook

from sheets import export, verify, xlsx
from tests.fake_sheets import FakeSpreadsheet

pytestmark = pytest.mark.xdist_group("one_world")
LOOKS_TYPED = re.compile(r"^(-?\d[\d.,]*|\d{4}-\d{2}-\d{2}|TRUE|FALSE)$", re.IGNORECASE)


@pytest.fixture(scope="module")
def excel(one_world):
    return load_workbook(io.BytesIO(xlsx.write(one_world.con, datetime(2026, 12, 20, 9, 0))))


def as_sheets(excel) -> FakeSpreadsheet:
    """The file's cells, entered into the fake Google Sheets, which evaluates the formulas."""
    book = FakeSpreadsheet("x", "xlsx")
    for sheet in excel.worksheets:
        rows = []
        for row in sheet.iter_rows(values_only=True):
            cells = []
            for item in row:
                if isinstance(item, str) and item.startswith("="):
                    item = item.replace("_xlfn.", "")
                elif isinstance(item, str) and LOOKS_TYPED.match(item):
                    item = f"'{item}"  # text in Excel stays text
                elif isinstance(item, (datetime, date)):
                    item = item.strftime("%Y-%m-%d")
                cells.append("" if item is None else item)
            rows.append(cells)
        book.add_worksheet(sheet.title, len(rows), max(len(r) for r in rows)).update(
            rows, "A1", value_input_option="USER_ENTERED"
        )
    return book


def test_every_tab_in_the_same_order_as_google_sheets(excel):
    assert excel.sheetnames == export.ORDER


def test_the_check_tab_still_matches_the_engine(excel):
    book = as_sheets(excel)
    rows = book.worksheet("Check").get_all_values()
    assert rows[0][2] == "Verified" and verify.verify(book) == []
    matching, total = verify.tally(book)
    assert matching == total > 100


def test_scorecard_and_check_keep_their_formulas(excel):
    scorecard, check = excel["Scorecard"], excel["Check"]
    assert scorecard["B3"].value.startswith("=_xlfn.XLOOKUP(")
    assert scorecard["E3"].value.startswith("=SUMIFS(Raw_PO_Lines!")
    assert check["B1"].value.startswith("=AND(") and check["C1"].value.startswith("=IF(")
    gold = check.conditional_formatting
    assert any("Verified" in str(rule.formula) for cf in gold for rule in cf.rules)


def test_pivots_become_live_sums_that_add_up_to_the_scorecard(excel):
    book = as_sheets(excel)
    buyers = book.worksheet("Spend_by_Buyer").get_all_values()
    assert excel["Spend_by_Buyer"]["B2"].value.startswith("=SUMIFS(")
    assert buyers[-1][0] == "Grand total"
    total = float(book.worksheet("Scorecard").get_all_values()[1][4])
    assert float(buyers[-1][1]) == pytest.approx(total, abs=1)
    spends = [float(row[1]) for row in buyers[1:-1]]
    assert spends == sorted(spends, reverse=True)


def test_ids_stay_text_and_headers_are_indigo(excel):
    assert isinstance(excel["Raw_PO_Lines"]["A2"].value, str)
    header = excel["Raw_PO_Lines"]["A1"]
    assert header.fill.fgColor.rgb.endswith(export.INDIGO[1:]) and header.font.color.rgb.endswith(
        "FFFFFF"
    )
    assert excel["Check"]["A3"].fill.fgColor.rgb.endswith(export.INDIGO[1:])


def test_open_exceptions_hold_the_filtered_rows_as_values(excel, one_world):
    from sheets import workbook as wb

    tracked = wb.exceptions(wb.po_lines(one_world.con))
    rows = list(excel["Open_PO_Exceptions"].iter_rows(min_row=2, values_only=True))
    assert len(rows) == len(tracked) and [r[0] for r in rows] == tracked["key"].tolist()
    assert all(not str(cell).startswith("=") for row in rows for cell in row if cell)
