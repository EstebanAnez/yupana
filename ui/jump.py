"""Jump to anything (docs/POLISH.md 5.2): one search in the sidebar over orders, PO lines and
suppliers. Choosing one opens its drawer on the page the visitor is on."""

import streamlit as st

from ui import data, queries

KEY = "jump"


def label(row) -> str:
    """ "Order 1000453 · Pallas SUV · starts Dec 30, 2026 · At risk": the group word, the id the
    visitor types, a few words, and the status word."""
    return f"{row.group} {row.id} · {row.words} · {row.status}"


def _choose(targets: dict[str, tuple]) -> None:
    chosen = st.session_state[KEY]
    if chosen in targets:
        st.session_state["drawer"] = targets[chosen]
    st.session_state[KEY] = None  # ready for the next search


def sidebar() -> None:
    found = data.load(queries.jump)
    labels = [label(row) for row in found.itertuples()]
    targets = dict(zip(labels, found["target"], strict=True))
    st.sidebar.selectbox(
        "Jump to anything",
        labels,
        index=None,
        key=KEY,
        placeholder="Order, PO or supplier",
        on_change=_choose,
        args=(targets,),
        help="Type an order, a PO number or a supplier. Choosing one opens its drawer. Press / "
        "to search from any page, and g h, g r or g a to open Data health, Supply risk or Analyst.",
    )
