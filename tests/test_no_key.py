"""The public demo with no model key: the secrets example pasted as it is, every value empty.

The whole demo path must still work: the tour, Data health, Supply risk with the what-if, the
saved Analyst answers and the .xlsx download. Typed questions get one calm line.
"""

import tomllib
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import settings
from ai import llm
from ai.saved import QUESTIONS as SUGGESTED
from ai.saved import SAYS_NO
from data import gen
from tests.conftest import DATES
from ui import limits, sheets, text, tour

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / ".streamlit" / "secrets.toml.example"


@pytest.fixture(scope="module")
def app_data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("app")
    gen.write(DATES[0], folder)
    return folder


@pytest.fixture
def app(app_data, monkeypatch):
    """The deploy with the example pasted unfilled: no key anywhere, the real llm.from_env."""
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_PROVIDER", "YUPANA_AS_OF"):
        monkeypatch.delenv(name, raising=False)
    pasted = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    monkeypatch.setattr(settings, "_streamlit_secrets", lambda: pasted)
    monkeypatch.setattr(gen, "RAW_DIR", app_data)
    return AppTest.from_file("../app.py", default_timeout=60)


def test_the_example_names_every_setting_and_holds_no_value(monkeypatch):
    pasted = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert all(value == "" for value in pasted.values()), "names only, no values"
    assert "gcp_service_account" not in pasted, "the Sheets table stays commented out"
    code = " ".join(p.read_text(encoding="utf-8") for folder in ("ai", "ui", "sheets", "data")
                    for p in (ROOT / folder).glob("*.py"))  # fmt: skip
    for name in pasted:
        assert name in code or name.startswith(("LLM_MODEL_", "OPENAI_", "ANTHROPIC_")), name
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(settings, "_streamlit_secrets", lambda: pasted)
    with pytest.raises(llm.NoKey):
        llm.from_env()


def test_the_whole_demo_path_works_without_a_key(app):
    app.query_params["tour"] = "1"
    app.run()
    assert not app.exception and gen.default_as_of() == gen.DEMO_AS_OF
    for label in ("Next: what breaks", "Next: ask why", "Next: hand off", "Finish tour"):
        next(b for b in app.button if b.label == label).click().run()
        assert not app.exception, label
    chat = app.session_state["chat"]
    assert chat[0].question == tour.ASK and chat[0].saved, "step 3 replayed the saved answer"

    app.switch_page("views/data_health.py").run()
    assert not app.exception and app.metric
    assert [e.label for e in app.expander if "own" in e.label] == ["Upload your own PO lines"]
    assert any("never stored, logged or sent to a language model" in c.value for c in app.caption)
    app.switch_page("views/supply_risk.py").run()
    assert not app.exception and app.metric
    slider = next(s for s in app.slider if s.key.startswith("wi_delay_"))
    slider.set_value(10).run()
    assert not app.exception
    said = " ".join(h.proto.body for h in app.get("html"))
    assert "Net:" in said and "at risk" in said, "the what-if sentence, from the engine"

    app.switch_page("views/analyst.py").run()
    app.get("button_group")[-1].set_value(SUGGESTED[1]).run()
    assert not app.exception and app.session_state["chat"][-1].saved
    shown = " ".join(h.proto.body for h in app.get("html"))
    assert text.SAVED_NO_CALL in shown
    for typed, kind in SAYS_NO.items():  # typed, not suggested: the saved replies that say no
        app.chat_input[0].set_value(typed).run()
        said = app.session_state["chat"][-1]
        assert not app.exception and said.kind == kind and said.saved
        assert app.info[-1].value == text.md(said.message)
        assert any(c.value.startswith("Saved answer: the model wrote this reply") for c in
                   app.caption)  # fmt: skip
        assert " ".join(h.proto.body for h in app.get("html")).count(text.SAVED_NO_CALL) >= 2
        refused = [c for c in app.caption if c.value == text.READ_ONLY]
        assert len(refused) == 1, "one fixed line, under the refusal only, not the question back"
    app.chat_input[0].set_value("Which supplier had the most late deliveries last quarter?").run()
    assert not app.exception and app.info[-1].value == limits.NO_KEY
    assert not app.error


def test_without_a_key_or_sheets_the_workbook_downloads_as_xlsx(app):
    app.run()
    next(b for b in app.button if b.label == "Send fix list to Sheets").click().run()
    assert not app.exception
    assert "Download .xlsx" in [b.label for b in app.get("download_button")]
    real = [b.proto for b in app.get("link_button") if "real workbook" in b.proto.label]
    assert [(b.label, b.url) for b in real] == [
        ("Open the real workbook (view only)", settings.SHEETS_VIEW_URL)
    ], "beside the download: the workbook from the real Google run"
    workbook = sheets._xlsx_for(-1)  # what the button builds when clicked
    assert workbook[:2] == b"PK" and len(workbook) > 10_000
