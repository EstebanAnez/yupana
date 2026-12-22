"""Send to Sheets from the pages: run one action and say plainly what happened."""

import functools
from collections.abc import Callable

import streamlit as st

from data import gen
from engine import db
from sheets import client as sheets_client
from sheets import export, verify, xlsx
from ui import brand, data

XLSX_NAME = "kestrova-supply-chain.xlsx"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@functools.lru_cache(maxsize=1)
def _xlsx_for(version: int) -> bytes:
    """Built once per data version, on its own read only connection: it runs on its own thread."""
    con = db.connect(gen.RAW_DIR)
    try:
        return xlsx.write(con)
    finally:
        con.close()


def _xlsx() -> bytes:
    return _xlsx_for(data.version())


def download(key: str) -> None:
    """The same workbook as an .xlsx file. It is built when clicked, not when the page draws."""
    st.download_button("Download .xlsx", _xlsx, file_name=XLSX_NAME, mime=XLSX_TYPE, key=key,
                       icon=":material/download:", on_click="ignore")  # fmt: skip


@st.cache_resource(show_spinner=False)
def _created() -> dict:
    """The workbook made by this server when no SHEETS_SPREADSHEET_ID is set, so it is made once."""
    return {}


def run(action: Callable, offer_xlsx: bool = False):
    """`action(client, spreadsheet_id, share_with)` writes and returns the workbook, or None.

    With `offer_xlsx`, a failure also offers the same workbook as an .xlsx download.
    """
    try:
        client = sheets_client.connect()
    except sheets_client.NotSetUp as missing:
        st.info(str(missing), icon=":material/cloud_off:")
        if offer_xlsx:
            download("xlsx_not_set_up")
        return None
    found = sheets_client.settings()
    made = _created()
    try:
        with st.spinner("Writing to Google Sheets…"):
            book = action(client, found.spreadsheet_id or made.get("id", ""), found.share_email)
    except Exception as error:  # Google's errors come in many types; all get a plain message
        instead = "the .xlsx" if offer_xlsx else "the CSV"
        st.warning(sheets_client.plain(error, instead), icon=":material/error:")
        if offer_xlsx:
            download("xlsx_after_error")
        return None
    if not found.spreadsheet_id:
        made["id"] = book.id
    return book


def send_table(title: str, frame, note: str) -> None:
    book = run(lambda client, key, email: export.send_table(client, title, frame, note, key, email))
    if book is not None:
        st.toast(f"Sent to Sheets · tab Table {title} · [Open]({book.url})",
                 icon=":material/check_circle:", duration="long")  # fmt: skip


def send_scenario(orders, levers: str, cost: float) -> None:
    """The what-if scenario in the workbook's Scenario tab."""
    book = run(lambda client, key, email: export.send_scenario(client, orders, levers, cost, key,
                                                               email))  # fmt: skip
    if book is not None:
        st.toast(f"Sent to Sheets · tab {export.SCENARIO} · [Open]({book.url})",
                 icon=":material/check_circle:", duration="long")  # fmt: skip


def send_workbook(con) -> None:
    """Build or refresh the whole workbook: fix list, tracker, Scorecard and its Check tab."""
    counts = {}

    def build(client, key, email):
        book = export.export(con, client, key, email)
        counts["read back"] = verify.tally(book)  # reading the Check tab can fail like writing
        return book

    book = run(build, offer_xlsx=True)
    if book is not None:
        _ready(book.url, *counts["read back"])


@st.dialog("Workbook ready", width="medium")
def _ready(url: str, matching: int, total: int) -> None:
    """The handoff proves itself: every tab in one line, and the Check tab read back."""
    st.html(brand.steps(4))
    st.markdown(f"{len(export.ORDER)} tabs, built on live formulas. Edit a number and every "
                "total updates.")  # fmt: skip
    st.html(brand.tab_list([(tab, export.TAB_NOTES[tab]) for tab in export.ORDER]))
    words = f"Check tab: {matching} of {total} totals match the app"
    passed = total > 0 and matching == total
    badge = brand.verified(passed, checking="the Check tab") or brand.chip("needs_review")
    st.html(f'<div class="yp-panel" style="font-size:15px">{badge}&nbsp; {brand.e(words)}</div>')
    if not passed:
        st.caption("Run `uv run python -m sheets.verify` to list each total that differs.")
    with st.container(horizontal=True):
        st.link_button("Open in Google Sheets", url, type="primary", icon=":material/open_in_new:")
        download("xlsx_ready")
