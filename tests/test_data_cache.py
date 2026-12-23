"""Cached page results last as long as the data and the code that computed them."""

import os

from ui import data


def test_a_result_cached_by_older_code_is_not_served(monkeypatch, tmp_path):
    """Community Cloud reloads changed code in the same process on a push. A result cached by the
    old code once lacked a key the new page read, and Data health showed a KeyError."""
    source = tmp_path / "queries.py"
    source.write_text("old", encoding="utf-8")
    monkeypatch.setattr(data, "CODE", [source])
    monkeypatch.setattr(data, "version", lambda: 1)
    monkeypatch.setattr(data, "connection", lambda: None)
    runs = []

    def page_query(con):
        runs.append(con)
        return {"run": len(runs)}

    monkeypatch.setattr(data.queries, "page_query", page_query, raising=False)
    data._run.clear()
    assert data.load(page_query) == data.load(page_query) == {"run": 1}, "cached while unchanged"
    later = source.stat().st_mtime_ns + 1_000_000_000
    os.utime(source, ns=(later, later))  # a deploy writes the file again
    assert data.load(page_query) == {"run": 2}
    data._run.clear()


def test_the_code_stamp_covers_the_queries_the_engine_and_the_definitions():
    names = {path.name for path in data.CODE}
    assert {"queries.py", "quality.py", "risk.py", "metrics.py", "metrics.yaml"} <= names
    assert all(path.exists() for path in data.CODE)
