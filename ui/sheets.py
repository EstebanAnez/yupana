"""Send to Sheets from the pages: run one action and say plainly what happened."""

from collections.abc import Callable

import streamlit as st

from sheets import client as sheets_client
from sheets import export


@st.cache_resource(show_spinner=False)
def _created() -> dict:
    """The workbook made by this server when no SHEETS_SPREADSHEET_ID is set, so it is made once."""
    return {}


def run(action: Callable) -> None:
    """`action(client, spreadsheet_id, share_with)` writes and returns the workbook."""
    try:
        client = sheets_client.connect()
    except sheets_client.NotSetUp as missing:
        st.info(str(missing), icon=":material/cloud_off:")
        return
    found = sheets_client.settings()
    made = _created()
    try:
        with st.spinner("Writing to Google Sheets…"):
            book = action(client, found.spreadsheet_id or made.get("id", ""), found.share_email)
    except Exception as error:  # Google's errors come in many types; all get a plain message
        st.warning(sheets_client.plain(error), icon=":material/error:")
        return
    if not found.spreadsheet_id:
        made["id"] = book.id
    st.success(f"Sent. [Open the workbook]({book.url})", icon=":material/check_circle:")


def send_table(title: str, frame, note: str) -> None:
    run(lambda client, key, email: export.send_table(client, title, frame, note, key, email))


def send_workbook(con) -> None:
    """Build or refresh the whole workbook: fix list, tracker, Scorecard and its Check tab."""
    run(lambda client, key, email: export.export(con, client, key, email))
