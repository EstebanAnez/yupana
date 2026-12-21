"""How many questions may reach the model in the public demo (docs/DEPLOY.md, Analyst caps).

A question that reaches the model is a typed question, a follow up chip, a suggested question
without a saved answer, or a negotiation brief. Saved answers cost nothing and are never counted.
Each visitor's session has its own cap; a new tab or a reload starts it again. The daily cap is
shared by every visitor of this server process: st.cache_resource hands out one module level
count, which survives a cache clear, and it starts again at 0 each day.
"""

import threading
from datetime import date

import streamlit as st

import settings

SESSION_CAP = 15
DAILY_CAP = 300
OFF = "Typed questions are off in this deployment. The suggested Analyst questions still work."
MAX_CHARS = 300  # a question longer than this is a paste, and every retry would send it again
NO_KEY = (
    "This deployment has no model key, so only the suggested questions work here. Pick one below."
)


def _cap(name: str, default: int) -> int:
    """A cap from the settings. A missing or broken value keeps the default; 0 allows none."""
    try:
        return max(int(settings.get(name, str(default))), 0)
    except ValueError:
        return default


def session_cap() -> int:
    return _cap("ANALYST_SESSION_CAP", SESSION_CAP)


def daily_cap() -> int:
    return _cap("ANALYST_DAILY_CAP", DAILY_CAP)


# One per server process. Any visitor's browser can ask Streamlit to clear st.cache_resource, so
# the count lives here and the cached function only hands it out: a cleared cache gets it back.
_SHARED = {"lock": threading.Lock(), "day": None, "count": 0}


@st.cache_resource(show_spinner=False)
def _today() -> dict:
    """The count shared by every session, behind one lock."""
    return _SHARED


def used_today() -> int:
    shared = _today()
    with shared["lock"]:
        return shared["count"] if shared["day"] == date.today() else 0


def take() -> str:
    """Count one question to the model, or say which cap stops it. Empty text means go ahead."""
    asked = st.session_state.get("asked_model", 0)
    if not session_cap() or not daily_cap():
        return OFF
    if asked >= session_cap():
        cap = session_cap()
        return (
            f"{cap} of {cap} questions used in this session. The suggested Analyst questions "
            "still work."
        )
    shared = _today()
    with shared["lock"]:
        if shared["day"] != date.today():
            shared["day"], shared["count"] = date.today(), 0
        if shared["count"] >= daily_cap():
            return (
                f"{daily_cap()} of {daily_cap()} questions used today across the demo. The "
                "suggested Analyst questions still work; the rest return tomorrow."
            )
        shared["count"] += 1
    st.session_state["asked_model"] = asked + 1
    return ""
