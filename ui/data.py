"""Streamlit side of the data: one shared read only connection and cached page queries."""

import threading
from collections.abc import Callable
from pathlib import Path

import streamlit as st

from data import gen
from engine import config, db
from ui import brand, queries

_FIRST_START = threading.Lock()  # one per server process, shared by every visitor

# The code a cached result comes from. A deploy reloads changed code in the same process, and a
# result cached by the old code (a dict without a key the new page reads) must not be served.
CODE = [Path(queries.__file__), *sorted(Path(db.__file__).parent.glob("*.py")), config.METRICS_FILE]


def _ready() -> bool:
    return (gen.RAW_DIR / "_meta.parquet").exists()  # written last by gen.write


def ensure_data() -> None:
    """A fresh clone or a cloud deployment has no data yet: generate it once.

    Visitors who arrive while it runs wait for the same run instead of starting their own. The
    database file is built in the same step, so the first page opens at normal speed.
    """
    if _ready():
        return
    outline = st.empty()
    outline.html(brand.first_start())
    with _FIRST_START:
        if not _ready():
            gen.write(gen.default_as_of(), gen.RAW_DIR)
            db.build(gen.RAW_DIR)
    outline.empty()


def version() -> int:
    """Changes when the data is generated again, which clears every cached result."""
    return (gen.RAW_DIR / "_meta.parquet").stat().st_mtime_ns


def code() -> int:
    """Changes when the code behind the results changes, which also clears them."""
    return sum(path.stat().st_mtime_ns for path in CODE if path.exists())


@st.cache_resource(show_spinner=False)
def _connection(version: int, code: int):
    return db.connect(gen.RAW_DIR)


def connection():
    """A cursor of the shared connection. Each run needs its own, since runs are threads."""
    return _connection(version(), code()).cursor()


@st.cache_data(show_spinner="Counting…")
def _run(name: str, version: int, code: int, args: tuple):
    return getattr(queries, name)(connection(), *args)


def load(page_query: Callable, *args):
    """Run a function of ui.queries, or return its cached result."""
    return _run(page_query.__name__, version(), code(), args)
