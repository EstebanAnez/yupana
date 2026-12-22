"""Check your own export: the four Data health checks on a CSV of PO lines a visitor uploads.

The file is read from memory into an in-memory DuckDB database that lives only for one check.
Nothing is written to disk, logged, cached or sent to a language model. The checks are the same SQL
as on the demo data (engine/quality.py), over raw views built from the file.
"""

import csv
import io

import duckdb
import numpy as np
import pandas as pd

from engine import quality

MAX_BYTES = 5 * 1024 * 1024

# One row per PO line. The columns, the SAP table each one comes from, and what it holds.
COLUMNS = {
    "EBELN": ("EKKO", "Purchase order number"),
    "EBELP": ("EKPO", "Item number on the order"),
    "BEDAT": ("EKKO", "Order date, as 2026-12-20"),
    "BSTYP": ("EKKO", "F for a purchase order; contract items are not checked"),
    "LIFNR": ("EKKO", "Supplier number"),
    "NAME1": ("LFA1", "Supplier name"),
    "LAND1": ("LFA1", "Supplier country"),
    "ORT01": ("LFA1", "Supplier city"),
    "MATNR": ("EKPO", "Part number"),
    "MENGE": ("EKPO", "Quantity ordered"),
    "NETPR": ("EKPO", "Net price"),
    "PEINH": ("EKPO", "Price unit: the quantity the price is for, usually 1"),
    "EINDT": ("EKET", "Promised delivery date; empty when there is no schedule line"),
    "BUDAT": ("EKBE", "Goods receipt date; empty when nothing was received yet"),
}
DATES = ("BEDAT", "EINDT", "BUDAT")
NUMBERS = ("MENGE", "NETPR", "PEINH")
OPTIONAL = ("EINDT", "BUDAT")  # may be empty, never missing as a column


class UploadError(ValueError):
    """The file cannot be checked. The message is one plain line for the visitor."""


def template() -> pd.DataFrame:
    """20 invented PO lines, one problem of each kind among them, to show the format."""
    suppliers = {
        "300101": ("Vellicor Fasteners Ltd.", "GB", "Leeds"),
        "300102": ("Quarnby Plastics Inc.", "US", "Dayton"),
        "300103": ("Tesselane Cable Co.", "MX", "Monterrey"),
        "300104": ("Draymoor Glassworks LLC", "US", "Toledo"),
        "300105": ("VELLICOR FASTENERS, LTD", "GB", "Leeds"),  # the same supplier, entered twice
    }
    lines = [  # order, item, date, supplier, part, quantity, price, promised, received
        (
            "4500100001",
            10,
            "2026-01-12",
            "300101",
            "FAST-0101",
            5000,
            0.42,
            "2026-02-02",
            "2026-02-03",
        ),
        (
            "4500100001",
            20,
            "2026-01-12",
            "300101",
            "FAST-0102",
            2000,
            0.65,
            "2026-02-02",
            "2026-02-02",
        ),
        (
            "4500100002",
            10,
            "2026-02-03",
            "300102",
            "PLAS-0201",
            800,
            3.10,
            "2026-03-03",
            "2026-03-05",
        ),
        (
            "4500100002",
            20,
            "2026-02-03",
            "300102",
            "PLAS-0202",
            1200,
            2.75,
            "2026-03-03",
            "2026-03-03",
        ),
        (
            "4500100003",
            10,
            "2026-03-09",
            "300103",
            "CABL-0301",
            400,
            18.40,
            "2026-04-20",
            "2026-04-22",
        ),
        (
            "4500100004",
            10,
            "2026-04-14",
            "300104",
            "GLAS-0401",
            150,
            96.00,
            "2026-05-26",
            "2026-05-25",
        ),
        (
            "4500100005",
            10,
            "2026-05-05",
            "300101",
            "FAST-0101",
            6000,
            0.43,
            "2026-05-26",
            "2026-05-27",
        ),
        (
            "4500100006",
            10,
            "2026-06-02",
            "300102",
            "PLAS-0201",
            900,
            3.05,
            "2026-07-01",
            "2026-07-02",
        ),
        (
            "4500100007",
            10,
            "2026-06-23",
            "300103",
            "CABL-0301",
            350,
            18.10,
            "2026-08-04",
            "2026-06-20",
        ),
        (
            "4500100008",
            10,
            "2026-07-07",
            "300104",
            "GLAS-0401",
            120,
            95.50,
            "2026-08-18",
            "2026-08-18",
        ),
        (
            "4500100009",
            10,
            "2026-07-28",
            "300105",
            "FAST-0101",
            4000,
            0.44,
            "2026-08-18",
            "2026-08-19",
        ),
        (
            "4500100009",
            20,
            "2026-07-28",
            "300105",
            "FAST-0102",
            1500,
            0.66,
            "2026-08-18",
            "2026-08-18",
        ),
        (
            "4500100010",
            10,
            "2026-08-11",
            "300101",
            "FAST-0101",
            5500,
            42.00,
            "2026-09-01",
            "2026-09-02",
        ),
        ("4500100011", 10, "2026-09-01", "300102", "PLAS-0202", 1100, 2.80, "", ""),
        (
            "4500100012",
            10,
            "2026-09-22",
            "300103",
            "CABL-0301",
            420,
            18.60,
            "2026-11-03",
            "2026-11-04",
        ),
        (
            "4500100013",
            10,
            "2026-10-06",
            "300104",
            "GLAS-0401",
            160,
            97.20,
            "2026-11-17",
            "2026-11-16",
        ),
        (
            "4500100014",
            10,
            "2026-10-27",
            "300101",
            "FAST-0102",
            2500,
            0.64,
            "2026-11-17",
            "2026-11-18",
        ),
        (
            "4500100015",
            10,
            "2026-11-10",
            "300102",
            "PLAS-0201",
            850,
            3.12,
            "2026-12-09",
            "2026-12-10",
        ),
        ("4500100016", 10, "2026-11-24", "300103", "CABL-0301", 380, 18.30, "2027-01-05", ""),
        ("4500100017", 10, "2026-12-08", "300104", "GLAS-0401", 140, 96.40, "2027-01-19", ""),
    ]
    rows = [
        {
            "EBELN": order,
            "EBELP": item,
            "BEDAT": day,
            "BSTYP": "F",
            "LIFNR": supplier,
            "NAME1": suppliers[supplier][0],
            "LAND1": suppliers[supplier][1],
            "ORT01": suppliers[supplier][2],
            "MATNR": part,
            "MENGE": quantity,
            "NETPR": price,
            "PEINH": 1,
            "EINDT": promised,
            "BUDAT": received,
        }  # fmt: skip
        for order, item, day, supplier, part, quantity, price, promised, received in lines
    ]
    return pd.DataFrame(rows, columns=list(COLUMNS))


def template_csv() -> bytes:
    return template().to_csv(index=False).encode("utf-8")


def _csv(data: bytes) -> pd.DataFrame:
    """The table in the file: comma or semicolon (as Excel saves in many countries), UTF-8 or the
    Windows encoding Excel uses."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False, sep=None,
                               engine="python", encoding=encoding)  # fmt: skip
        except UnicodeDecodeError:
            continue
        except (pd.errors.ParserError, pd.errors.EmptyDataError, csv.Error):
            break
    raise UploadError("This is not a CSV file Yupana can read. Start from the template.")


def _same_everywhere(frame: pd.DataFrame, key: str, fields: list[str], what: str) -> None:
    """One supplier has one name and place, one order one date and supplier: a file that says
    two things is refused, never settled by picking one."""
    split = frame.groupby(key)[fields].nunique(dropna=False).gt(1).any(axis=1)
    if split.any():
        first = split[split].index[0]
        raise UploadError(
            f"{key} {first} has two different {what} in the file; one row per PO line, "
            "with the same values on every line of an order and of a supplier."
        )


def read(data: bytes) -> pd.DataFrame:
    """The PO lines in an uploaded CSV, or UploadError with one plain line saying what is wrong.
    Nothing is fixed silently: a file with a problem is refused and the line names it."""
    if len(data) > MAX_BYTES:
        raise UploadError(f"The file is {len(data) / 1024 / 1024:.1f} MB; the limit is 5 MB.")
    if not data.strip():
        raise UploadError("The file is empty. Start from the template.")
    frame = _csv(data)
    frame.columns = [str(c).strip().upper() for c in frame.columns]
    twice = sorted({c for c in frame.columns if list(frame.columns).count(c) > 1})
    if twice:
        raise UploadError(f"Column {twice[0]} appears twice. Keep one.")
    missing = [c for c in COLUMNS if c not in frame.columns]
    if len(missing) == len(COLUMNS):
        raise UploadError("This is not a CSV file Yupana can read. Start from the template.")
    if missing:
        raise UploadError(f"Missing columns: {', '.join(missing)}. The template has all of them.")
    frame = frame[list(COLUMNS)].apply(lambda column: column.str.strip())
    if frame.empty:
        raise UploadError("The file has the columns but no PO lines.")
    for name in [c for c in COLUMNS if c not in OPTIONAL]:
        if (frame[name] == "").any():
            raise UploadError(f"{name} is empty in {int((frame[name] == '').sum())} rows.")
    frame["BSTYP"] = frame["BSTYP"].str.upper()
    for name in (*NUMBERS, "EBELP"):
        values = pd.to_numeric(frame[name], errors="coerce")
        if values.isna().any() or not np.isfinite(values).all():
            raise UploadError(f"{name} holds something that is not a number.")
        frame[name] = values
    if (frame["PEINH"] <= 0).any():
        raise UploadError("PEINH must be above 0: it is the quantity the price is for.")
    if (frame["MENGE"] <= 0).any() or (frame["NETPR"] < 0).any():
        raise UploadError("MENGE must be above 0 and NETPR 0 or more on every line.")
    items = frame["EBELP"]
    if ((items % 1 != 0) | (items < 1) | (items > 99999)).any():
        raise UploadError("EBELP is the item number: a whole number from 1 to 99999.")
    frame["EBELP"] = items.astype(int)
    for name in DATES:
        values = pd.to_datetime(frame[name].replace("", None), format="%Y-%m-%d", errors="coerce")
        if (values.isna() & (frame[name] != "")).any():
            raise UploadError(f"{name} holds a date that is not like 2026-12-20.")
        frame[name] = values
    repeated = frame.duplicated(["EBELN", "EBELP"]).sum()
    if repeated:
        raise UploadError(f"One row per PO line: EBELN and EBELP repeat in {repeated} rows.")
    _same_everywhere(frame, "LIFNR", ["NAME1", "LAND1", "ORT01"], "names or places")
    _same_everywhere(frame, "EBELN", ["BEDAT", "BSTYP", "LIFNR"], "dates or suppliers")
    if not (frame["BSTYP"] == "F").any():
        raise UploadError("No purchase order lines to check: BSTYP is F on none of them.")
    return frame


def connect(lines: pd.DataFrame) -> duckdb.DuckDBPyConnection:
    """An in-memory database with the raw SAP views the checks read, built from the PO lines.
    The data date is the latest order date in the file, so the 12 months always hold lines."""
    con = duckdb.connect(":memory:")
    con.register("upload", lines)
    statements = [
        "CREATE TABLE _meta AS SELECT max(BEDAT)::DATE AS as_of FROM upload WHERE BSTYP = 'F'",
        "CREATE MACRO as_of() AS (SELECT as_of FROM _meta)",
        """CREATE VIEW LFA1 AS SELECT LIFNR, any_value(NAME1) AS NAME1, any_value(LAND1) AS LAND1,
            any_value(ORT01) AS ORT01 FROM upload GROUP BY LIFNR""",
        """CREATE VIEW EKKO AS SELECT EBELN, any_value(BEDAT)::DATE AS BEDAT,
            any_value(BSTYP) AS BSTYP, any_value(LIFNR) AS LIFNR, NULL AS EKGRP
            FROM upload GROUP BY EBELN""",
        """CREATE VIEW EKPO AS SELECT EBELN, EBELP::INTEGER AS EBELP, MATNR, MENGE, NETPR, PEINH
            FROM upload""",
        """CREATE VIEW EKBE AS SELECT EBELN, EBELP::INTEGER AS EBELP, BUDAT::DATE AS BUDAT
            FROM upload WHERE BUDAT IS NOT NULL""",
        """CREATE VIEW EKET AS SELECT EBELN, EBELP::INTEGER AS EBELP, EINDT::DATE AS EINDT
            FROM upload WHERE EINDT IS NOT NULL""",
        "CREATE VIEW MARA AS SELECT DISTINCT MATNR, MATNR AS MAKTX FROM upload",
    ]
    for statement in statements:
        con.execute(statement)
    for name, sql in quality.view_sql().items():
        con.execute(f"CREATE VIEW {name} AS {sql}")
    return con
