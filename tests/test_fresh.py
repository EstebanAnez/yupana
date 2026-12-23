"""After a deploy the server drops its old modules, so new pages never run on old code."""

from pathlib import Path

from ui import fresh

LOADED = {"ui.parts": 1, "ui": 1, "engine.quality": 1, "data.gen": 1, "pandas": 1, "uiextra": 1}
OURS = {"ui.parts", "ui", "engine.quality", "data.gen"}


def code(seconds: float) -> tuple:
    return (("ui/parts.py", int(seconds * 1e9)), ("engine/quality.py", int(seconds * 1e9) - 5))


def test_a_server_started_before_its_code_changed_drops_our_modules_on_its_first_run():
    """Community Cloud: the process ran for hours, then a push was pulled while nobody visited."""
    modules = dict(LOADED)
    assert set(fresh.drop_stale({}, code(2000), began=1000, modules=modules)) == OURS
    assert set(modules) == {"pandas", "uiextra"}, "only the project's modules"


def test_a_process_newer_than_its_code_keeps_its_modules():
    """A test run or a fresh server: what it loaded is what is on disk."""
    for began in (3000, None):  # None: the start time is not known, as on Windows
        modules = dict(LOADED)
        assert fresh.drop_stale({}, code(2000), began=began, modules=modules) == []
        assert modules == LOADED


def test_later_runs_drop_them_when_the_code_changes_and_only_then():
    seen, modules = {}, dict(LOADED)
    fresh.drop_stale(seen, code(2000), began=3000, modules=modules)
    assert fresh.drop_stale(seen, code(2000), began=3000, modules=modules) == []
    assert set(fresh.drop_stale(seen, code(4000), began=3000, modules=modules)) == OURS
    assert fresh.drop_stale(seen, code(4000), began=3000, modules=dict(LOADED)) == []


def test_the_stamp_covers_the_code_the_pages_import_and_the_definitions():
    names = {Path(name).as_posix() for name, _ in fresh.stamp()}
    root = fresh.ROOT.as_posix()
    for part in ("ui/parts.py", "ui/queries.py", "engine/quality.py", "ai/llm.py",
                 "views/data_health.py", "data/metrics.yaml"):  # fmt: skip
        assert f"{root}/{part}" in names


def test_app_checks_before_it_imports_anything_else_of_ours():
    source = (fresh.ROOT / "app.py").read_text(encoding="utf-8")
    assert source.index("fresh.drop_stale(") < source.index("from ui import brand")


def test_the_start_time_is_in_the_past_where_it_can_be_read():
    import time

    began = fresh.started()  # Linux reads /proc; elsewhere it is not known
    assert began is None or 0 < began <= time.time() + 1
