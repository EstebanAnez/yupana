"""The Google Sheets workbook (SPEC 4a) on a fake client: no network, real formulas evaluated."""

import pandas as pd
import pytest

from sheets import client as sheets_client
from sheets import export, verify
from sheets import workbook as wb
from tests.fake_sheets import Evaluator, FakeClient, FakeSpreadsheet, SheetError, parse_input

pytestmark = pytest.mark.xdist_group("one_world")


@pytest.fixture(scope="module")
def built(one_world):
    fake = FakeClient()
    book = export.export(one_world.con, fake, share_with="analyst@example.com")
    return fake, book


def tab(book, title: str):
    return book.worksheet(title)


def evaluate(book, formula: str):
    return Evaluator(book).formula(formula.lstrip("="), "README")


# -------------------------------------------------------------------- the evaluator itself


def test_the_fake_evaluates_like_sheets():
    book = FakeSpreadsheet("k", "t")
    ws = book.worksheet("Sheet1")
    ws.update(
        [["'100215", 5, True, "2026-12-20"], ["'100216", 7, False, ""], ["'100215", 1, True, ""]],
        "A1",
        value_input_option="USER_ENTERED",
    )
    assert evaluate(book, '=SUMIFS(Sheet1!B:B,Sheet1!A:A,"100215",Sheet1!C:C,TRUE)') == 6
    assert evaluate(book, "=COUNTIFS(Sheet1!C:C,TRUE)") == 2
    assert evaluate(book, '=XLOOKUP("100216",Sheet1!A:A,Sheet1!B:B)') == 7
    assert evaluate(book, '=IFERROR(XLOOKUP("9",Sheet1!A:A,Sheet1!B:B),"none")') == "none"
    assert evaluate(book, "=IFERROR(1/0,-1)") == -1
    assert parse_input("2026-12-20") == 46376.0 and parse_input("'100215") == "100215"
    with pytest.raises(SheetError):
        evaluate(book, '=XLOOKUP("9",Sheet1!A:A,Sheet1!B:B)')


# -------------------------------------------------------------------- building


def test_a_new_workbook_has_every_tab_in_order_and_is_shared(built):
    fake, book = built
    assert [ws.title for ws in book.worksheets()] == export.ORDER
    order = [r["updateSheetProperties"]["properties"] for r in book.requests
             if "index" in r.get("updateSheetProperties", {}).get("properties", {})]  # fmt: skip
    assert [o["index"] for o in order] == list(range(len(export.ORDER)))
    assert book.shared == [("analyst@example.com", "user", "writer")]


def test_building_stays_well_inside_the_quota_of_60_requests_a_minute(built):
    _, book = built
    assert book.calls < 45


def test_raw_tabs_have_plain_headers_with_the_sap_field(built, one_world):
    _, book = built
    header = tab(book, "Raw_PO_Lines").get_all_values()[0]
    assert "PO number [EBELN]" in header and "Supplier [LIFNR]" in header
    lines = one_world.con.execute("SELECT count(*) FROM po_lines").fetchall()[0][0]
    assert len(tab(book, "Raw_PO_Lines").get_all_values()) == lines + 1


def test_scorecard_numbers_are_live_formulas(built):
    _, book = built
    cells = tab(book, "Scorecard").cells
    vendor_row = [cells[(2, c)] for c in range(8)]
    assert isinstance(vendor_row[0], str), "the supplier number is the only typed value"
    formulas = [raw[1] for raw in vendor_row[1:]]
    assert all(raw[0] == "formula" for raw in vendor_row[1:])
    assert formulas[0].startswith("XLOOKUP(") and "Suppliers!" in formulas[0]
    assert formulas[3].startswith("SUMIFS(Raw_PO_Lines!")
    assert "COUNTIFS(Raw_Receipts!" in formulas[4]
    assert "SUMIFS(Raw_Inspections!" in formulas[5]


def test_the_check_tab_matches_the_engine(built, one_world):
    _, book = built
    rows = tab(book, "Check").get_all_values()
    vendors = one_world.con.execute("SELECT count(*) FROM clean_vendors").fetchall()[0][0]
    assert len(rows) == verify.FIRST_ROW - 1 + 4 + 3 * vendors
    assert rows[0][1] == "TRUE"
    assert verify.verify(book) == []
    spend = float(rows[verify.FIRST_ROW - 1][1])
    assert spend == pytest.approx(float(rows[verify.FIRST_ROW - 1][2]), abs=1)


def test_verify_names_every_check_that_does_not_match(built):
    _, book = built
    rows = tab(book, "Check").get_all_values()
    broken = [list(r) for r in rows]
    broken[verify.FIRST_ROW - 1][3] = "FALSE"
    wrong = verify.problems(broken)
    assert len(wrong) == 1 and wrong[0].startswith("Spend, 12 months, all suppliers")
    assert verify.problems(rows[:2]) != []
    assert verify.verify(FakeSpreadsheet("x", "empty")) != []


def test_the_check_tab_shows_verified_in_gold_only_when_every_total_matches(built):
    _, book = built
    check = tab(book, "Check")
    rows = check.get_all_values()
    assert rows[0][2] == "Verified"
    assert verify.tally(book) == (verify.compared(rows), verify.compared(rows)) and rows[3][0]
    gold = [
        r["addConditionalFormatRule"]["rule"]
        for r in book.requests
        if "addConditionalFormatRule" in r
        and r["addConditionalFormatRule"]["rule"]["ranges"][0]["sheetId"] == check.id
        and "Verified" in str(r["addConditionalFormatRule"]["rule"])
    ]
    assert len(gold) == 1
    fill = gold[0]["booleanRule"]["format"]["backgroundColor"]
    assert fill == export._color(export.GOLD)
    assert gold[0]["ranges"][0]["startColumnIndex"] == 2  # C1, beside the AND of all matches
    engine = rows[verify.FIRST_ROW - 1][2]
    try:
        check.update([[float(engine) + 1000]], f"C{verify.FIRST_ROW}",
                     value_input_option="USER_ENTERED")  # fmt: skip
        assert check.get_all_values()[0][2] == "Needs review"
        matching, total = verify.tally(book)
        assert matching == total - 1
    finally:
        check.update([[float(engine)]], f"C{verify.FIRST_ROW}", value_input_option="USER_ENTERED")
    assert check.get_all_values()[0][2] == "Verified"


def test_header_rows_are_indigo_with_white_inter_text(built):
    _, book = built
    ids = {ws.title: ws.id for ws in book.worksheets()}
    headers = {
        r["repeatCell"]["range"]["sheetId"]: r["repeatCell"]
        for r in book.requests
        if "repeatCell" in r and "backgroundColor" in r["repeatCell"]["cell"]["userEnteredFormat"]
    }
    for title in export.ORDER:
        if title.startswith("Spend_by"):
            continue  # pivot tables style their own headers
        cell = headers[ids[title]]["cell"]["userEnteredFormat"]
        assert cell["backgroundColor"] == export._color(export.INDIGO)
        assert cell["textFormat"]["foregroundColor"] == export._color(export.WHITE)
        assert cell["textFormat"]["fontFamily"] == "Inter"
    assert headers[ids["Check"]]["range"]["startRowIndex"] == 2  # its column headers


def test_pivot_tables_sum_twelve_months_of_spend(built):
    _, book = built
    raw = tab(book, "Raw_PO_Lines").id
    names = [c.name for c in wb.PO_COLUMNS]
    pivots = {}
    for request in book.requests:
        cells = request.get("updateCells")
        if cells and cells["fields"] == "pivotTable":
            pivots[cells["start"]["sheetId"]] = cells["rows"][0]["values"][0]["pivotTable"]
    assert set(pivots) == {tab(book, "Spend_by_Buyer").id, tab(book, "Spend_by_Category").id}
    for pivot in pivots.values():
        assert pivot["source"]["sheetId"] == raw
        assert pivot["values"][0] == {"summarizeFunction": "SUM",
                                      "sourceColumnOffset": names.index("spend"),
                                      "name": "Spend, 12 months"}  # fmt: skip
        assert pivot["filterSpecs"][0]["columnOffsetIndex"] == names.index("last_12_months")


def test_scorecard_colors_follow_the_spec(built):
    _, book = built
    formulas = [
        r["addConditionalFormatRule"]["rule"]["booleanRule"]["condition"]["values"][0][
            "userEnteredValue"
        ]
        for r in book.requests
        if "addConditionalFormatRule" in r
    ]
    assert "=AND(ISNUMBER(F3),F3<0.9)" in formulas  # OTIF below 90 percent
    assert "=AND(ISNUMBER(G3),G3>$G$2)" in formulas  # PPM above the plant average in G2
    assert '=OR(D3="none",D3="expiring")' in formulas


def test_status_columns_are_dropdowns(built):
    _, book = built
    lists = {
        r["setDataValidation"]["range"]["sheetId"]: [
            v["userEnteredValue"] for v in r["setDataValidation"]["rule"]["condition"]["values"]
        ]
        for r in book.requests
        if "setDataValidation" in r
    }
    assert lists[tab(book, "Data_Health").id] == ["Open", "Fixed in SAP", "Not an error"]
    assert lists[tab(book, "Open_PO_Exceptions").id] == wb.TRACKER_STATUSES


def test_the_tracker_filter_returns_the_rows_python_expects(built, one_world):
    _, book = built
    shown = tab(book, "Open_PO_Exceptions").get_all_values()
    expected = wb.exceptions(wb.po_lines(one_world.con))
    assert len(expected) > 0
    assert [row[0] for row in shown[1:]] == expected["key"].tolist()
    assert tab(book, "Open_PO_Exceptions").cells[(1, 0)][1].startswith("IFERROR(SORT(FILTER(")


def test_data_health_lists_every_flagged_record(built, one_world):
    _, book = built
    rows = tab(book, "Data_Health").get_all_values()
    assert len(rows) - 1 == len(wb.fix_list(one_world.con))
    status = rows[0].index("Status")
    assert {row[status] for row in rows[1:]} == {"Open"}


# -------------------------------------------------------------------- refresh


def test_a_refresh_keeps_what_people_typed_and_the_formulas(one_world):
    fake = FakeClient()
    book = export.export(one_world.con, fake, share_with="analyst@example.com")
    health, tracker = tab(book, "Data_Health"), tab(book, "Open_PO_Exceptions")
    header = health.get_all_values()[0]
    first_key = health.get_all_values()[1][0]
    status, notes = header.index("Status"), header.index("Notes")
    health.update([["Fixed in SAP"]], f"{wb.letter(status)}2", value_input_option="USER_ENTERED")
    health.update([["asked the buyer"]], f"{wb.letter(notes)}2",
                  value_input_option="USER_ENTERED")  # fmt: skip
    tracked_key = tracker.get_all_values()[1][0]
    owner = len(wb.EXCEPTION_HEADERS)
    tracker.update([["Dana", "In progress", "call Friday"]], f"{wb.letter(owner)}2",
                   value_input_option="USER_ENTERED")  # fmt: skip
    scorecard_writes, pivots = tab(book, "Scorecard").writes, _pivot_count(book)

    book.calls = 0
    again = export.export(one_world.con, fake, spreadsheet_id=book.id)
    assert book.calls < 40, "Google allows 60 requests a minute"
    assert again is book and [ws.title for ws in book.worksheets()] == export.ORDER
    rows = {row[0]: row for row in tab(book, "Data_Health").get_all_values()[1:]}
    assert rows[first_key][status] == "Fixed in SAP"
    assert rows[first_key][notes] == "asked the buyer"
    tracked = {row[0]: row[owner:] for row in tab(book, "Open_PO_Exceptions").get_all_values()}
    assert tracked[tracked_key] == ["Dana", "In progress", "call Friday"]
    assert tab(book, "Scorecard").writes == scorecard_writes, "same suppliers: formulas untouched"
    assert _pivot_count(book) == pivots, "pivot tables are made once"
    assert verify.verify(book) == []


def test_the_app_status_wins_but_its_empty_owner_and_note_keep_the_sheets(one_world):
    fake = FakeClient()
    book = export.export(one_world.con, fake, share_with="analyst@example.com")
    tracker = tab(book, "Open_PO_Exceptions")
    rows = tracker.get_all_values()
    typed_key, kept_key, owner = rows[1][0], rows[2][0], len(wb.EXCEPTION_HEADERS)
    tracker.update([["Dana", "In progress", "call Friday"], ["Ines", "Open", "asked twice"]],
                   f"{wb.letter(owner)}2", value_input_option="USER_ENTERED")  # fmt: skip
    app = {typed_key: ["", "Done", ""], kept_key: ["Rafa", "In progress", "new date Jan 4"]}
    export.export(one_world.con, fake, spreadsheet_id=book.id, typed=app)
    tracked = {row[0]: row[owner : owner + 3] for row in tracker.get_all_values()}
    assert tracked[typed_key] == ["Dana", "Done", "call Friday"]
    assert tracked[kept_key] == ["Rafa", "In progress", "new date Jan 4"]


def _pivot_count(book) -> int:
    return sum("pivotTable" in r.get("updateCells", {}).get("fields", "") for r in book.requests)


def test_the_tracker_keeps_notes_with_their_line_when_the_order_changes():
    people = wb.exceptions_tab([["A", "Open", ""], ["B", "Done", "x"]])
    assert people.rows[1][len(wb.EXCEPTION_HEADERS) :] == ["A", "Open", ""]
    assert people.rows[2][len(wb.EXCEPTION_HEADERS) :] == ["B", "Done", "x"]
    assert people.rows[1][0].startswith("=IFERROR(SORT(FILTER(")


# -------------------------------------------------------------------- one table from the app


def test_a_table_from_the_app_goes_to_its_own_tab(one_world):
    fake = FakeClient()
    book = fake.create("x")
    frame = pd.DataFrame({"Supplier": ["Orisento"], "Spend": [49179244.0]})
    export.send_table(fake, "Orders at risk", frame, "Data as of Dec 20, 2026",
                      spreadsheet_id=book.id)  # fmt: skip
    assert tab(book, "Table Orders at risk").get_all_values() == [
        ["Data as of Dec 20, 2026", ""],
        ["Supplier", "Spend"],
        ["Orisento", "49179244"],
    ]


# -------------------------------------------------------------------- credentials


def _settings(monkeypatch, values: dict, table=None):
    monkeypatch.setattr(sheets_client.config, "get",
                        lambda name, default="": values.get(name, default))  # fmt: skip
    monkeypatch.setattr(sheets_client.config, "table", lambda name: table)


def test_missing_credentials_say_what_to_do(monkeypatch, tmp_path):
    _settings(monkeypatch, {"GOOGLE_SERVICE_ACCOUNT_FILE": str(tmp_path / "none.json")})
    with pytest.raises(sheets_client.NotSetUp, match="SHEETS_SETUP.md"):
        sheets_client.connect()


def test_a_key_without_a_sheet_or_an_email_says_what_is_missing(monkeypatch):
    _settings(monkeypatch, {}, table={"type": "service_account"})
    with pytest.raises(sheets_client.NotSetUp, match="SHEETS_SPREADSHEET_ID"):
        sheets_client.connect()


def test_tests_never_see_the_key_file_of_a_laptop_set_up_for_sheets():
    """With credentials/service_account.json on disk, a test still starts from no key at all."""
    assert "no service account key" in sheets_client.missing()


def test_no_setting_from_env_reaches_a_test():
    """.env must not leak into the environment through a fixture that reads a setting."""
    import os

    from tests.conftest import SETTINGS

    names = {"SHEETS_SPREADSHEET_ID", "OPENAI_API_KEY", "GOOGLE_SERVICE_ACCOUNT_FILE"}
    assert names <= set(SETTINGS)
    assert not [name for name in SETTINGS if name in os.environ]


def _readme_formats(requests: list[dict], readme: int) -> list[dict]:
    return [
        r["repeatCell"] for r in requests
        if "repeatCell" in r and r["repeatCell"]["range"]["sheetId"] == readme
        and r["repeatCell"]["range"].get("startColumnIndex") == 1
    ]  # fmt: skip


def test_readmes_date_refresh_and_score_sit_left_where_they_can_be_seen(one_world):
    """Column B is as wide as README's longest line, so a date or number aligned right sat past
    the window's edge on the real Sheet, and the three cells looked empty. A refresh sets them too,
    and the score reads as a percent."""
    fake = FakeClient()
    book = export.export(one_world.con, fake, share_with="analyst@example.com")
    readme = tab(book, "README")
    assert [row[0] for row in readme.get_all_values()[2:5]] == [
        "Data as of", "Refreshed", "Data health score",
    ]  # fmt: skip
    for requests in (list(book.requests), None):
        if requests is None:  # the same requests again on a refresh
            book.requests.clear()
            export.export(one_world.con, fake, spreadsheet_id=book.id)
            requests = book.requests
        formats = _readme_formats(requests, readme.id)
        left = next(f for f in formats if "horizontalAlignment" in f["fields"])
        assert left["range"]["startRowIndex"] == 2 and left["range"]["endRowIndex"] == 5
        assert left["cell"]["userEnteredFormat"]["horizontalAlignment"] == "LEFT"
        score = next(f for f in formats if "numberFormat" in f["fields"])
        assert (score["range"]["startRowIndex"], score["range"]["endRowIndex"]) == (4, 5)
        assert score["cell"]["userEnteredFormat"]["numberFormat"]["type"] == "PERCENT"
