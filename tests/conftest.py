"""Shared fixtures: generated worlds for a few dates, and tiny hand built ones."""

import json
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import cached_property
from pathlib import Path

import duckdb
import pandas as pd
import pytest

import settings
from data import gen
from engine import db, risk

# Month and year boundaries are where data that moves with the calendar would break.
DATES = [date(2026, 12, 20), date(2026, 12, 27), date(2027, 1, 2), date(2027, 2, 1)]
# Every setting .env can hold. A test starts with none of them in the environment.
SETTINGS = re.findall(r"^([A-Z_]+)=", Path(".env.example").read_text(encoding="utf-8"), re.M)

# Tests never read .env, also not in fixtures that run before the ones below: those would load
# the laptop's real keys into the environment for every later test (seen with a Sheets key).
settings.load_dotenv = lambda: None


@pytest.fixture(autouse=True)
def no_local_secrets(monkeypatch, tmp_path):
    """Tests never read .env, .streamlit/secrets.toml or a key in credentials/: only what a test
    sets counts. A laptop set up for Google Sheets has a key file at the default path, and the
    environment of the shell that started pytest may hold real keys."""
    from sheets import client

    monkeypatch.setattr(settings, "load_dotenv", lambda: None)
    monkeypatch.setattr(settings, "_streamlit_secrets", lambda: {})
    monkeypatch.setattr(client, "DEFAULT_KEY_FILE", str(tmp_path / "no_key.json"))
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)


def pytest_collection_modifyitems(items):
    """Keep tests that share generated data on one parallel worker, so it is built once."""
    for item in items:
        call = getattr(item, "callspec", None)
        if call and "world" in call.params:
            item.add_marker(pytest.mark.xdist_group(str(call.params["world"])))
        elif "app" in item.fixturenames:
            item.add_marker(pytest.mark.xdist_group("app"))
        elif "one_world" in item.fixturenames and "tiny" not in item.fixturenames:
            item.add_marker(pytest.mark.xdist_group("one_world"))


@dataclass
class World:
    as_of: date
    raw_dir: Path
    con: duckdb.DuckDBPyConnection
    planted: dict
    tables: dict = field(repr=False)

    @cached_property
    def order_risk(self) -> pd.DataFrame:
        return risk.production_order_risk(self.con)

    @cached_property
    def risk_summary(self) -> pd.DataFrame:
        return risk.risk_summary(self.con, self.order_risk)


def make_world(as_of: date, folder: Path) -> World:
    tables = gen.write(as_of, folder)
    planted = json.loads((folder / "_planted.json").read_text(encoding="utf-8"))
    return World(as_of, folder, db.connect(folder), planted, tables)


@pytest.fixture(scope="session", params=DATES, ids=str)
def world(request, tmp_path_factory) -> World:
    """Generated data for each test date. Every test that uses it runs once per date."""
    made = make_world(request.param, tmp_path_factory.mktemp("raw"))
    yield made
    made.con.close()


@pytest.fixture(scope="session")
def one_world(tmp_path_factory) -> World:
    made = make_world(DATES[0], tmp_path_factory.mktemp("raw"))
    yield made
    made.con.close()


TODAY = date(2026, 6, 15)


def day(offset: int) -> date:
    return TODAY + timedelta(days=offset)


@pytest.fixture
def tiny(one_world, tmp_path):
    """Build a small dataset by hand: tiny(EKKO=[{...}], ...). Tables not given stay empty."""
    connections = []

    def build(**rows):
        with duckdb.connect() as con:
            for table in db.RAW_TABLES:
                source = (one_world.raw_dir / f"{table}.parquet").as_posix()
                con.execute(f"CREATE TABLE {table} AS FROM read_parquet('{source}') LIMIT 0")
                for row in rows.get(table, []):
                    names = ", ".join(row)
                    marks = ", ".join("?" for _ in row)
                    con.execute(
                        f"INSERT INTO {table} ({names}) VALUES ({marks})", list(row.values())
                    )
                target = (tmp_path / f"{table}.parquet").as_posix()
                con.execute(f"COPY {table} TO '{target}' (FORMAT parquet)")
        meta = pd.DataFrame({"as_of": [TODAY], "seed": [0]})
        meta.to_parquet(tmp_path / "_meta.parquet", index=False)
        connections.append(db.connect(tmp_path, answers=False))
        return connections[-1]

    yield build
    for con in connections:
        con.close()
