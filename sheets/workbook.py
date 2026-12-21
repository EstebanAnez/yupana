"""What goes into the Google Sheets workbook (docs/SPEC.md section 4a), without any network.

Python writes the data tabs. The summary tabs hold formulas (XLOOKUP, SUMIFS, COUNTIFS, FILTER) and
pivot tables, so a stakeholder can click any number and see how it is made. The Check tab puts each
Scorecard number next to the engine's value.
"""

from dataclasses import dataclass, field
from datetime import date, datetime

import pandas as pd

from engine import metrics, quality, risk
from engine.config import param
from engine.sql import query
from ui import queries, text

TITLE = "Kestrova Motors supply chain (Yupana)"
FIX_STATUSES = ["Open", "Fixed in SAP", "Not an error"]
TRACKER_STATUSES = ["Open", "In progress", "Done"]
PEOPLE = ["Owner", "Status", "Notes"]  # columns that people fill in and a refresh keeps


@dataclass
class Column:
    header: str
    name: str  # column of the frame
    kind: str = "text"  # text, id, date, money, number, price, percent, ppm, bool


@dataclass
class Tab:
    title: str
    rows: list[list]  # header row first; strings starting with "=" are formulas
    columns: list[Column] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)  # record key of each data row, if any


def letter(index: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    word = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        word = chr(65 + rest) + word
    return word


def col(columns: list[Column], name: str) -> str:
    """Column letter of a frame column in a tab."""
    return letter([c.name for c in columns].index(name))


def cell(value, kind: str):
    """A value as the Sheets API takes it with USER_ENTERED input."""
    if value is None or (not isinstance(value, (list, str)) and pd.isna(value)):
        return ""
    if kind == "id":  # the apostrophe keeps 100215 and 4500000001 as text, like in SAP
        return f"'{value}"
    if kind == "date":
        return pd.Timestamp(value).date().isoformat()
    if kind == "bool":
        return bool(value)
    if isinstance(value, (int, float)) or hasattr(value, "item"):
        number = float(value)
        return int(number) if number.is_integer() and kind != "money" else number
    return str(value)


def data_tab(title: str, frame: pd.DataFrame, columns: list[Column], key: str = "") -> Tab:
    rows = [[c.header for c in columns]]
    rows += [[cell(row[c.name], c.kind) for c in columns] for row in frame.to_dict("records")]
    return Tab(title, rows, columns, frame[key].tolist() if key else [])


# -------------------------------------------------------------------- data tabs


PO_COLUMNS = [
    Column("Line [EBELN/EBELP]", "key", "id"),
    Column("PO number [EBELN]", "EBELN", "id"),
    Column("Item [EBELP]", "EBELP", "number"),
    Column("PO date [BEDAT]", "BEDAT", "date"),
    Column("Supplier [LIFNR]", "LIFNR", "id"),
    Column("Supplier name [NAME1]", "vendor_name"),
    Column("Material [MATNR]", "MATNR", "id"),
    Column("Material name [MAKTX]", "material_name"),
    Column("Category [MATKL]", "MATKL", "id"),
    Column("Category name [WGBEZ]", "category_name"),
    Column("Buyer [EKGRP]", "EKGRP", "id"),
    Column("Buyer name [EKNAM]", "buyer_name"),
    Column("Quantity [MENGE]", "MENGE", "number"),
    Column("Price [NETPR / PEINH]", "price", "price"),
    Column("Spend [NETPR x MENGE / PEINH]", "spend", "money"),
    Column("Promised date [EINDT]", "EINDT", "date"),
    Column("Open line", "open", "bool"),
    Column("Last 12 months", "last_12_months", "bool"),
    Column("Late supplier", "late_supplier", "bool"),
    Column("Part short for a build", "short_part", "bool"),
    Column("Quality drift supplier", "quality_drift", "bool"),
]
RECEIPT_COLUMNS = [
    Column("Line [EBELN/EBELP]", "key", "id"),
    Column("PO number [EBELN]", "EBELN", "id"),
    Column("Item [EBELP]", "EBELP", "number"),
    Column("Supplier [LIFNR]", "LIFNR", "id"),
    Column("Supplier name [NAME1]", "vendor_name"),
    Column("Material [MATNR]", "MATNR", "id"),
    Column("PO date [BEDAT]", "BEDAT", "date"),
    Column("Promised date [EINDT]", "EINDT", "date"),
    Column("Received [BUDAT]", "BUDAT", "date"),
    Column("Ordered [MENGE]", "MENGE", "number"),
    Column("Received quantity [EKBE.MENGE]", "received_qty", "number"),
    Column("On time", "on_time", "bool"),
    Column("In full", "in_full", "bool"),
    Column("Counted in 12 month OTIF", "counted", "bool"),
]
INSPECTION_COLUMNS = [
    Column("Lot [PRUEFLOS]", "PRUEFLOS", "id"),
    Column("PO number [EBELN]", "EBELN", "id"),
    Column("Item [EBELP]", "EBELP", "number"),
    Column("Supplier [LIFNR]", "LIFNR", "id"),
    Column("Material [MATNR]", "MATNR", "id"),
    Column("Received [BUDAT]", "BUDAT", "date"),
    Column("Inspected quantity [LOSMENGE]", "LOSMENGE", "number"),
    Column("Rejected quantity", "rejected_qty", "number"),
    Column("Last 12 months", "last_12_months", "bool"),
]
SUPPLIER_COLUMNS = [
    Column("Supplier [LIFNR]", "LIFNR", "id"),
    Column("Name [NAME1]", "NAME1"),
    Column("Country [LAND1]", "LAND1"),
    Column("Preferred", "preferred_flag", "bool"),
    Column("Contract status", "contract_status"),
    Column("Contract ends [KDATE]", "KDATE", "date"),
]
FIX_COLUMNS = [
    Column("Record", "key", "id"),
    Column("Check", "check_label"),
    Column("PO line or supplier", "record"),
    Column("Supplier", "vendor_name"),
    Column("Issue", "issue"),
    Column("Suggested fix", "fix"),
    Column("At stake", "spend", "money"),
    Column("Expected", "expected_spend", "money"),
    Column("Owner", "Owner"),
    Column("Status", "Status"),
    Column("Notes", "Notes"),
]


def po_lines(con) -> pd.DataFrame:
    """Every purchase order line on the clean views, with the flags the exception tracker needs."""
    late = metrics.on_time_trend(con)
    late = late[late["on_time_recent"] < param("production_order_risk", "late_supplier_below")]
    details = risk.production_order_risk(con)
    frame = query(
        con,
        """
        SELECT l.EBELN || '/' || l.EBELP AS key, l.EBELN, l.EBELP, l.BEDAT, l.LIFNR,
            v.NAME1 AS vendor_name, l.MATNR, m.MAKTX AS material_name, l.MATKL,
            t.WGBEZ AS category_name, l.EKGRP, b.EKNAM AS buyer_name, l.MENGE, l.price, l.spend,
            s.EINDT,
            r.EBELN IS NULL AND s.EINDT > as_of() AS open,
            l.BEDAT > as_of() - INTERVAL 12 MONTH AND l.BEDAT <= as_of() AS last_12_months
        FROM po_lines l JOIN clean_vendors v USING (LIFNR) JOIN clean_MARA m USING (MATNR)
        JOIN clean_T023T t ON t.MATKL = l.MATKL JOIN clean_T024 b ON b.EKGRP = l.EKGRP
        LEFT JOIN (SELECT EBELN, EBELP, max(EINDT) AS EINDT FROM clean_EKET GROUP BY ALL) s
            USING (EBELN, EBELP)
        LEFT JOIN (SELECT DISTINCT EBELN, EBELP FROM clean_EKBE) r USING (EBELN, EBELP)
        ORDER BY l.BEDAT, l.EBELN, l.EBELP
        """,
    )
    frame["late_supplier"] = frame["LIFNR"].isin(late["LIFNR"])
    frame["short_part"] = frame["MATNR"].isin(details["MATNR"])
    frame["quality_drift"] = frame["LIFNR"].isin(metrics.drifting_vendors(con)["LIFNR"])
    return frame


def receipts(con) -> pd.DataFrame:
    """Received PO lines, as metrics.otif counts them."""
    return query(
        con,
        """
        SELECT l.EBELN || '/' || l.EBELP AS key, l.EBELN, l.EBELP, l.LIFNR,
            v.NAME1 AS vendor_name, l.MATNR, l.BEDAT, l.EINDT, l.BUDAT, l.MENGE, l.received_qty,
            l.on_time, l.in_full,
            l.on_time IS NOT NULL
                AND coalesce(l.BUDAT, l.EINDT, l.BEDAT) > as_of() - INTERVAL 12 MONTH
                AND coalesce(l.BUDAT, l.EINDT, l.BEDAT) <= as_of() AS counted
        FROM delivery_lines l JOIN clean_vendors v USING (LIFNR)
        ORDER BY l.BEDAT, l.EBELN, l.EBELP
        """,
    )


def inspections(con) -> pd.DataFrame:
    """Inspection lots dated by their goods receipt, as metrics.defect_ppm counts them."""
    return query(
        con,
        """
        SELECT q.PRUEFLOS, q.EBELN, q.EBELP, q.LIFNR, q.MATNR, d.BUDAT, q.LOSMENGE,
            q.rejected_qty,
            coalesce(d.BUDAT > as_of() - INTERVAL 12 MONTH AND d.BUDAT <= as_of(), false)
                AS last_12_months
        FROM clean_QALS q JOIN delivery_lines d USING (EBELN, EBELP)
        ORDER BY q.PRUEFLOS
        """,
    )


def suppliers(con) -> pd.DataFrame:
    """One row per golden supplier, largest 12 month spend first."""
    vendors = query(con, "SELECT LIFNR, NAME1, LAND1, preferred_flag FROM clean_vendors")
    contracts = metrics.contract_status(con)[["LIFNR", "contract_status", "KDATE"]]
    spend = metrics.spend(con, by="vendor")[["LIFNR", "spend"]]
    frame = vendors.merge(contracts, on="LIFNR", how="left").merge(spend, on="LIFNR", how="left")
    order = frame.sort_values(["spend", "LIFNR"], ascending=[False, True], na_position="last")
    return order.reset_index(drop=True)


def fix_list(con) -> pd.DataFrame:
    """The fix list of the Data health page, one row per flagged record."""
    fixes = queries.fix_list(con, quality.run_all_checks(con))
    return fixes.assign(
        key=fixes["check"] + ":" + fixes["record"],
        check_label=fixes["check"].map(text.CHECKS),
        Owner=fixes["buyer_name"],
        Status=FIX_STATUSES[0],
        Notes="",
    )


def exceptions(lines: pd.DataFrame) -> pd.DataFrame:
    """The rows the FILTER of Open_PO_Exceptions returns, in its order."""
    flagged = lines["late_supplier"] | lines["short_part"] | lines["quality_drift"]
    chosen = lines[lines["open"].fillna(False).astype(bool) & flagged]
    return chosen.sort_values(["EINDT", "key"]).reset_index(drop=True)


# -------------------------------------------------------------------- formula tabs


SCORECARD_HEADERS = [
    "Supplier [LIFNR]", "Name", "Country", "Contract status", "Spend, 12 months", "OTIF",
    "Defect PPM", "Lines counted for OTIF",
]  # fmt: skip


def scorecard(vendors: list[str]) -> Tab:
    """Row 2 holds the totals of all suppliers; suppliers start in row 3."""
    po, rc, ins = PO_COLUMNS, RECEIPT_COLUMNS, INSPECTION_COLUMNS

    def ref(tab: str, columns: list[Column], name: str) -> str:
        letter_ = col(columns, name)
        return f"{tab}!${letter_}:${letter_}"

    spend = ref("Raw_PO_Lines", po, "spend")
    po_vendor, po_year = ref("Raw_PO_Lines", po, "LIFNR"), ref("Raw_PO_Lines", po, "last_12_months")
    rc_vendor, counted = ref("Raw_Receipts", rc, "LIFNR"), ref("Raw_Receipts", rc, "counted")
    on_time, in_full = ref("Raw_Receipts", rc, "on_time"), ref("Raw_Receipts", rc, "in_full")
    in_vendor, in_year = (
        ref("Raw_Inspections", ins, "LIFNR"),
        ref("Raw_Inspections", ins, "last_12_months"),
    )
    rejected, inspected = (
        ref("Raw_Inspections", ins, "rejected_qty"),
        ref("Raw_Inspections", ins, "LOSMENGE"),
    )

    def lookup(row: int, name: str) -> str:
        found = col(SUPPLIER_COLUMNS, name)
        return f'=XLOOKUP($A{row},Suppliers!$A:$A,Suppliers!${found}:${found},"")'

    def otif(who: str) -> str:
        return (
            f"=IFERROR(COUNTIFS({who}{counted},TRUE,{on_time},TRUE,{in_full},TRUE)"
            f'/COUNTIFS({who}{counted},TRUE),"")'
        )

    def ppm(who: str) -> str:
        return (
            f"=IFERROR(SUMIFS({rejected},{who}{in_year},TRUE)"
            f'/SUMIFS({inspected},{who}{in_year},TRUE)*1000000,"")'
        )

    last = len(vendors) + 2
    rows = [
        SCORECARD_HEADERS,
        ["All suppliers", "", "", "", f"=SUM(E3:E{last})", otif(""), ppm(""),
         f"=COUNTIFS({counted},TRUE)"],
    ]  # fmt: skip
    for row, vendor in enumerate(vendors, start=3):
        rows.append(
            [
                f"'{vendor}",
                lookup(row, "NAME1"),
                lookup(row, "LAND1"),
                lookup(row, "contract_status"),
                f"=SUMIFS({spend},{po_vendor},$A{row},{po_year},TRUE)",
                otif(f"{rc_vendor},$A{row},"),
                ppm(f"{in_vendor},$A{row},"),
                f"=COUNTIFS({rc_vendor},$A{row},{counted},TRUE)",
            ]
        )
    return Tab("Scorecard", rows)


def engine_values(con) -> dict:
    """The engine's numbers for the Check tab: totals, then per supplier."""
    by = {
        "spend": metrics.spend(con, by="vendor").set_index("LIFNR")["spend"],
        "otif": metrics.otif(con, by="vendor").set_index("LIFNR")["otif"],
        "ppm": metrics.defect_ppm(con, by="vendor").set_index("LIFNR")["defect_ppm"],
    }
    return {
        "spend": float(metrics.spend(con)["spend"][0]),
        "otif": float(metrics.otif(con)["otif"][0]),
        "ppm": float(metrics.defect_ppm(con)["defect_ppm"][0]),
        "lines": int(metrics.otif(con)["received_lines"][0]),
        "by": by,
    }


TOLERANCE = {"E": 1.0, "F": 0.000001, "G": 0.01, "H": 0}  # money, share, ppm, count
CHECK_TOP = 4  # first row of the comparisons


def check(vendors: list[str], engine: dict) -> Tab:
    """Each Scorecard number next to the engine's value, and a match cell that must be TRUE."""

    def match(row: int, scorecard_col: str) -> str:
        tolerance = TOLERANCE[scorecard_col]
        return f'=IF(AND(B{row}="",C{row}=""),TRUE,IFERROR(ABS(B{row}-C{row})<={tolerance},FALSE))'

    def number(value):
        return "" if value is None or pd.isna(value) else float(value)

    rows = [
        ["All checks match", f"=AND(D{CHECK_TOP}:D{{last}})", '=IF(B1,"Verified","Needs review")',
         ""],
        ["Each Scorecard number next to the engine's value from the same definitions.", "", "",
         ""],
        ["Check", "In the sheet", "Engine", "Match"],
    ]  # fmt: skip
    totals = [
        ("Spend, 12 months, all suppliers", "E", engine["spend"]),
        ("OTIF, all suppliers", "F", engine["otif"]),
        ("Defect PPM, all suppliers", "G", engine["ppm"]),
        ("Lines counted for OTIF", "H", engine["lines"]),
    ]
    for label, letter_, value in totals:
        row = len(rows) + 1
        rows.append([label, f"=Scorecard!{letter_}2", number(value), match(row, letter_)])
    names = {"E": ("spend", "Spend"), "F": ("otif", "OTIF"), "G": ("ppm", "Defect PPM")}
    for vendor in vendors:
        for letter_, (key, label) in names.items():
            row = len(rows) + 1
            value = engine["by"][key].get(vendor)
            if key == "spend" and (value is None or pd.isna(value)):
                value = 0.0  # SUMIFS of nothing is 0
            sheet = f'=XLOOKUP("{vendor}",Scorecard!$A:$A,Scorecard!${letter_}:${letter_})'
            rows.append([f"{label}, {vendor}", sheet, number(value), match(row, letter_)])
    rows[0][1] = rows[0][1].replace("{last}", str(len(rows)))
    return Tab("Check", rows)


EXCEPTION_SOURCE = ["key", "vendor_name", "material_name", "MENGE", "EINDT", "late_supplier",
                    "short_part", "quality_drift"]  # fmt: skip
EXCEPTION_HEADERS = [
    "Line [EBELN/EBELP]", "Supplier", "Material", "Quantity", "Promised date", "Late supplier",
    "Part short for a build", "Quality drift supplier",
]  # fmt: skip


def exception_formula() -> str:
    """FILTER over Raw_PO_Lines: open lines that are late, short for a build or from a drift."""

    def ref(name: str) -> str:
        letter_ = col(PO_COLUMNS, name)
        return f"Raw_PO_Lines!{letter_}2:{letter_}"

    picked = ",".join(ref(name) for name in EXCEPTION_SOURCE)
    flags = "+".join(f"({ref(name)}=TRUE)" for name in EXCEPTION_SOURCE[5:])
    by_date = EXCEPTION_SOURCE.index("EINDT") + 1
    return (
        f"=IFERROR(SORT(FILTER({{{picked}}},{ref('open')}=TRUE,{flags}>0),{by_date},TRUE,1,TRUE),"
        '"No open lines need attention")'
    )


def exceptions_tab(people: list[list]) -> Tab:
    """Formula in A2; Owner, Status and Notes beside it, one row per line in FILTER order."""
    rows = [[*EXCEPTION_HEADERS, *PEOPLE], [exception_formula()]]
    for index, values in enumerate(people):
        target = index + 2
        while len(rows) < target:
            rows.append([])
        row = rows[target - 1]
        row.extend([""] * (len(EXCEPTION_HEADERS) - len(row)))
        row[len(EXCEPTION_HEADERS) :] = values
    return Tab("Open_PO_Exceptions", rows)


def readme(as_of: date, score: float, refreshed: datetime) -> Tab:
    rows = [
        [TITLE, ""],
        ["Synthetic demo data. Kestrova Motors, its suppliers and buyers are invented.", ""],
        ["Data as of", as_of.isoformat()],
        ["Refreshed", refreshed.strftime("%Y-%m-%d %H:%M")],
        ["Data health score", score],
        ["", ""],
        ["Tab", "What it holds"],
        ["Scorecard", "One row per supplier. Every number is a formula over the Raw tabs: "
         "XLOOKUP into Suppliers, SUMIFS for spend and defects, COUNTIFS for OTIF."],
        ["Open_PO_Exceptions", "FILTER over Raw_PO_Lines: open lines from a late supplier, for a "
         "part short for a build, or from a supplier with quality drift. Owner, Status and Notes "
         "are yours; a refresh keeps them with their line."],
        ["Data_Health", "The fix list: one row per flagged record. Set Status to Fixed in SAP or "
         "Not an error. A refresh keeps Owner, Status and Notes."],
        ["Spend_by_Buyer", "Pivot table over Raw_PO_Lines, last 12 months."],
        ["Spend_by_Category", "Pivot table over Raw_PO_Lines, last 12 months."],
        ["Suppliers", "One row per supplier after merging duplicates. The lookup table."],
        ["Raw_PO_Lines", "Clean purchase order lines. A refresh rewrites this tab."],
        ["Raw_Receipts", "Received lines with on time and in full. A refresh rewrites this tab."],
        ["Raw_Inspections", "Inspection lots. A refresh rewrites this tab."],
        ["Check", "Each Scorecard number next to Yupana's value. All must be TRUE."],
    ]  # fmt: skip
    return Tab("README", rows)


# -------------------------------------------------------------------- the whole workbook


@dataclass
class Workbook:
    """Every tab with its rows, plus the frames the pivot tables and the tracker read."""

    tabs: dict[str, Tab]
    lines: pd.DataFrame  # Raw_PO_Lines
    tracked: pd.DataFrame  # the rows of Open_PO_Exceptions, in FILTER order
    ids: list[str]  # suppliers, as the Scorecard lists them


def build(con, now: datetime, fixes_kept: dict | None = None, tracker_kept: dict | None = None):
    """The one builder behind Google Sheets and the .xlsx download. `*_kept` are what people typed
    in Owner, Status and Notes, by record key, which a refresh keeps."""
    fixes_kept, tracker_kept = fixes_kept or {}, tracker_kept or {}
    lines, vendors = po_lines(con), suppliers(con)
    fixes = fix_list(con)
    for index, key in enumerate(fixes["key"]):
        if key in fixes_kept:
            fixes.loc[index, PEOPLE] = fixes_kept[key]
    tracked = exceptions(lines)
    people = [tracker_kept.get(key, ["", TRACKER_STATUSES[0], ""]) for key in tracked["key"]]
    as_of = con.execute("SELECT as_of()").fetchall()[0][0]
    score = quality.data_health_score(con)["score"]
    ids = vendors["LIFNR"].tolist()
    tabs = [
        readme(as_of, score, now),
        data_tab("Suppliers", vendors, SUPPLIER_COLUMNS),
        data_tab("Raw_PO_Lines", lines, PO_COLUMNS, "key"),
        data_tab("Raw_Receipts", receipts(con), RECEIPT_COLUMNS, "key"),
        data_tab("Raw_Inspections", inspections(con), INSPECTION_COLUMNS),
        data_tab("Data_Health", fixes, FIX_COLUMNS, "key"),
        scorecard(ids),
        check(ids, engine_values(con)),
        exceptions_tab(people),
    ]
    return Workbook({tab.title: tab for tab in tabs}, lines, tracked, ids)
