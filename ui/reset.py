"""Demo reset (docs/POLISH.md 5.7): one click puts the demo back to the start for the next
visitor. Statuses, owners, notes, scenarios and the tour live in the session; nothing else does."""

import streamlit as st

PREFIXES = ("take_", "wi_")  # the order drawer's Status, Owner and Note; every what-if widget
KEYS = ("tracker", "order_lines", "tour", "tour_drawer", "drawer", "yp_rows", "write_brief", "ask",
        "yp_your_turn")  # fmt: skip


def clear() -> None:
    state = st.session_state
    for key in [*KEYS, *state.get("yp_editors", ())]:
        state.pop(key, None)
    state.pop("yp_editors", None)
    for key in [k for k in state if str(k).startswith(PREFIXES)]:
        del state[key]
    state["wi_url_read"] = True  # the baseline, not the scenario of the link again
    state["tour_url_read"] = True  # nor the tour of the link
    st.query_params.pop("scenario", None)


def sidebar_button() -> None:
    if st.sidebar.button(
        "Reset demo",
        key="demo_reset",
        type="tertiary",
        icon=":material/restart_alt:",
        help="Statuses, notes and scenarios live in your session. One click puts the demo back to "
        "the start for the next visitor.",
    ):
        clear()
        st.switch_page("views/data_health.py")
