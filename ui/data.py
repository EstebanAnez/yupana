"""Streamlit side of the data: one shared read only connection and cached page queries."""

from collections.abc import Callable

import streamlit as st

from data import gen
from engine import db
from ui import queries


def ensure_data() -> None:
    """A fresh clone or a cloud deployment has no data yet, so generate it once."""
    if not (gen.RAW_DIR / "_meta.parquet").exists():
        with st.spinner("Generating the demo data…"):
            gen.write(gen.default_as_of(), gen.RAW_DIR)


def _version() -> int:
    """Changes when the data is generated again, which clears every cached result."""
    return (gen.RAW_DIR / "_meta.parquet").stat().st_mtime_ns


@st.cache_resource(show_spinner=False)
def _connection(version: int):
    return db.connect(gen.RAW_DIR)


def connection():
    """A cursor of the shared connection. Each run needs its own, since runs are threads."""
    return _connection(_version()).cursor()


@st.cache_data(show_spinner="Counting…")
def _run(name: str, version: int, args: tuple):
    return getattr(queries, name)(connection(), *args)


def load(page_query: Callable, *args):
    """Run a function of ui.queries, or return its cached result."""
    return _run(page_query.__name__, _version(), args)
