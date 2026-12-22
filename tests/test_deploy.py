"""Deployment: a fresh server generates its data once, and settings come from the app's secrets."""

import subprocess
import threading
import time
import tomllib
from datetime import date
from pathlib import Path

import pytest

import settings
from data import gen
from ui import data

ROOT = Path(__file__).resolve().parent.parent


def test_first_start_generates_the_data_once_for_every_visitor(tmp_path, monkeypatch):
    runs = []

    def slow_write(as_of, folder):
        runs.append(as_of)
        time.sleep(0.2)  # long enough for the other visitors to arrive while it runs
        (folder / "_meta.parquet").write_bytes(b"done")

    monkeypatch.setattr(gen, "RAW_DIR", tmp_path)
    monkeypatch.setattr(gen, "write", slow_write)
    monkeypatch.setattr(data.db, "build", lambda folder: runs.append("build"))
    visitors = [threading.Thread(target=data.ensure_data) for _ in range(5)]
    for visitor in visitors:
        visitor.start()
    for visitor in visitors:
        visitor.join()
    data.ensure_data()  # a later visitor finds the data and starts nothing
    assert len(runs) == 2 and runs[1] == "build"


def test_existing_data_is_left_alone(tmp_path, monkeypatch):
    (tmp_path / "_meta.parquet").write_bytes(b"done")
    monkeypatch.setattr(gen, "RAW_DIR", tmp_path)
    monkeypatch.setattr(gen, "write", lambda *args: (_ for _ in ()).throw(AssertionError))
    data.ensure_data()


def test_the_data_date_comes_from_secrets_or_the_environment_else_the_demo_date(monkeypatch):
    monkeypatch.delenv("YUPANA_AS_OF", raising=False)
    assert gen.default_as_of() == gen.DEMO_AS_OF == date(2026, 12, 20)
    monkeypatch.setenv("YUPANA_AS_OF", "2027-01-02")
    assert gen.default_as_of() == date(2027, 1, 2)
    monkeypatch.setattr(settings, "_streamlit_secrets", lambda: {"YUPANA_AS_OF": "2026-12-27"})
    assert gen.default_as_of() == date(2026, 12, 27), "the app's secrets win"


def test_community_cloud_installs_from_the_lock_file():
    """It reads uv.lock before requirements.txt or pyproject.toml, so the lock must be in git and
    match pyproject, and a Python it offers must be allowed."""
    tracked = subprocess.run(
        ["git", "ls-files", "uv.lock", "requirements.txt", "Pipfile", "environment.yml"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert tracked == ["uv.lock"]
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert lock["requires-python"] == project["requires-python"] == ">=3.12"
    locked = {package["name"] for package in lock["package"]}
    wanted = {name.split(">")[0].split("=")[0].split("[")[0] for name in project["dependencies"]}
    assert wanted <= locked


def test_a_plain_uv_sync_installs_the_app_without_the_dev_tools():
    """Community Cloud runs a plain uv sync: pytest, ruff and Playwright stay in the dev group,
    which only `uv sync --group dev` installs, as CI and scripts/check.sh do."""
    settings_ = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert settings_["tool"]["uv"]["default-groups"] == []
    dev = {name.split(">")[0] for name in settings_["dependency-groups"]["dev"]}
    assert {"pytest", "ruff", "playwright"} <= dev
    runtime = " ".join(settings_["project"]["dependencies"])
    assert not any(tool in runtime for tool in ("pytest", "ruff", "playwright"))
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    project = next(p for p in lock["package"] if p["name"] == "yupana")
    assert project["default-groups"] == [], "run uv lock after changing pyproject.toml"
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "uv sync --locked --group dev" in ci
    check = (ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
    assert "uv run --group dev pytest" in check and "uv run --group dev ruff" in check


def test_first_start_shows_the_page_outline_and_the_loader(tmp_path, monkeypatch):
    """Design 10, 6: not a blank page. The outline goes away once the data is there."""
    from streamlit.testing.v1 import AppTest

    def write(as_of, folder):
        (folder / "_meta.parquet").write_bytes(b"done")

    def first_page():
        import streamlit as st

        from ui import data

        data.ensure_data()
        st.markdown("ready")

    monkeypatch.setattr(gen, "RAW_DIR", tmp_path)
    monkeypatch.setattr(gen, "write", write)
    monkeypatch.setattr(data.db, "build", lambda folder: None)
    shown = []
    real = data.brand.first_start

    def record():
        shown.append(real())
        return shown[-1]

    monkeypatch.setattr(data.brand, "first_start", record)
    app = AppTest.from_function(first_page, default_timeout=60).run()  # a cold worker imports
    assert not app.exception and app.markdown[0].value == "ready"
    assert shown and "Building the demo data" in shown[0] and "yp-skeleton" in shown[0]
    assert "About 5 seconds" in shown[0] and "yp-loader-mark" in shown[0]
    assert not [h for h in app.get("html") if "Building the demo data" in h.proto.body]


def test_every_runtime_dependency_is_imported_by_the_app_or_needed_by_one_that_is():
    """The deploy installs these. Anything only scripts, data generation by hand or tests need
    belongs in the dev group, and a package nothing imports does not belong at all."""
    import re

    root = Path(__file__).resolve().parent.parent
    needed = tomllib.loads((root / "pyproject.toml").read_text())["project"]["dependencies"]
    names = {re.split(r"[<>=!~\[ ]", d)[0].lower() for d in needed}
    imports = {"pyyaml": "yaml", "python-dotenv": "dotenv"}
    indirect = {"pyarrow": "pandas writes parquet", "google-auth": "gspread signs in with it"}
    code = subprocess.run(
        ["git", "grep", "-h", "-E", r"^\s*(import|from) \w+", "--", "*.py", ":!tests", ":!scripts"],
        cwd=root, capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    used = set(re.findall(r"^\s*(?:import|from) (\w+)", code, re.M))
    unused = [n for n in names if n not in indirect and imports.get(n, n) not in used]
    assert not unused


@pytest.mark.parametrize("pinned", ["2026-13-01", "Dec 20", "tomorrow"])
def test_a_data_date_that_is_no_date_falls_back_to_the_demo_date_with_one_warning(
    monkeypatch, caplog, pinned
):
    monkeypatch.setenv("YUPANA_AS_OF", pinned)
    with caplog.at_level("WARNING", logger="data.gen"):
        assert gen.default_as_of() == gen.DEMO_AS_OF
    warned = [r for r in caplog.records if r.levelname == "WARNING"]
    assert len(warned) == 1 and pinned in warned[0].getMessage()
    assert "2026-12-20" in warned[0].getMessage()


def test_the_backup_host_runs_the_same_app_with_uv_and_holds_no_secret():
    """render.yaml (docs/BACKUP_HOST.md): the lock, the start command, a key Render asks for."""
    import yaml

    root = Path(__file__).resolve().parent.parent
    (service,) = yaml.safe_load((root / "render.yaml").read_text(encoding="utf-8"))["services"]
    assert service["type"] == "web" and service["runtime"] == "python"
    assert service["buildCommand"] == "uv sync --locked --no-dev"
    assert service["startCommand"].endswith(
        "streamlit run app.py --server.port $PORT --server.address 0.0.0.0"
    )
    assert service["startCommand"].startswith("uv run")
    env = {item["key"]: item for item in service["envVars"]}
    assert env["OPENAI_API_KEY"] == {"key": "OPENAI_API_KEY", "sync": False}
    assert env["YUPANA_AS_OF"]["value"] == "2026-12-20"
    assert env["PYTHON_VERSION"]["value"].startswith("3.12.")
    assert not [k for k in env if k != "OPENAI_API_KEY" and "KEY" in k]
