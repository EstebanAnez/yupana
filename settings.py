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
    """One setting as text, stripped. Streamlit secrets win over the environment."""
    value = _streamlit_secrets().get(name)
    if value is None or isinstance(value, Mapping):
        load_dotenv()
        value = os.environ.get(name, default)
    return str(value).strip()


def table(name: str) -> dict | None:
    """A whole table of Streamlit secrets, such as [gcp_service_account], or None."""
    value = _streamlit_secrets().get(name)
    return dict(value) if isinstance(value, Mapping) else None
