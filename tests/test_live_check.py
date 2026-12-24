"""The live check: a workflow that walks the deployed demo every 6 hours, needing no secrets."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "live-check.yml"
SMOKE = ROOT / "scripts" / "smoke_live.py"


def test_it_runs_every_6_hours_by_hand_and_5_minutes_after_each_push():
    flow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    when = flow[True]  # YAML reads the key "on" as true
    assert when["schedule"] == [{"cron": "17 */6 * * *"}]
    assert "workflow_dispatch" in when and when["push"] == {"branches": ["main"]}
    steps = flow["jobs"]["smoke"]["steps"]
    wait = next(s for s in steps if "redeploy" in s.get("name", ""))
    assert wait["run"] == "sleep 300" and wait["if"] == "github.event_name == 'push'"
    assert any(s.get("run") == "uv run python scripts/smoke_live.py --out smoke" for s in steps)


def test_it_keeps_chromium_between_runs_and_has_time_for_a_slow_mirror():
    """Dec 24: a slow mirror sent Playwright's system fonts for 20 minutes and the run hit its
    25 minute limit. Chromium is cached by Playwright's version, system packages are installed
    only when it cannot start, and the job has 45 minutes."""
    flow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    job = flow["jobs"]["smoke"]
    assert job["timeout-minutes"] == 45
    cache = next(s for s in job["steps"] if s.get("uses", "").startswith("actions/cache@"))
    assert cache["with"]["path"] == "~/.cache/ms-playwright"
    assert (
        cache["with"]["key"]
        == "playwright-${{ runner.os }}-${{ steps.install.outputs.playwright }}"
    )
    runs = " ".join(s.get("run", "") for s in job["steps"])
    assert "playwright install chromium --only-shell" in runs
    assert "|| uv run playwright install-deps chromium" in runs and "--with-deps" not in runs


def test_it_needs_no_secret_and_calls_no_model():
    assert "secrets" not in WORKFLOW.read_text(encoding="utf-8").split("jobs:")[1]  # none used
    code = SMOKE.read_text(encoding="utf-8")
    assert "import" in code and not any(
        word in code for word in ("from ai", "import ai", "openai", "anthropic", "os.environ")
    )
    assert "https://yupana.streamlit.app/?tour=1" in code
    assert "https://yupana-analyst.vercel.app" in code
    assert "Yes, get this app back up" in code, "it wakes a sleeping app"


def test_it_presses_the_tour_cards_next_with_step_2s_drawer_open():
    code = SMOKE.read_text(encoding="utf-8")
    assert 'frame.locator(".st-key-yp_tour").get_by_role("button", name=label)' in code
    assert "click_card if number == 3 else click" in code  # from step 2 to 3, the drawer open


def test_ci_installs_chromium_so_the_browser_tests_run_there():
    flow = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    runs = " ".join(s.get("run", "") for s in flow["jobs"]["test"]["steps"])
    assert "playwright install --with-deps chromium" in runs
    assert (ROOT / "tests" / "test_tour_browser.py").is_file()


def test_it_checks_the_tour_ends_on_the_analyst_with_your_turn():
    from ui import tour

    code = SMOKE.read_text(encoding="utf-8")
    assert '"Tour done. Start it again anytime from the sidebar.", "Your turn:"' in code
    assert tour.TURN.startswith("Your turn:")
    assert '"Four steps, about 60 seconds"' in code and "Four steps, about 60 seconds" in (
        tour.steps({**FACTS})[0].intro
    )


FACTS = {"checks": 4, "review": 0, "lines": 1, "rank": None, "orders": 0, "in_horizon": 0,
         "value": 0.0, "first_order": "", "main": "", "waiting": 0, "lifnr": "", "brief_facts": 0,
         "days": 30, "tabs": 11, "sheets_missing": ""}  # fmt: skip


def test_it_opens_the_real_workbook_from_step_4():
    code = SMOKE.read_text(encoding="utf-8")
    assert 'get_by_role("link", name="Open the real workbook")' in code
    assert "expect_page" in code and "href != settings.SHEETS_VIEW_URL" in code
    assert 'landed.startswith("https://docs.google.com/spreadsheets/d/")' in code
