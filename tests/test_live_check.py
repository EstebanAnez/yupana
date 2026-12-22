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


def test_it_needs_no_secret_and_calls_no_model():
    assert "secrets" not in WORKFLOW.read_text(encoding="utf-8").split("jobs:")[1]  # none used
    code = SMOKE.read_text(encoding="utf-8")
    assert "import" in code and not any(
        word in code for word in ("from ai", "import ai", "openai", "anthropic", "os.environ")
    )
    assert "https://yupana.streamlit.app/?tour=1" in code
    assert "https://yupana-analyst.vercel.app" in code
    assert "Yes, get this app back up" in code, "it wakes a sleeping app"
