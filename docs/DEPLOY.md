# Deploy to Streamlit Community Cloud

About 10 minutes. You need the GitHub account that owns `EstebanAnez/yupana`, with everything pushed to `main`.

## What the repo already does for you

- **Dependencies.** Community Cloud installs from `uv.lock` with uv ([Streamlit's docs](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies) map `uv.lock` to uv). It is committed, so the deploy gets the exact versions the tests ran with. There is no `requirements.txt` on purpose: the docs ask for one dependency file per app. If `pyproject.toml` changes, run `uv lock` and commit `uv.lock`; a test fails if a dependency is missing from the lock. A clean install from a fresh clone was checked with `uv sync --locked --no-dev` on Python 3.12. The dev tools (pytest, ruff, Playwright) are left out of a plain `uv sync` by `default-groups = []` in `pyproject.toml`, so the server installs the app only; tests and CI use `uv sync --group dev`.
- **Data.** The generated data is not in git. On its first start the app generates it once (about 10 seconds) and builds the database, while the page shows its outline and a loader. Other visitors wait for the same run. After a reboot or redeploy it may run again; the numbers come out the same, because the data date is fixed.
- **Data date.** `YUPANA_AS_OF` comes from the app's secrets or the environment. When it is not set, or is not a date like 2026-12-20, it is 2026-12-20, the date the README numbers and the evaluation belong to; a value that is no date leaves one warning in the app log.
- **Secrets.** Every setting is read from the app's secrets first, then from the environment (on a laptop, `.env` fills the environment). The names are in [.streamlit/secrets.toml.example](../.streamlit/secrets.toml.example), with no values.
- **No key, no problem.** Without a model key, live questions are off and everything else works: the tour (`?tour=1`), Data health, Supply risk with the what-if, the seven suggested Analyst questions (saved answers, no live call) and the .xlsx download. A typed question gets one line: "Live questions are off in this demo. The suggested questions below still work." Two typed questions have saved replies too, to show Yupana saying no: "Delete the duplicate supplier" and "How are we doing?".

## 1. Create the app

1. Open [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub. The first time, allow Streamlit to see your repositories.
2. Top right: **Create app**. Choose **"Yup, I have an app"**.
3. Fill in:
   - Repository: `EstebanAnez/yupana`
   - Branch: `main`
   - Main file path: `app.py`
   - App URL (optional): for example `yupana` gives `yupana.streamlit.app`, if it is free.
4. Do not press Deploy yet. Open **Advanced settings** first.

## 2. Python version

In **Advanced settings**, choose **Python 3.12**. The whole test suite passes on 3.12 (and on 3.14 locally). The version can only be changed by deleting the app and deploying it again, so pick it now.

## 3. Secrets

Still in **Advanced settings**, paste this into the **Secrets** box and fill in your key. It is [.streamlit/secrets.toml.example](../.streamlit/secrets.toml.example) with the values the demo uses. TOML: text goes in double quotes.

```toml
YUPANA_AS_OF = "2026-12-20"

LLM_PROVIDER = "openai"
LLM_MODEL_FAST = "gpt-5.4-mini"
LLM_MODEL_SMART = "gpt-5.4-mini"
OPENAI_API_KEY = "paste your key here"

ANALYST_SESSION_CAP = "15"
ANALYST_DAILY_CAP = "300"
```

- **To run with no live questions,** leave out `OPENAI_API_KEY` (or the whole AI block). Nothing else changes.
- **Google Sheets is optional.** Without it, every "Send to Sheets" offers the .xlsx download instead. To add it, put `SHEETS_SPREADSHEET_ID = "..."` above, then the `[gcp_service_account]` table from the example at the very end: open `credentials/service_account.json` in a text editor and copy each value between double quotes. Keep the `\n` in `private_key` exactly as they are in the file. Share the sheet with the key's `client_email` as Editor ([SHEETS_SETUP.md](SHEETS_SETUP.md), step 2). Leave out `SHEETS_SHARE_EMAIL` on Community Cloud.
- Anyone with the link can ask typed questions billed to your key, within the caps below. Set a monthly spending limit at your provider as well.

## Analyst caps

A public link means anyone can make the app call the model on your key. Two limits keep that cost small:

| Setting | Default | What it counts |
|---|---|---|
| `ANALYST_SESSION_CAP` | 15 | Questions to the model in one visitor's session |
| `ANALYST_DAILY_CAP` | 300 | Questions to the model in one day, every visitor together |

- **What counts.** Each typed question, each "Ask next" chip and each negotiation brief counts as one question. The count goes up before the model is called, so a question that fails still counts. One question is at most 5 model calls (3 tries at the SQL, 2 at the sentence) and a brief at most 3, so 300 questions a day are at most about 1,500 calls. A typed question is cut at 300 characters, so a pasted essay cannot multiply the cost.
- **What is free.** The seven suggested questions are served from `data/demo_answers.json`. The model wrote their plans once; the app runs the saved SQL again through the same checks, counts the rows again, and shows a small "Saved answer" note. They count against no cap and work with no key at all.
- **When a cap is reached** the Analyst says so in one line, for example "15 of 15 questions used in this session. The suggested Analyst questions still work.", and offers the suggested questions.
- **Without a model key** typed questions get one line: "Live questions are off in this demo. The suggested questions below still work." The rest of the app is unchanged, and the brief buttons say which key is missing.
- **Where the counts live.** The session count lives in the visitor's session, so reloading the page or opening a new tab starts it again; the daily cap is what stops that. The daily count is one object in server memory, handed out through `st.cache_resource`. It lives outside the cache itself, because any browser can ask Streamlit to clear its caches, and a cleared cache gets the same count back. It starts again at 0 each day (server time). A reboot or redeploy also starts it again at 0, so the worst case on one day is the daily cap times the number of restarts. Keep a spending limit at your provider as the last line.
- **Changing them.** Edit the values in **Settings > Secrets**; they apply on the next question, with no reboot. `0` allows no typed questions at all; a value that is not a whole number keeps the default.
- **Saving new answers.** After changing the data or the suggested questions, run `uv run python -m scripts.save_demo_answers` on your laptop with a key in `.env`, then commit `data/demo_answers.json`. It keeps an answer only if the evaluation grades it right, and the at-risk question only if it earns the Verified badge. `--only 1 4` asks those questions again and keeps the rest.

## 4. Deploy and check

1. Press **Save**, then **Deploy**. The build log opens on the right. The first install takes a few minutes.
2. The first page shows the page outline and "Building the demo data" for about 10 seconds, then Data health.
3. Check, in this order:
   - **The tour:** open the app's URL with `?tour=1` at the end. The tour card says "Before any answer, Yupana checks the raw SAP data." Press Next through the four steps. At step 2 the order drawer opens with its own "Next: ask why" at the top.
   - **Data health:** the sidebar card says "Data as of Dec 20, 2026" and the score is 96.5%. Another date or score means `YUPANA_AS_OF` was set to another date.
   - **Supply risk:** 5 of 68 orders at risk, $11.9M. In the what-if panel, move "Orisento ships later by" and the sentence beside it changes.
   - **Analyst:** pick a suggested question. The line under the answer says "Saved answer, no live call". Then type a question of your own: with a key, the line under the answer shows seconds, the model, tokens and the cost; without one, you see "Live questions are off in this demo."
   - **Workbook:** "Send fix list to Sheets" on Data health either says "Sent" (Sheets set up) or offers **Download .xlsx**. Open the file: it has the Check tab.
4. The README's "Try it in 60 seconds" and the landing page's "Launch the app" open `https://yupana.streamlit.app/?tour=1`. If the app's address ever changes, change both, and the two tests that check them (tests/test_readme.py, tests/test_site.py).

## Later

- **Change a secret:** in [share.streamlit.io](https://share.streamlit.io), open the app's menu (⋮) > **Settings** > **Secrets**, edit, **Save**. The change reaches the app within about a minute.
- **New code:** push to `main`. The app updates by itself within a few minutes.
- **Start over:** the app's menu (⋮) > **Reboot app**. The data is generated again on the next visit.
- **Sleeping app:** an app nobody opened for a while goes to sleep. The next visitor sees a button to wake it up.

## Troubleshooting

| What you see | What to do |
|---|---|
| The build log says `No solution found` or a version conflict | Run `uv lock` locally, commit `uv.lock`, push. |
| The build log says the Python version does not satisfy `>=3.12` | Python was set below 3.12. Delete the app and deploy again with Python 3.12. |
| "Live questions are off in this demo" | No model key is set. Add `OPENAI_API_KEY` in Settings > Secrets, above `[gcp_service_account]`, or leave it off on purpose. |
| "15 of 15 questions used in this session" or "300 of 300 questions used today" | A cap was reached (see Analyst caps). Raise it in Settings > Secrets, or wait: the daily count starts again tomorrow. |
| "Invalid TOML" when saving secrets | A value is missing its quotes, or a line from the key file was pasted without `name = ` in front. |
| Send to Sheets: "Google refused access" | Share the sheet with the `client_email` as Editor. |
| Send to Sheets: "No Google Sheet has the id in SHEETS_SPREADSHEET_ID" | Copy the ID again from the sheet's URL, between `/d/` and `/edit`. |
| The numbers differ from the README | `YUPANA_AS_OF` is set to another date. Set it to "2026-12-20" or remove it, then Reboot app. |
| The app shows an error on first start | Reboot app. If it stays, the log (Manage app, bottom right) shows the cause. |
