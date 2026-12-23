"""Write the workbook to Google Sheets: uv run python -m sheets.export

The first run builds every tab, the formulas, pivot tables, dropdowns and formatting. Later runs
refresh it: they rewrite the data tabs and the engine values of the Check tab, and keep what people
typed in Owner, Status and Notes by matching each row on its record key. Formulas, pivot tables and
comments stay. Values go in with USER_ENTERED, so Sheets reads "=..." as a formula.

`client` is anything with gspread's methods (create, open_by_key); tests pass a fake one.
"""

import argparse
from datetime import datetime

import pandas as pd

from engine import db
from sheets import workbook as wb
from sheets.client import connect, settings
from sheets.workbook import Tab

INPUT = "USER_ENTERED"
DATA_TABS = ["Suppliers", "Raw_PO_Lines", "Raw_Receipts", "Raw_Inspections"]
ORDER = ["README", "Scorecard", "Open_PO_Exceptions", "Data_Health", "Spend_by_Buyer",
         "Spend_by_Category", "Suppliers", "Raw_PO_Lines", "Raw_Receipts", "Raw_Inspections",
         "Check"]  # fmt: skip
RED, AMBER, GREEN = "#BB0000", "#E9730C", "#107E3E"
INDIGO, NIGHT, GOLD, WHITE = "#2A2470", "#17153A", "#F5B700", "#FFFFFF"  # docs/BRAND.md
HEADER_ROW = {"Check": 2}  # the row index of each tab's column headers, when it is not the first
# What each tab holds, one line each, for the "Workbook ready" dialog in the app.
TAB_NOTES = {
    "README": "How to use this workbook",
    "Scorecard": "XLOOKUP, SUMIFS and COUNTIFS per supplier",
    "Open_PO_Exceptions": "FILTER, updates live",
    "Data_Health": "Owner and status dropdowns",
    "Spend_by_Buyer": "Pivot table",
    "Spend_by_Category": "Pivot table",
    "Suppliers": "Supplier master from the app",
    "Raw_PO_Lines": "Purchase order lines from the app",
    "Raw_Receipts": "Goods receipts from the app",
    "Raw_Inspections": "Quality inspections from the app",
    "Check": "Compares every total with the app",
}
FORMATS = {
    "money": ("CURRENCY", "$#,##0"),
    "price": ("CURRENCY", "$#,##0.0000"),
    "date": ("DATE", "mmm d, yyyy"),
    "percent": ("PERCENT", "0.0%"),
    "ppm": ("NUMBER", "#,##0"),
}


def open_workbook(client, spreadsheet_id: str = "", share_with: str = ""):
    """The workbook with this id, or a new one shared with `share_with` as editor."""
    if spreadsheet_id:
        return client.open_by_key(spreadsheet_id)
    book = client.create(wb.TITLE)
    if share_with:
        book.share(share_with, perm_type="user", role="writer", notify=False)
    return book


class Tabs:
    """The workbook's tabs, read once: gspread asks Google every time worksheets() is called, and
    Google allows 60 requests a minute."""

    def __init__(self, book):
        self.book = book
        self.by_title = {ws.title: ws for ws in book.worksheets()}
        self.created: set[str] = set()  # new and empty, so nothing to clear

    def get(self, title: str):
        return self.by_title.get(title)

    def sheet(self, title: str, rows: int, cols: int):
        """The tab, large enough for the rows. Made when missing; never made smaller."""
        ws = self.by_title.get(title)
        if ws is None:
            ws = self.book.add_worksheet(title=title, rows=max(rows, 2), cols=max(cols, 1))
            self.by_title[title] = ws
            self.created.add(title)
        elif rows > ws.row_count or cols > ws.col_count:
            ws.resize(rows=max(rows, ws.row_count), cols=max(cols, ws.col_count))
        return ws

    def write(self, tab: Tab):
        """Replace a tab's values with `tab.rows`. Notes and comments stay."""
        width = max(len(row) for row in tab.rows)
        rows = [row + [""] * (width - len(row)) for row in tab.rows]
        ws = self.sheet(tab.title, len(rows), width)
        if tab.title not in self.created:
            ws.batch_clear(["A:ZZ"])
        ws.update(rows, "A1", value_input_option=INPUT)
        return ws

    def people(self, title: str) -> dict[str, list]:
        """Owner, Status and Notes typed in a tab, by the record key in column A."""
        ws = self.by_title.get(title)
        rows = ws.get_all_values() if ws else []
        if not rows or not all(name in rows[0] for name in wb.PEOPLE):
            return {}
        where = [rows[0].index(name) for name in wb.PEOPLE]
        kept = {}
        for row in rows[1:]:
            row = row + [""] * (len(rows[0]) - len(row))
            if row[0]:
                kept[row[0].lstrip("'")] = [row[i] for i in where]
        return kept

    def scorecard_vendors(self) -> list[str]:
        ws = self.by_title.get("Scorecard")
        return [v.lstrip("'") for v in ws.col_values(1)[2:] if v] if ws else []


def export(
    con,
    client,
    spreadsheet_id: str = "",
    share_with: str = "",
    now: datetime | None = None,
    typed: dict[str, list[str]] | None = None,
):
    """Build or refresh the workbook. Returns it. `typed` is Owner, Status and Notes set in the
    app, by PO line key: its Status replaces the tracker's, its Owner and Notes when not empty."""
    book = open_workbook(client, spreadsheet_id, share_with)
    tabs = Tabs(book)
    fresh = tabs.get("Check") is None
    tracker = tabs.people("Open_PO_Exceptions")
    for key, (owner, status, notes) in (typed or {}).items():
        # The app sets Status. Owner and Notes it leaves empty keep what people typed in the Sheet.
        kept = tracker.get(key, ["", wb.TRACKER_STATUSES[0], ""])
        tracker[key] = [owner or kept[0], status, notes or kept[2]]
    built = wb.build(con, now or datetime.now(), tabs.people("Data_Health"), tracker)
    ids = built.ids
    # Data first: the formula tabs refer to it.
    for title in ("README", "Suppliers", "Raw_PO_Lines", "Raw_Receipts", "Raw_Inspections",
                  "Data_Health"):  # fmt: skip
        tabs.write(built.tabs[title])
    if fresh or tabs.scorecard_vendors() != ids:
        tabs.write(built.tabs["Scorecard"])
    tabs.write(built.tabs["Check"])
    tabs.write(built.tabs["Open_PO_Exceptions"])
    for title in ("Spend_by_Buyer", "Spend_by_Category"):
        tabs.sheet(title, 30, 4)
    if fresh:
        _drop_default(tabs)

    sheet_ids = {title: ws.id for title, ws in tabs.by_title.items()}
    requests = _validation(sheet_ids) + _readme_values(sheet_ids["README"])  # refreshes too
    if fresh:
        requests += _pivots(sheet_ids) + _formatting(sheet_ids, len(ids)) + _order(sheet_ids)
    book.batch_update({"requests": requests})
    return book


def _drop_default(tabs: Tabs) -> None:
    """A new spreadsheet comes with an empty Sheet1."""
    for title, ws in list(tabs.by_title.items()):
        if title not in ORDER and not any(ws.get_all_values()):
            tabs.book.del_worksheet(ws)
            del tabs.by_title[title]


# -------------------------------------------------------------------- requests


def _range(sheet: int, first_row: int, column: int, last_column: int | None = None) -> dict:
    """Rows from first_row (0 based) to the end, one or more columns."""
    return {
        "sheetId": sheet,
        "startRowIndex": first_row,
        "startColumnIndex": column,
        "endColumnIndex": (last_column if last_column is not None else column) + 1,
    }


def _validation(ids: dict[str, int]) -> list[dict]:
    """Status dropdowns. Set on every run, since a refresh can add rows."""
    status = len(wb.EXCEPTION_HEADERS) + wb.PEOPLE.index("Status")
    lists = [
        ("Data_Health", [c.name for c in wb.FIX_COLUMNS].index("Status"), wb.FIX_STATUSES),
        ("Open_PO_Exceptions", status, wb.TRACKER_STATUSES),
    ]
    return [
        {
            "setDataValidation": {
                "range": _range(ids[title], 1, column),
                "rule": {
                    "condition": {
                        "type": "ONE_OF_LIST",
                        "values": [{"userEnteredValue": v} for v in values],
                    },
                    "strict": True,
                    "showCustomUi": True,
                },
            }
        }
        for title, column, values in lists
    ]


def _pivots(ids: dict[str, int]) -> list[dict]:
    """Real pivot tables over Raw_PO_Lines, last 12 months, largest first."""
    names = [c.name for c in wb.PO_COLUMNS]
    requests = []
    for title, group in (("Spend_by_Buyer", "buyer_name"), ("Spend_by_Category", "category_name")):
        pivot = {
            "source": {
                "sheetId": ids["Raw_PO_Lines"],
                "startRowIndex": 0,
                "startColumnIndex": 0,
                "endColumnIndex": len(names),
            },
            "rows": [
                {
                    "sourceColumnOffset": names.index(group),
                    "showTotals": True,
                    "sortOrder": "DESCENDING",
                    "valueBucket": {"valuesIndex": 0},
                }
            ],
            "values": [
                {
                    "summarizeFunction": "SUM",
                    "sourceColumnOffset": names.index("spend"),
                    "name": "Spend, 12 months",
                },
                {
                    "summarizeFunction": "COUNTA",
                    "sourceColumnOffset": names.index("key"),
                    "name": "PO lines",
                },
            ],
            "filterSpecs": [
                {
                    "columnOffsetIndex": names.index("last_12_months"),
                    "filterCriteria": {"visibleValues": ["TRUE"]},
                }
            ],
            "valueLayout": "HORIZONTAL",
        }
        requests.append(
            {
                "updateCells": {
                    "rows": [{"values": [{"pivotTable": pivot}]}],
                    "start": {"sheetId": ids[title], "rowIndex": 0, "columnIndex": 0},
                    "fields": "pivotTable",
                }
            }
        )
        requests.append(_number(ids[title], 1, 1, "money"))
    return requests


def _number(sheet: int, first_row: int, column: int, kind: str) -> dict:
    kind_, pattern = FORMATS[kind]
    return {
        "repeatCell": {
            "range": _range(sheet, first_row, column),
            "cell": {"userEnteredFormat": {"numberFormat": {"type": kind_, "pattern": pattern}}},
            "fields": "userEnteredFormat.numberFormat",
        }
    }


def _color(hex_: str) -> dict:
    return {
        key: int(hex_[i : i + 2], 16) / 255 for key, i in (("red", 1), ("green", 3), ("blue", 5))
    }


def _rule(sheet: int, first_row: int, column: int, formula: str, text: str, fill: str) -> dict:
    return {
        "addConditionalFormatRule": {
            "index": 0,
            "rule": {
                "ranges": [_range(sheet, first_row, column)],
                "booleanRule": {
                    "condition": {
                        "type": "CUSTOM_FORMULA",
                        "values": [{"userEnteredValue": formula}],
                    },
                    "format": {
                        "textFormat": {"foregroundColor": _color(text), "bold": True},
                        "backgroundColor": _color(fill),
                    },
                },
            },
        }
    }


def _formatting(ids: dict[str, int], vendors: int) -> list[dict]:
    requests = []
    frozen = {"Scorecard": 2, "Check": 3}
    for title in ORDER:
        if title.startswith("Spend_by"):
            continue
        requests.append(
            {
                "updateSheetProperties": {
                    "properties": {
                        "sheetId": ids[title],
                        "gridProperties": {"frozenRowCount": frozen.get(title, 1)},
                    },
                    "fields": "gridProperties.frozenRowCount",
                }
            }
        )
        header = HEADER_ROW.get(title, 0)
        requests.append(
            {
                "repeatCell": {
                    "range": {
                        "sheetId": ids[title], "startRowIndex": header, "endRowIndex": header + 1
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "backgroundColor": _color(INDIGO),
                            "textFormat": {
                                "bold": True, "fontFamily": "Inter",
                                "foregroundColor": _color(WHITE),
                            },
                        }
                    },
                    "fields": "userEnteredFormat(backgroundColor,textFormat)",
                }
            }
        )  # fmt: skip
    tables = {
        "Suppliers": wb.SUPPLIER_COLUMNS,
        "Raw_PO_Lines": wb.PO_COLUMNS,
        "Raw_Receipts": wb.RECEIPT_COLUMNS,
        "Raw_Inspections": wb.INSPECTION_COLUMNS,
        "Data_Health": wb.FIX_COLUMNS,
    }
    for title, columns in tables.items():
        for index, column in enumerate(columns):
            if column.kind in FORMATS:
                requests.append(_number(ids[title], 1, index, column.kind))
    card = ids["Scorecard"]
    requests += [
        _number(card, 1, 4, "money"),
        _number(card, 1, 5, "percent"),
        _number(card, 1, 6, "ppm"),
        _number(ids["Open_PO_Exceptions"], 1, wb.EXCEPTION_SOURCE.index("EINDT"), "date"),
        _rule(card, 2, 5, "=AND(ISNUMBER(F3),F3<0.9)", RED, "#F8D7D7"),
        _rule(card, 2, 6, "=AND(ISNUMBER(G3),G3>$G$2)", AMBER, "#FCE5CD"),
        _rule(card, 2, 3, '=OR(D3="none",D3="expiring")', AMBER, "#FCE5CD"),
        _rule(ids["Check"], 3, 3, "=D4=FALSE", RED, "#F8D7D7"),
        _rule(ids["Check"], 3, 3, "=D4=TRUE", GREEN, "#DFF0E3"),
        _rule(ids["Check"], 0, 1, "=B1=FALSE", RED, "#F8D7D7"),
        _rule(ids["Check"], 0, 1, "=B1=TRUE", GREEN, "#DFF0E3"),
        # Gold means checked (BRAND.md): only when every total matches the app.
        _rule(ids["Check"], 0, 2, '=C1="Verified"', NIGHT, GOLD),
    ]
    for title in ORDER:
        requests.append(
            {
                "autoResizeDimensions": {
                    "dimensions": {"sheetId": ids[title], "dimension": "COLUMNS",
                                   "startIndex": 0, "endIndex": 12}
                }
            }
        )  # fmt: skip
    return requests


def _readme_values(sheet: int) -> list[dict]:
    """README's data date, refresh time and health score (B3:B5) sit left, and the score reads as
    a percent. Column B is as wide as its longest line, so a date or a number aligned right sat
    past the window's right edge, and the three cells looked empty."""

    def cells(first: int, last: int) -> dict:
        return {"sheetId": sheet, "startRowIndex": first, "endRowIndex": last + 1,
                "startColumnIndex": 1, "endColumnIndex": 2}  # fmt: skip

    kind, pattern = FORMATS["percent"]
    return [
        {
            "repeatCell": {
                "range": cells(2, 4),
                "cell": {"userEnteredFormat": {"horizontalAlignment": "LEFT"}},
                "fields": "userEnteredFormat.horizontalAlignment",
            }
        },
        {
            "repeatCell": {
                "range": cells(4, 4),
                "cell": {"userEnteredFormat": {"numberFormat": {"type": kind, "pattern": pattern}}},
                "fields": "userEnteredFormat.numberFormat",
            }
        },
    ]


def _order(ids: dict[str, int]) -> list[dict]:
    return [
        {
            "updateSheetProperties": {
                "properties": {"sheetId": ids[title], "index": index},
                "fields": "index",
            }
        }
        for index, title in enumerate(ORDER)
    ]


# -------------------------------------------------------------------- one table from the app


def send_table(
    client, title: str, frame: pd.DataFrame, note: str = "", spreadsheet_id: str = "",
    share_with: str = "",
):  # fmt: skip
    """A table exactly as the app shows it, in a tab of its own that each send replaces."""
    book = open_workbook(client, spreadsheet_id, share_with)
    rows = [[note]] if note else []
    rows += [list(frame.columns)]
    rows += [[wb.cell(v, "text") if isinstance(v, str) else wb.cell(v, "number")
              for v in row] for row in frame.itertuples(index=False)]  # fmt: skip
    name = ("Table " + title)[:90]
    Tabs(book).write(Tab(name, rows))
    return book


SCENARIO = "Scenario"


def scenario_rows(orders: pd.DataFrame, levers: str, cost: float) -> list[list]:
    """The Scenario tab: the levers, totals as live formulas over the order rows, then the rows.

    `orders` is engine/scenario.py's comparison: one row per order at risk before or after.
    """
    first, last = 8, 7 + max(len(orders), 1)
    before, after = f"E{first}:E{last}", f"G{first}:G{last}"
    rows = [
        [f"Scenario: {levers}"],
        ["Same engine as the Supply risk page. The data is never edited."],
        ["", "Baseline", "Scenario"],
        ["Orders at risk", f'=COUNTIFS({before},"Yes")', f'=COUNTIFS({after},"Yes")'],
        ["Value at risk", f"=SUM(D{first}:D{last})", f"=SUM(F{first}:F{last})"],
        ["Expedite cost", 0, wb.cell(cost, "money")],
        ["Order", "Product", "Starts", "Value at risk before", "At risk before",
         "Value at risk after", "At risk after", "Change"],
    ]  # fmt: skip
    for order in orders.itertuples(index=False):
        rows.append(
            [
                wb.cell(order.AUFNR, "id"), order.product, wb.cell(order.GSTRP, "date"),
                wb.cell(order.before, "money"), "Yes" if order.at_risk_before else "No",
                wb.cell(order.after, "money"), "Yes" if order.at_risk_after else "No", order.change,
            ]
        )  # fmt: skip
    return rows


def send_scenario(
    client, orders: pd.DataFrame, levers: str, cost: float, spreadsheet_id: str = "",
    share_with: str = "",
):  # fmt: skip
    """The what-if scenario in its own Scenario tab, which each send replaces."""
    book = open_workbook(client, spreadsheet_id, share_with)
    Tabs(book).write(Tab(SCENARIO, scenario_rows(orders, levers, cost)))
    return book


def main() -> None:
    parser = argparse.ArgumentParser(description="Build or refresh the Google Sheets workbook.")
    parser.parse_args()
    found = settings()
    book = export(db.connect(), connect(), found.spreadsheet_id, found.share_email)
    print(f"Workbook ready: {book.url}")
    if not found.spreadsheet_id:
        print(f"Set SHEETS_SPREADSHEET_ID={book.id} so the next run refreshes this workbook.")
    print("Check it with: uv run python -m sheets.verify")


if __name__ == "__main__":
    main()
