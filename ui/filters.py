"""The filter bar. Widgets are bound to the URL, so filters carry across pages and can be shared."""

import streamlit as st

from ui import data, queries, share

PERIODS = {3: "Last 3 months", 6: "Last 6 months", 12: "Last 12 months"}
EMPTY = {"buyer": [], "category": [], "vendor": [], "period": 12}

# Saved views: name -> filter values. Any other view can be kept by bookmarking its URL.
VIEWS = {
    "Everything": EMPTY,
    "Sensors, last 6 months": EMPTY | {"category": ["SENS"], "period": 6},
    "Castings and glass buyer group": EMPTY | {"buyer": ["N05"]},
    "Fasteners": EMPTY | {"category": ["FAST"]},
    "Wiring harnesses, last 3 months": EMPTY | {"category": ["HARN"], "period": 3},
}


def _apply_view():
    name = st.session_state.get("view")
    if name:
        for key, value in VIEWS[name].items():
            st.session_state[key] = value


def _leave_view():
    """A filter changed by hand, so the page no longer shows the saved view."""
    st.session_state["view"] = None


def clear():
    st.session_state["view"] = None
    for key, value in EMPTY.items():
        st.session_state[key] = value


def filter_bar(note: str = "", period: bool = True) -> queries.Filters:
    """Draw the bar and return the filters. `note` says what the filters apply to on this page.
    A page whose numbers no period changes leaves out the Period box (`period=False`)."""
    choices = data.load(queries.options)
    widths = [1.3, 1.2, 1.2, 1.5, 1] if period else [1.3, 1.2, 1.2, 1.5]
    columns = st.columns(widths, vertical_alignment="bottom")
    with columns[0]:
        st.selectbox(
            "Saved view", list(VIEWS), index=None, key="view", on_change=_apply_view,
            placeholder="Choose a saved view", persist_state="session",
        )  # fmt: skip
    picked = {}
    labels = (("buyer", "Buyer"), ("category", "Category"), ("vendor", "Supplier"))
    for column, (key, label) in zip(columns[1:4], labels, strict=True):
        names = choices[key]
        with column:
            picked[key] = st.multiselect(
                label, list(names), format_func=names.get, key=key, placeholder="All",
                bind="query-params", on_change=_leave_view,
            )  # fmt: skip
    months = st.session_state.get("period", EMPTY["period"])
    if period:
        with columns[4]:
            months = st.selectbox(
                "Period", list(PERIODS), index=2, format_func=PERIODS.get, key="period",
                bind="query-params", on_change=_leave_view,
            )  # fmt: skip

    active = [
        f"{label}: {', '.join(choices[key][k] for k in picked[key])}"
        for key, label in labels
        if picked[key]
    ]
    line = " · ".join([*active, PERIODS[months]] if period else active or ["All records"])
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.caption(f"Showing: {line}{' · ' + note if note else ''}", width="content")
        if active or (period and months != EMPTY["period"]):
            st.button("Clear", type="tertiary", on_click=clear, key="clear_filters")
        share.popover()
    return queries.Filters(
        tuple(picked["buyer"]), tuple(picked["category"]), tuple(picked["vendor"]), months
    )
