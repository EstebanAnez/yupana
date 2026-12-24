"""Settings and secrets: Streamlit secrets first, then the environment and the local .env file.

Streamlit Community Cloud keeps secrets in its own settings (read through st.secrets). On a laptop
they sit in .env. Nothing here prints or logs a value.
"""

import os
from collections.abc import Mapping

from dotenv import load_dotenv


def _streamlit_secrets() -> Mapping:
    """st.secrets, or nothing when there is no secrets file or no Streamlit."""
    try:
        import streamlit as st

        return st.secrets.to_dict() if st.secrets.load_if_toml_exists() else {}
    except Exception:  # a broken secrets file must not stop the app; .env still works
        return {}


def get(name: str, default: str = "") -> str:
    """One setting as text, stripped. Streamlit secrets win over the environment. An empty value
    counts as not set, as .streamlit/secrets.toml.example says, so the next source is used."""
    value = _streamlit_secrets().get(name)
    if value is None or isinstance(value, Mapping) or not str(value).strip():
        load_dotenv()
        value = os.environ.get(name, "")
    return str(value).strip() or default.strip()


# The workbook from the real Google run, shared view only. It is public, so it is not a secret:
# the README and the landing page link it too. SHEETS_VIEW_URL in the environment can change it.
SHEETS_VIEW_URL = "https://docs.google.com/spreadsheets/d/1pcqlPS4qgkyTPpqulTeF2psz5MkPAGhJRU0FW6Bz-s8/edit?usp=sharing"  # noqa: E501


def view_url() -> str:
    """The view-only link to the real workbook, offered where the app has no Google key."""
    return get("SHEETS_VIEW_URL", SHEETS_VIEW_URL)


def table(name: str) -> dict | None:
    """A whole table of Streamlit secrets, such as [gcp_service_account], or None."""
    value = _streamlit_secrets().get(name)
    return dict(value) if isinstance(value, Mapping) else None


# Prices of a model, in USD per million tokens, used for the time and cost line under an answer.
# gpt-5.4-mini: OpenAI's model page, https://developers.openai.com/api/docs/models/gpt-5.4-mini,
# checked Dec 21, 2026 (input 0.75, cached input 0.075, output 4.50). A price that cannot be
# confirmed is None, and the app then shows seconds and tokens only: it never guesses a price.
GPT_5_4_MINI_INPUT_USD_PER_M: float | None = 0.75
GPT_5_4_MINI_CACHED_INPUT_USD_PER_M: float | None = 0.075
GPT_5_4_MINI_OUTPUT_USD_PER_M: float | None = 4.50
PRICES_USD_PER_M: dict[str, tuple[float | None, float | None, float | None]] = {
    "gpt-5.4-mini": (
        GPT_5_4_MINI_INPUT_USD_PER_M,
        GPT_5_4_MINI_CACHED_INPUT_USD_PER_M,
        GPT_5_4_MINI_OUTPUT_USD_PER_M,
    ),
}  # Anthropic models are not listed: their prices were not checked, so no cost is shown
