"""Streamlit side of the data: one shared read only connection and cached page queries."""

import threading
from collections.abc import Callable

import streamlit as st

from data import gen
from engine import db
from ui import queries

_FIRST_START = threading.Lock()  # one per server process, shared by every visitor


def _ready() -> bool:
    return (gen.RAW_DIR / "_meta.parquet").exists()  # written last by gen.write


def ensure_data() -> None:
    """A fresh clone or a cloud deployment has no data yet: generate it once.

    Visitors who arrive while it runs wait for the same run instead of starting their own. The
    database file is built in the same step, so the first page opens at normal speed.
    """
    if _ready():
        return
    with st.spinner("First start: generating the demo data, once. It takes a few seconds."):
        with _FIRST_START:
            if not _ready():
                gen.write(gen.default_as_of(), gen.RAW_DIR)
                db.build(gen.RAW_DIR)


def version() -> int:
    """Changes when the data is generated again, which clears every cached result."""
    return (gen.RAW_DIR / "_meta.parquet").stat().st_mtime_ns


@st.cache_resource(show_spinner=False)
def _connection(version: int):
    return db.connect(gen.RAW_DIR)


def connection():
    """A cursor of the shared connection. Each run needs its own, since runs are threads."""
    return _connection(version()).cursor()


@st.cache_data(show_spinner="Counting…")
def _run(name: str, version: int, args: tuple):
    return getattr(queries, name)(connection(), *args)


def load(page_query: Callable, *args):
    """Run a function of ui.queries, or return its cached result."""
    return _run(page_query.__name__, version(), args)
