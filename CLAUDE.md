# Yupana

AI supply chain data analyst for SAP style data (procurement, logistics, production, quality), built solo for ForgeHacks December 2026 (deadline Sun Dec 27, 12:00 PM ET). Full spec: docs/SPEC.md. UI rules for every page: docs/UI.md. Metric definitions and data quality checks: data/metrics.yaml (single source of truth for code AND the AI).

# Commands
- Install: uv sync --group dev (tests, ruff, Playwright; a plain uv sync installs the app only, as the server does)
- Generate data: uv run python -m data.gen
- Run app: uv run streamlit run app.py
- All checks: bash scripts/check.sh
- One test file: uv run pytest tests/test_metrics.py -q
- Lint and format: uv run ruff check --fix . && uv run ruff format .

# Rules
- Every number the user sees comes from DuckDB SQL or Python, never from the LLM. The LLM plans, writes SQL, and explains.
- Any metric used anywhere must be defined in data/metrics.yaml first. Change the yaml, then the code.
- Data is fully synthetic: fictional company "Kestrova Motors". Never use real company names, real people, or any name listed in CLAUDE.local.md anywhere in the repo.
- Keep SAP table and field names in raw data (EKKO, EKPO, EBELN...). Show plain English labels in the UI.
- Fixed random seed (42). Every planted story in docs/SPEC.md must stay detectable; tests/test_stories.py guards this.
- Metrics read the clean_* views; only the Data health page reads raw views. Never silently fix bad data: flag it, show it, then exclude or merge it as data/metrics.yaml says.
- Google Sheets summaries are live formulas (XLOOKUP, SUMIFS, COUNTIFS, FILTER, pivot tables), never pasted values, and the Check tab must match the engine.
- LLM calls go through ai/llm.py only (provider and model from env vars), so the provider can be swapped in one place.
- Library versions are newer than your training data (duckdb 2.x, pandas 3.x, streamlit 1.68, openai 3.x, anthropic 2.x). Check the installed API (help(), docs) before assuming a signature.
- Small commits with clear messages after each working step. Never commit .env or credentials/.
- Never add Co-Authored-By lines, "Generated with Claude Code" lines, Claude-Session lines or any other AI attribution to commit messages or PR descriptions. Esteban must be the only author and contributor.
- Hard freeze from here: only fixes for broken things (since the Dec 23 overnight batch; the freeze of Dec 22 night is now strict). No new features, no more polish of wording, layout or pictures unless something is wrong or broken. Anything you would change but don't goes under "After the hackathon" in docs/PROGRESS.md.

# Gotchas
- Google Sheets export needs credentials/service_account.json and SHEETS_SHARE_EMAIL in .env; formulas must be written with value_input_option USER_ENTERED.
- Pivot tables are created through spreadsheets.batchUpdate with an updateCells request carrying a pivotTable definition.
- Streamlit Community Cloud reads secrets from .streamlit/secrets.toml, not .env.
