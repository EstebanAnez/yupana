"""scripts/screenshots.py: a picture per page, and a demo answer that passes the app's checks."""

import importlib.util
from pathlib import Path

from ai import agent

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("screenshots", ROOT / "scripts/screenshots.py")
screenshots = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screenshots)


def test_every_page_has_a_picture():
    pages = {path.stem for path in (ROOT / "views").glob("*.py")}
    paths = {path.split("?")[0] for path, _ in screenshots.PICTURES.values()}
    assert len(paths) == len(pages) == 5
    assert {"supply_risk_drawer", "analyst_answer"} <= set(screenshots.PICTURES)


def test_the_demo_answer_keeps_its_lead_and_its_why(one_world):
    answer = agent.answer(screenshots.DEMO_QUESTION, one_world.con, screenshots.demo_model())
    assert answer.kind == "answer" and len(answer.rows) == 5
    lead = agent.lead(answer, agent.vendor_names(one_world.con))
    assert lead == (
        "5 at-risk orders next month: $11.9M value at risk, all waiting on Orisento; 2 also need "
        "parts from Arneses."
    )
    assert answer.explanation == f"{lead} {screenshots.DEMO_WHY}", "the filter refused the why"


def test_every_picture_in_the_readme_is_taken_by_the_script():
    import re

    shown = re.findall(r"docs/screenshots/(\w+)\.png", (ROOT / "README.md").read_text("utf-8"))
    assert set(shown) <= set(screenshots.PICTURES)
    assert {"analyst_answer", "sheets_dialog", "supply_risk_drawer"} <= set(shown)
