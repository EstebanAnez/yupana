"""Send to Sheets from the pages: run one action and say plainly what happened."""

import functools
from collections.abc import Callable

import streamlit as st

import settings
from data import gen
from engine import db
from sheets import client as sheets_client
from sheets import export, verify, xlsx
from ui import brand, data

XLSX_NAME = "kestrova-supply-chain.xlsx"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def typed() -> dict[str, list[str]]:
    """Owner, Status and Notes set in order drawers, by PO line key, for Open_PO_Exceptions.

    Every PO line of an order gets the order's values. When orders share a line, the order changed
    last sets Owner and Status, and the notes are joined, each after its order number.
    """
    tracker, lines = st.session_state.get("tracker", {}), st.session_state.get("order_lines", {})
    found: dict[str, list[str]] = {}
    for aufnr, entry in tracker.items():
        for key in lines.get(aufnr, []):
            note = f"Order {aufnr}: {entry['Notes']}" if entry.get("Notes") else ""
            notes = [n for n in (found.get(key, ["", "", ""])[2], note) if n]
            found[key] = [entry.get("Owner", ""), entry.get("Status", "Open"), "; ".join(notes)]
    return found


@functools.lru_cache(maxsize=4)
def _xlsx_for(version: int, people: tuple = ()) -> bytes:
    """Built once per data version and typed values, on its own read only connection: it runs
    on its own thread."""
    con = db.connect(gen.RAW_DIR)
    try:
        return xlsx.write(con, typed={key: list(values) for key, values in people})
    finally:
        con.close()


def download(key: str) -> None:
    """The same workbook as an .xlsx file. It is built when clicked, not when the page draws."""
    people = tuple(sorted((k, tuple(v)) for k, v in typed().items()))
    st.download_button("Download .xlsx", functools.partial(_xlsx_for, data.version(), people),
                       file_name=XLSX_NAME, mime=XLSX_TYPE, key=key, icon=":material/download:",
                       on_click="ignore")  # fmt: skip


def real_workbook(key: str) -> None:
    """Beside the .xlsx when this app has no Google key: the workbook from the real Google run."""
    st.link_button("Open the real workbook (view only)", settings.view_url(), key=key,
                   icon=":material/open_in_new:")  # fmt: skip


@st.cache_resource(show_spinner=False)
def _created() -> dict:
    """The workbook made by this server when no SHEETS_SPREADSHEET_ID is set, so it is made once."""
    return {}


NO_GOOGLE = {
    True: "This demo has no Google account connected, so the workbook comes as an .xlsx instead: "
    "the same tabs and live formulas, Check tab included.",
    False: "This demo has no Google account connected, so nothing goes to Google Sheets. "
    "Download CSV has the same rows.",
}


def run(action: Callable, offer_xlsx: bool = False):
    """`action(client, spreadsheet_id, share_with)` writes and returns the workbook, or None.

    With `offer_xlsx`, a failure also offers the same workbook as an .xlsx download.
    """
    try:
        client = sheets_client.connect()
    except sheets_client.NotSetUp as missing:
        # The live demo has no key on purpose: say so to a visitor, not how to set it up
        st.info(NO_GOOGLE[offer_xlsx] if not sheets_client.has_key() else str(missing),
                icon=":material/cloud_off:")  # fmt: skip
        if offer_xlsx:
            with st.container(horizontal=True):
                download("xlsx_not_set_up")
                if not sheets_client.has_key():
                    real_workbook("real_workbook_not_set_up")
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

    people = typed()

    def build(client, key, email):
        book = export.export(con, client, key, email, typed=people)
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
