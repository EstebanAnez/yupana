"""The weights behind negotiation_priority: defaults from metrics.yaml, sliders to change them."""

import streamlit as st

from engine.scores import default_weights
from ui import queries, text


def _default(name: str) -> int:
    return round(100 * default_weights()[name])


def current_weights() -> queries.Weights:
    return tuple(
        (name, st.session_state.get(f"weight_{name}", _default(name)) / 100)
        for name in default_weights()
    )


def _reset() -> None:
    for name in default_weights():
        st.session_state[f"weight_{name}"] = _default(name)


def weight_sliders() -> queries.Weights:
    with st.expander("Change what matters most", icon=":material/tune:"):
        columns = st.columns(3)
        for index, name in enumerate(default_weights()):
            columns[index % 3].slider(
                text.FACTORS[name], 0, 100, _default(name), step=5, format="%d%%",
                key=f"weight_{name}", persist_state="session",
            )  # fmt: skip
        with st.container(horizontal=True, vertical_alignment="center"):
            st.button("Reset weights", on_click=_reset)
            st.caption("Weights are scaled to add up to 100%. The table changes right away.")
    return current_weights()
