"""Deployment: a fresh server generates its data once, and settings come from the app's secrets."""

import subprocess
import threading
import time
import tomllib
from datetime import date
from pathlib import Path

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


def test_the_data_date_can_be_pinned_in_the_apps_secrets(monkeypatch):
    monkeypatch.delenv("YUPANA_AS_OF", raising=False)
    assert gen.default_as_of() == date.today()
    monkeypatch.setattr(settings, "_streamlit_secrets", lambda: {"YUPANA_AS_OF": "2026-12-20"})
    assert gen.default_as_of() == date(2026, 12, 20)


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
