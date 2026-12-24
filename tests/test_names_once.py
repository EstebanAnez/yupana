"""A supplier is named once in a sentence, in every template, for every supplier in the data.

Live, Dec 23: "10 suppliers in the last 12 months, starting with Orisento at Orisento Sensing Co.,
Ltd." The earlier fix covered one template ("Arneses at Arneses ..."). This runs every sentence
that names a supplier over every supplier name, and every saved run replayed on today's code, and
fails on "X at X..." or on a name said twice within 8 words.
"""

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from ai import agent, saved
from ai.plan import Plan
from ui import drawers, sentences, text, tour

ROOT = Path(__file__).resolve().parent.parent
NEAR = 8  # words


@pytest.fixture(scope="module")
def con(one_world):
    return one_world.con


@pytest.fixture(scope="module")
def names(con):
    """Every supplier name in the data: the raw vendor master, duplicate records included."""
    found = sorted({name for (name,) in con.sql("SELECT NAME1 FROM LFA1").fetchall()})
    assert len(found) > 40
    return found


def doubled(words: str, vendors: list[str]) -> str:
    """What is said twice, or "" when every supplier is named once.

    Full names are matched first, then their short names (the first word) where they stand alone.
    Two different records that share a short name (a supplier entered twice) are two names."""
    found = []  # (word position, key, the name as written)
    rest = words
    for name in sorted(set(vendors), key=len, reverse=True):
        for match in re.finditer(re.escape(name), rest):
            found.append((len(rest[: match.start()].split()), name.lower(), name))
        rest = rest.replace(name, "#" * len(name))
    shorts: dict[str, set[str]] = {}
    for name in vendors:
        shorts.setdefault(text.short_name(name).lower(), set()).add(name.lower())
    for short in shorts:
        for match in re.finditer(rf"(?<![\w#]){re.escape(short)}(?![\w#])", rest, re.IGNORECASE):
            found.append((len(rest[: match.start()].split()), ("short", short), match.group()))
    found.sort(key=lambda f: f[0])
    for i, (at, key, said) in enumerate(found):
        for later, other, again in found[i + 1 :]:
            if later - at > NEAR:
                break
            same = key == other
            if isinstance(key, tuple) != isinstance(other, tuple):  # a short name and a full one
                short, full = (key, other) if isinstance(key, tuple) else (other, key)
                same = full in shorts[short[1]]
            if same:
                return f"{said!r} and {again!r} within {later - at} words"
    at_x = re.search(r"\b([A-Z][\w&.-]*) at \1\b", words, re.IGNORECASE)
    return f"{at_x.group(0)!r}" if at_x else ""


def test_the_check_catches_the_live_sentence_and_lets_two_records_pass():
    vendors = ["Orisento Sensing Co., Ltd.", "Halvorsen Castworks Inc.", "HALVORSEN CASTWORKS, INC"]
    live = (
        "10 suppliers in the last 12 months, starting with Orisento at Orisento Sensing Co., Ltd."
    )
    assert doubled(live, vendors)
    assert doubled("5 orders, led by Orisento at $2.6M, all waiting on Orisento.", vendors)
    assert not doubled("10 suppliers, starting with Orisento Sensing Co., Ltd.", vendors)
    assert not doubled("2 records: Halvorsen Castworks Inc. and HALVORSEN CASTWORKS, INC.", vendors)
    assert not doubled("All wait on Orisento. " + "word " * 9 + "Orisento again.", vendors)


def _plan(columns, headline, period="last 12 months") -> Plan:
    return Plan(action="answer", metrics=["spend"], filters=[], group_by="", period=period,
                sql="SELECT 1", columns=[{"name": n, "label": n.replace("_", " ").capitalize(),
                                          "unit": u} for n, u in columns],
                headlines=[headline] if headline else [], message="", follow_ups=[])  # fmt: skip


def _answer(rows: pd.DataFrame, columns, headline, period="last 12 months") -> agent.Answer:
    return agent.Answer("q", "answer", plan=_plan(columns, headline, period), rows=rows)


def each_sentence(result: agent.Answer, vendors: list[str]) -> list[str]:
    """The engine's sentence and the model's why, each on its own: a name in one and again at the
    start of the next is two sentences, as in "...all waiting on Orisento. Each is exposed by
    Orisento delays..." (the tour's saved answer)."""
    return [agent.lead(result, vendors), result.why or ""]


def leads(name: str, others: list[str]) -> list[str]:
    """agent.lead in each of its shapes, with `name` in the first row."""
    vendors = [name, *others]
    spend = [9e6, 5e6, 2e6]
    out = []
    first_name = {"label": "Top supplier", "column": "vendor_name", "how": "first"}
    by_spend = {"label": "Top spend", "column": "spend", "how": "first"}
    total = {"label": "Spend", "column": "spend", "how": "sum"}
    suppliers = pd.DataFrame({"vendor_name": vendors, "spend": spend})
    columns = [("vendor_name", "text"), ("spend", "usd")]
    for headline in (first_name, by_spend, total, None):
        out.append(agent.lead(_answer(suppliers, columns, headline), vendors))
        out.append(agent.lead(_answer(suppliers.head(1), columns, headline), vendors))
    orders = pd.DataFrame({"AUFNR": ["1000453", "1000463", "1000470"],
                           "supplier": [name] * 3, "value_at_risk": spend})  # fmt: skip
    columns = [("AUFNR", "text"), ("supplier", "text"), ("value_at_risk", "usd")]
    count = {"label": "At-risk orders", "column": "AUFNR", "how": "count"}
    for headline in (
        count,
        {"label": "Largest", "column": "value_at_risk", "how": "first"},
        {"label": "Value at risk", "column": "value_at_risk", "how": "sum"},
    ):
        out.append(agent.lead(_answer(orders, columns, headline, "next month"), vendors))
    return out


def page_sentences(name: str) -> list[str]:
    """The page, tour and drawer sentences that name a supplier."""
    orders = pd.DataFrame({"suppliers": [[name], [name], ["Other Co."]]})
    delivery = pd.DataFrame({"vendor_name": [name], "LIFNR": ["100633"],
                             "why": [text.REASONS["late_supplier"]], "on_time_before": [0.95],
                             "on_time_recent": [0.7]})  # fmt: skip
    risk = {"orders": orders, "orders_in_horizon": 68, "value_at_risk": 11.9e6,
            "delivery": delivery}  # fmt: skip
    ranked = pd.DataFrame({"vendor_name": [name], "score": [74.6],
                           "reasons": ["No contract, rising prices"]})  # fmt: skip
    facts = {"orders": 3, "in_horizon": 68, "days": 30, "value": 11.9e6, "main": name,
             "waiting": 2, "lifnr": "100633", "brief_facts": 9, "sheets_missing": "no key",
             "tabs": 11}  # fmt: skip
    part = SimpleNamespace(short_qty=29, need=44, component="Front radar module", vendor_name=name,
                           open_qty=40, next_promised=pd.Timestamp("2027-01-15"),
                           next_expected=pd.Timestamp("2027-01-20"), usual_delay=5)  # fmt: skip
    return [
        sentences.supply_risk(risk, 30, 0.965)[0],
        sentences.suppliers(ranked)[0],
        tour._find(facts),
        tour._hand_off(facts),
        tour._hand_off_head(facts),
        drawers._shortage_sentence(part),
        drawers._shortage_sentence(SimpleNamespace(**{**vars(part), "open_qty": 0})),
    ]


def test_every_template_names_each_supplier_once(names):
    problems = []
    for name in names:
        others = [n for n in names if text.short_name(n) != text.short_name(name)][:2]
        for words in leads(name, others) + page_sentences(name):
            if found := doubled(words.replace("**", ""), names):
                problems.append(f"{found}: {words}")
    assert not problems, f"{len(problems)} sentences, first: {problems[:3]}"


def saved_runs() -> list[tuple[str, dict]]:
    """Every eval run that kept its plan, in the current plan format."""
    runs = []
    for file in sorted((ROOT / "eval").glob("*results*.json")):
        for run, entries in json.loads(file.read_text(encoding="utf-8")).get("runs", {}).items():
            for entry in entries:
                try:
                    Plan.model_validate(entry.get("plan"))
                except ValueError:
                    continue  # no plan, or one written in an older format
                runs.append((f"{file.name} {run} {entry['id']}", entry))
    return runs


def test_every_saved_run_names_each_supplier_once(con, names):
    problems = []
    for question, entry in saved.load().items():
        result = saved.replay(entry, con)
        for words in each_sentence(result, names) if result.kind == "answer" else []:
            if found := doubled(words, names):
                problems.append(f"demo {question!r}: {found}: {words}")
    runs = saved_runs()
    assert len(runs) > 90
    for where, entry in runs:
        result = agent.answer(entry["question"], con, saved.Replay({"plan": entry["plan"]}), None,
                              lambda step: None, explain=False)  # fmt: skip
        if result.kind == "answer" and (found := doubled(agent.lead(result, names), names)):
            problems.append(f"{where}: {found}: {agent.lead(result, names)}")
    assert not problems, problems
