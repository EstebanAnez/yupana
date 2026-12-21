"""The weights behind negotiation_priority: defaults from metrics.yaml, sliders to change them."""

import streamlit as st

from engine.scores import default_weights
from ui import queries, text


def _default(name: str) -> int:
    return round(100 * default_weights()[name])


def current_weights() -> queries.Weights:
    """The sliders' weights. All sliders at zero rank nobody, so then the defaults count."""
    picked = {n: st.session_state.get(f"weight_{n}", _default(n)) for n in default_weights()}
    if not any(picked.values()):
        picked = {name: _default(name) for name in picked}
    return tuple((name, weight / 100) for name, weight in picked.items())


def are_custom() -> bool:
    return current_weights() != tuple((n, _default(n) / 100) for n in default_weights())


def _reset() -> None:
    for name in default_weights():
        st.session_state[f"weight_{name}"] = _default(name)


def weight_sliders() -> queries.Weights:
    with st.expander("Change what matters most", icon=":material/tune:"):
        columns = st.columns(3)
        for index, name in enumerate(default_weights()):
            columns[index % 3].slider(
                text.FACTORS[name], 0, 100, _default(name), step=5, format="%d%%",
                key=f"weight_{name}", bind="query-params", persist_state="session",
            )  # fmt: skip
        with st.container(horizontal=True, vertical_alignment="center"):
            st.button("Reset weights", on_click=_reset)
            if any(st.session_state[f"weight_{name}"] for name in default_weights()):
                st.caption("Weights are scaled to add up to 100%. The table changes right away.")
            else:
                st.caption("All weights are zero, so the default weights are used.")
    return current_weights()
