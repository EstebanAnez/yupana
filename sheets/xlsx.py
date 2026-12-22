"""The workbook as an .xlsx file, from the same builder as Google Sheets (sheets/workbook.py).

Formulas stay formulas where Excel has the same function: XLOOKUP, SUMIFS, COUNTIFS, IFERROR, AND,
IF. Excel needs its newer functions written with their "_xlfn." prefix. Two things become something
Excel can open:

- Spend_by_Buyer and Spend_by_Category are pivot tables in Google Sheets. Here each row is a SUMIFS
  and a COUNTIFS over Raw_PO_Lines, so they stay live.
- Open_PO_Exceptions is a FILTER over an array of ranges in Google Sheets, which Excel cannot read.
  Here it holds the same rows as values.

The Check tab is the same as in Google Sheets: every Scorecard formula next to the engine's value.
"""

import io
from datetime import date, datetime

import pandas as pd
from openpyxl import Workbook as Excel
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Font, PatternFill

from sheets import workbook as wb
from sheets.export import FORMATS, GOLD, HEADER_ROW, INDIGO, NIGHT, ORDER

NEWER = ("XLOOKUP",)  # functions Excel stores with the _xlfn. prefix
FROZEN = {"Scorecard": 2, "Check": 3}
EXCEPTION_KINDS = ["id", "text", "text", "number", "date", "bool", "bool", "bool"]


def excel(formula: str) -> str:
    for name in NEWER:
        formula = formula.replace(f"{name}(", f"_xlfn.{name}(")
    return formula


def value(item, kind: str = "text"):
    """A cell of a builder Tab as Excel takes it: ids stay text, dates become dates."""
    if isinstance(item, str):
        if item.startswith("="):
            return excel(item)
        if item.startswith("'"):
            return item[1:]
        if kind == "date" and item:
            return date.fromisoformat(item)
    return item


def pivot(lines: pd.DataFrame, group: str, header: str) -> wb.Tab:
    """One row per buyer or category, largest 12 month spend first, each a live formula."""
    names = [c.name for c in wb.PO_COLUMNS]

    def ref(name: str) -> str:
        letter_ = wb.letter(names.index(name))
        return f"Raw_PO_Lines!${letter_}:${letter_}"

    recent = lines[lines["last_12_months"].fillna(False).astype(bool)]
    order = recent.groupby(group)["spend"].sum().sort_values(ascending=False).index
    rows = [[header, "Spend, 12 months", "PO lines"]]
    for row, name in enumerate(order, start=2):
        where = f"{ref(group)},$A{row},{ref('last_12_months')},TRUE"
        rows.append([name, f"=SUMIFS({ref('spend')},{where})", f"=COUNTIFS({where})"])
    last = len(rows)
    rows.append(["Grand total", f"=SUM(B2:B{last})", f"=SUM(C2:C{last})"])
    columns = [wb.Column(header, group), wb.Column("Spend, 12 months", "spend", "money")]
    return wb.Tab(header, rows, columns)


def exceptions(built: wb.Workbook) -> wb.Tab:
    rows = [[*wb.EXCEPTION_HEADERS, *wb.PEOPLE]]
    people = built.tabs["Open_PO_Exceptions"].rows
    for index, line in enumerate(built.tracked[wb.EXCEPTION_SOURCE].to_dict("records")):
        typed = people[index + 1][len(wb.EXCEPTION_HEADERS) :] if index + 1 < len(people) else []
        cells = [
            wb.cell(line[n], k) for n, k in zip(wb.EXCEPTION_SOURCE, EXCEPTION_KINDS, strict=True)
        ]
        rows.append([*cells, *(typed or ["", wb.TRACKER_STATUSES[0], ""])])
    parts = zip(wb.EXCEPTION_HEADERS, wb.EXCEPTION_SOURCE, EXCEPTION_KINDS, strict=True)
    columns = [wb.Column(h, n, k) for h, n, k in parts]
    return wb.Tab("Open_PO_Exceptions", rows, columns)


def tabs(built: wb.Workbook) -> list[wb.Tab]:
    made = dict(built.tabs)
    made["Spend_by_Buyer"] = pivot(built.lines, "buyer_name", "Buyer")
    made["Spend_by_Category"] = pivot(built.lines, "category_name", "Category")
    made["Open_PO_Exceptions"] = exceptions(built)
    for title in ("Spend_by_Buyer", "Spend_by_Category"):
        made[title].title = title
    return [made[title] for title in ORDER]


def write(con, now: datetime | None = None, typed: dict[str, list[str]] | None = None) -> bytes:
    """The whole workbook as .xlsx bytes. `typed`: Owner, Status and Notes by PO line key."""
    book = Excel()
    book.remove(book.active)
    header_fill = PatternFill("solid", fgColor=INDIGO[1:])
    header_font = Font(name="Inter", bold=True, color="FFFFFF")
    for tab in tabs(wb.build(con, now or datetime.now(), tracker_kept=typed)):
        sheet = book.create_sheet(tab.title)
        kinds = [c.kind for c in tab.columns]
        top = HEADER_ROW.get(tab.title, 0)
        for r, row in enumerate(tab.rows, start=1):
            for c, item in enumerate(row, start=1):
                kind = kinds[c - 1] if r > top + 1 and c <= len(kinds) else "text"
                target = sheet.cell(row=r, column=c, value=value(item, kind))
                if kind in FORMATS:
                    target.number_format = FORMATS[kind][1]
        for target in sheet[top + 1]:
            target.fill, target.font = header_fill, header_font
        if tab.title in ("Spend_by_Buyer", "Spend_by_Category"):
            for (target,) in sheet.iter_rows(min_row=2, min_col=2, max_col=2):
                target.number_format = FORMATS["money"][1]
        sheet.freeze_panes = sheet.cell(row=FROZEN.get(tab.title, 1) + 1, column=1)
        for c in range(1, sheet.max_column + 1):
            sheet.column_dimensions[wb.letter(c - 1)].width = 16 if c > 1 else 24
    book["Check"].conditional_formatting.add(
        "C1",
        FormulaRule(formula=['$C$1="Verified"'], font=Font(bold=True, color=NIGHT[1:]),
                    fill=PatternFill("solid", fgColor=GOLD[1:], bgColor=GOLD[1:])),
    )  # fmt: skip
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
