"""One way to run a SELECT, so every result can show how it was calculated."""

import textwrap

import pandas as pd
from duckdb import DuckDBPyConnection


def query(con: DuckDBPyConnection, sql: str) -> pd.DataFrame:
    """Run a SELECT. The result carries its SQL in attrs["sql"]."""
    result = con.execute(sql).df()
    result.attrs["sql"] = textwrap.dedent(sql).strip()
    return result
