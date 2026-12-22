"""Check your own export: the four Data health checks on a CSV of PO lines a visitor uploads.

The file is read from memory into an in-memory DuckDB database that lives only for one check.
Nothing is written to disk, logged, cached or sent to a language model. The checks are the same SQL
as on the demo data (engine/quality.py), over raw views built from the file.
"""

import io

import duckdb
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


def read(data: bytes) -> pd.DataFrame:
    """The PO lines in an uploaded CSV, or UploadError with one plain line saying what is wrong."""
    if len(data) > MAX_BYTES:
        raise UploadError(f"The file is {len(data) / 1024 / 1024:.1f} MB; the limit is 5 MB.")
    if not data.strip():
        raise UploadError("The file is empty. Start from the template.")
    try:
        frame = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False,
                            encoding="utf-8-sig")  # fmt: skip
    except (pd.errors.ParserError, UnicodeDecodeError, pd.errors.EmptyDataError):
        raise UploadError(
            "This is not a CSV file Yupana can read. Start from the template."
        ) from None
    frame.columns = [str(c).strip().upper() for c in frame.columns]
    missing = [c for c in COLUMNS if c not in frame.columns]
    if missing:
        raise UploadError(f"Missing columns: {', '.join(missing)}. The template has all of them.")
    frame = frame[list(COLUMNS)].apply(lambda column: column.str.strip())
    if frame.empty:
        raise UploadError("The file has the columns but no PO lines.")
    for name in [c for c in COLUMNS if c not in OPTIONAL]:
        if (frame[name] == "").any():
            raise UploadError(f"{name} is empty in {int((frame[name] == '').sum())} rows.")
    for name in NUMBERS:
        values = pd.to_numeric(frame[name], errors="coerce")
        if values.isna().any():
            raise UploadError(f"{name} holds something that is not a number.")
        frame[name] = values
    if (frame["PEINH"] <= 0).any():
        raise UploadError("PEINH must be above 0: it is the quantity the price is for.")
    for name in DATES:
        values = pd.to_datetime(frame[name].replace("", None), format="%Y-%m-%d", errors="coerce")
        if (values.isna() & (frame[name] != "")).any():
            raise UploadError(f"{name} holds a date that is not like 2026-12-20.")
        frame[name] = values
    repeated = frame.duplicated(["EBELN", "EBELP"]).sum()
    if repeated:
        raise UploadError(f"One row per PO line: EBELN and EBELP repeat in {repeated} rows.")
    frame["EBELP"] = pd.to_numeric(frame["EBELP"], errors="coerce")
    if frame["EBELP"].isna().any():
        raise UploadError("EBELP holds something that is not a number.")
    return frame


def connect(lines: pd.DataFrame) -> duckdb.DuckDBPyConnection:
    """An in-memory database with the raw SAP views the checks read, built from the PO lines.
    The data date is the latest date in the file."""
    con = duckdb.connect(":memory:")
    con.register("upload", lines)
    statements = [
        "CREATE TABLE _meta AS SELECT greatest(max(BEDAT), max(BUDAT))::DATE AS as_of FROM upload",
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
