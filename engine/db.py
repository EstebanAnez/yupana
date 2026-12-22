"""DuckDB access: raw views as generated, clean_* views for metrics, and a read only connection."""

import hashlib
import os
import threading
import uuid
from contextlib import suppress
from pathlib import Path

import duckdb

from data.gen import RAW_DIR
from engine import metric_tables, quality
from engine.config import definitions, param

RAW_TABLES = (
    "LFA1 T024 MARA T023T EKKO EKPO EINA_EINE EKET EKBE MARD AFKO RESB QALS STD_COST PRICE_EVENTS"
).split()

# One build at a time inside a server process: sessions that start together wait for it. Other
# processes build into drafts of their own, and the first complete file renamed into place wins.
_BUILD = threading.Lock()
_LOCKDOWN = threading.Lock()  # one session at a time locks a shared database down

# Tables whose LIFNR must point at the golden record after duplicates are merged.
VENDOR_TABLES = ("EKKO", "EINA_EINE", "QALS", "PRICE_EVENTS")


def clean_view_sql() -> dict[str, str]:
    """Clean views keep every row. A flagged value is blanked and marked, never dropped."""
    views = {
        "clean_vendors": """
            SELECT LFA1.* FROM LFA1 JOIN dq_vendor_map m USING (LIFNR)
            WHERE LFA1.LIFNR = m.golden_LIFNR
        """,
        "clean_EKPO": """
            SELECT p.* REPLACE (CASE WHEN e.EBELN IS NULL THEN p.NETPR END AS NETPR),
                e.EBELN IS NOT NULL AS price_unit_error
            FROM EKPO p LEFT JOIN dq_price_unit_error e
                ON e.EBELN = p.EBELN AND e.EBELP = p.EBELP
        """,
        "clean_EKBE": """
            SELECT r.* REPLACE (CASE WHEN r.BUDAT >= k.BEDAT THEN r.BUDAT END AS BUDAT),
                r.BUDAT < k.BEDAT AS gr_before_po
            FROM EKBE r JOIN EKKO k USING (EBELN)
        """,
    }
    for table in RAW_TABLES:
        if table in VENDOR_TABLES:
            views[f"clean_{table}"] = f"""
                SELECT t.* REPLACE (m.golden_LIFNR AS LIFNR)
                FROM {table} t JOIN dq_vendor_map m ON m.LIFNR = t.LIFNR
            """
        elif table != "LFA1" and f"clean_{table}" not in views:
            views[f"clean_{table}"] = f"SELECT * FROM {table}"
    views["po_lines"] = """
        SELECT p.EBELN, p.EBELP, k.LIFNR, k.EKGRP, k.BEDAT, p.MATNR, p.MATKL, p.MENGE,
            p.NETPR / p.PEINH AS price, p.NETPR * p.MENGE / p.PEINH AS spend,
            p.KONNR, p.INFNR, p.price_unit_error
        FROM clean_EKPO p JOIN clean_EKKO k USING (EBELN) WHERE k.BSTYP = 'F'
    """
    # on_time, lead_time and days_late are NULL when a date is missing or not trustworthy.
    views["delivery_lines"] = f"""
        WITH receipts AS (
            SELECT EBELN, EBELP, sum(MENGE) AS received_qty,
                CASE WHEN NOT bool_or(gr_before_po) THEN max(BUDAT) END AS BUDAT
            FROM clean_EKBE WHERE VGABE = '1' GROUP BY EBELN, EBELP
        ), promises AS (
            SELECT EBELN, EBELP, max(EINDT) AS EINDT FROM clean_EKET GROUP BY EBELN, EBELP
        )
        SELECT l.EBELN, l.EBELP, l.LIFNR, l.EKGRP, l.MATNR, l.MATKL, l.BEDAT, s.EINDT, r.BUDAT,
            l.MENGE, r.received_qty,
            r.BUDAT <= s.EINDT AS on_time,
            r.received_qty >= {param("in_full", "min_received_share")} * l.MENGE AS in_full,
            r.BUDAT - l.BEDAT AS lead_time,
            r.BUDAT - s.EINDT AS days_late
        FROM po_lines l JOIN receipts r USING (EBELN, EBELP)
        LEFT JOIN promises s USING (EBELN, EBELP)
    """
    return views


def build(raw_dir: Path = RAW_DIR, answers: bool = True) -> Path:
    """Create the DuckDB file for the current data, if needed, and return its path.

    Raw tables are views over the parquet files. The clean views and the checks behind them are
    stored as computed tables, which makes every query 4 to 8 times faster. `answers` adds the ready
    made tables of engine/metric_tables.py that the AI analyst reads.

    The file name carries a hash of the engine code, the definitions and the data files, so a change
    makes a new file instead of touching one that a running app has open (Windows refuses that).

    Safe when several sessions or processes start at once: an existing file is always complete,
    since a build writes a draft of its own and renames it into place in one step, and it is reused.
    """
    raw_dir = Path(raw_dir).resolve()
    if not (raw_dir / "_meta.parquet").exists():
        raise FileNotFoundError(f"No data in {raw_dir}. Run: uv run python -m data.gen")
    files = {name: raw_dir / f"{name}.parquet" for name in (*RAW_TABLES, "_meta")}
    statements = [
        f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{file.as_posix()}')"
        for name, file in files.items()
    ]
    statements.append("CREATE MACRO as_of() AS (SELECT as_of FROM _meta)")
    for name, sql in {**quality.view_sql(), **clean_view_sql()}.items():
        statements.append(f"CREATE TABLE {name} AS {sql}")
    script = ";\n".join(statements)
    stamps = [(f.stat().st_mtime_ns, f.stat().st_size) for f in files.values()]
    code = [file.read_text(encoding="utf-8") for file in sorted(Path(__file__).parent.glob("*.py"))]
    key = f"{duckdb.__version__}{answers}{stamps}{script}{definitions()}{code}"
    digest = hashlib.sha256(key.encode()).hexdigest()[:12]
    path = raw_dir / f"yupana_{digest}.duckdb"
    if path.exists():
        return path
    with _BUILD:
        if not path.exists():  # another session may have built it while this one waited
            _write(path, script, answers)
    return path


def _write(path: Path, script: str, answers: bool) -> None:
    """Build into a draft no other build uses, then rename it into place in one step."""
    draft = path.with_name(f"{path.stem}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with duckdb.connect(str(draft)) as con:
            con.execute(f"BEGIN;\n{script};\nCOMMIT")
            if answers:
                metric_tables.create(con)
        try:
            os.replace(draft, path)
        except PermissionError:  # Windows: another process put the same file in place and has
            if not path.exists():  # it open, so that one is used
                raise
    finally:
        for leftover in (draft, draft.with_name(f"{draft.name}.wal")):
            with suppress(FileNotFoundError, PermissionError):
                leftover.unlink()
    for old in path.parent.glob("yupana_*.duckdb"):
        if old != path:
            with suppress(PermissionError, FileNotFoundError):  # still open in a running app
                old.unlink()


def connect(raw_dir: Path = RAW_DIR, answers: bool = True) -> duckdb.DuckDBPyConnection:
    """Read only connection. It can read the generated parquet files and nothing else on disk."""
    con = duckdb.connect(str(build(raw_dir, answers)), read_only=True)
    # DuckDB shares one database per file inside a process, so it may be locked down already, or
    # being locked down by a session that connected at the same moment.
    with _LOCKDOWN:
        if con.execute("SELECT current_setting('lock_configuration')").fetchall()[0][0]:
            return con
        con.execute("SET allowed_directories = [$dir]", {"dir": Path(raw_dir).resolve().as_posix()})
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
    return con
