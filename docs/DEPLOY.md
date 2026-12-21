# Deploy to Streamlit Community Cloud

About 10 minutes. You need the GitHub account that owns `EstebanAnez/yupana`. The repo must be pushed with everything on `main`.

## What the repo already does for you

- **Dependencies.** Community Cloud looks for a dependency file in this order: `uv.lock`, `Pipfile`, `environment.yml`, `requirements.txt`, `pyproject.toml`. It uses the first one it finds. `uv.lock` is committed, so it installs the exact versions the tests ran with. Do not add a `requirements.txt`. If `pyproject.toml` changes, run `uv lock` and commit `uv.lock` too. A test fails if `uv.lock` is missing or lacks a dependency.
- **Data.** The generated data is not in git. On its first start the app generates it once and builds the database. That takes a few seconds; other visitors wait for the same run. After a reboot or a redeploy the app may start on a clean disk and generate the data again. With `YUPANA_AS_OF` set (step 3) the numbers come out exactly the same.
- **Secrets.** Every setting is read from the app's secrets first, then from `.env`. Locally nothing changes: `.env` keeps working.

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

In **Advanced settings**, choose **Python 3.12**. The whole test suite passes on 3.12 (and on 3.14, which runs locally). The project needs at least 3.12. You can change the version only by deleting the app and deploying it again, so pick it now.

## 3. Secrets

Still in **Advanced settings**, paste the following into the **Secrets** box and fill in your values. The format is TOML: text goes in double quotes.

```toml
# The data date. Keep it: the README numbers and the evaluation belong to this date.
YUPANA_AS_OF = "2026-12-20"

# AI analyst and brief (the same values as in your .env)
LLM_PROVIDER = "openai"
LLM_MODEL_FAST = "gpt-5.4-mini"
LLM_MODEL_SMART = "gpt-5.4-mini"
OPENAI_API_KEY = "sk-..."
# ANTHROPIC_API_KEY = "..."   # only if LLM_PROVIDER = "anthropic"

# Analyst caps (optional: these are the defaults). See "Analyst caps" below.
ANALYST_SESSION_CAP = "15"
ANALYST_DAILY_CAP = "300"

# Google Sheets (optional: leave it all out and the Send to Sheets buttons explain what is missing)
SHEETS_SPREADSHEET_ID = "the long ID from the sheet's URL"

[gcp_service_account]
type = "service_account"
project_id = "..."
private_key_id = "..."
private_key = "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n"
client_email = "...@....iam.gserviceaccount.com"
client_id = "..."
auth_uri = "https://accounts.google.com/o/oauth2/auth"
token_uri = "https://oauth2.googleapis.com/token"
auth_provider_x509_cert_url = "https://www.googleapis.com/oauth2/v1/certs"
client_x509_cert_url = "..."
universe_domain = "googleapis.com"
```

Notes:

- Every setting from `.env.example` goes at the top, before `[gcp_service_account]`. Anything written below that line belongs to the table.
- For `[gcp_service_account]`, open your key file `credentials/service_account.json` in a text editor and copy each value as it is, between double quotes. Keep the `\n` in `private_key` exactly as they appear in the file; do not turn them into real line breaks. On Community Cloud this table replaces the key file, which never leaves your computer.
- `SHEETS_SPREADSHEET_ID` must be a sheet you created and shared with the service account's `client_email` as Editor ([SHEETS_SETUP.md](SHEETS_SETUP.md), step 2). On Community Cloud, leave out `SHEETS_SHARE_EMAIL`: a workbook created there could only be found again until the next restart.
- Anyone with the app's link can use the Analyst, and every typed question is billed to your key, within the caps below. Set a monthly spending limit at your provider as well. If you would rather not, leave the key out: the suggested questions still work from saved answers, and typed questions and the brief say that the key is missing.

## Analyst caps

A public link means anyone can make the app call the model on your key. Two limits keep that cost small:

| Setting | Default | What it counts |
|---|---|---|
| `ANALYST_SESSION_CAP` | 15 | Questions to the model in one visitor's session |
| `ANALYST_DAILY_CAP` | 300 | Questions to the model in one day, every visitor together |

- **What counts.** Each typed question, each "Ask next" chip and each negotiation brief counts as one question. The count goes up before the model is called, so a question that fails still counts. One question is at most 5 model calls (3 tries at the SQL, 2 at the sentence) and a brief at most 3, so 300 questions a day are at most about 1,500 calls. A typed question is cut at 300 characters, so a pasted essay cannot multiply the cost.
- **What is free.** The six suggested questions are served from `data/demo_answers.json`. The model wrote their plans once; the app runs the saved SQL again through the same checks, counts the rows again, and shows a small "Saved answer" note. They count against no cap and work with no key at all.
- **When a cap is reached** the Analyst says so in one line, for example "15 of 15 questions used in this session. The suggested Analyst questions still work.", and offers the suggested questions.
- **Without a model key** typed questions explain that only the suggested questions work in this deployment. The rest of the app is unchanged, and the brief buttons say which key is missing.
- **Where the counts live.** The session count lives in the visitor's session, so reloading the page or opening a new tab starts it again; the daily cap is what stops that. The daily count is one object in server memory, handed out through `st.cache_resource`. It lives outside the cache itself, because any browser can ask Streamlit to clear its caches, and a cleared cache gets the same count back. It starts again at 0 each day (server time). A reboot or redeploy also starts it again at 0, so the worst case on one day is the daily cap times the number of restarts. Keep a spending limit at your provider as the last line.
- **Changing them.** Edit the values in **Settings > Secrets**; they apply on the next question, with no reboot. `0` allows no typed questions at all; a value that is not a whole number keeps the default.
- **Saving new answers.** After changing the data or the suggested questions, run `uv run python -m scripts.save_demo_answers` on your laptop with a key in `.env`, then commit `data/demo_answers.json`. It keeps an answer only if the evaluation grades it right, and the at-risk question only if it earns the Verified badge. `--only 1 4` asks those questions again and keeps the rest.

## 4. Deploy and check

1. Press **Save**, then **Deploy**. The build log opens on the right. Installing takes a few minutes the first time.
2. When the app opens, the first page shows "First start: generating the demo data" for a few seconds.
3. Check:
   - **Data health** shows a score and the fix list.
   - **Supply risk** shows 5 production orders at risk.
   - **Analyst**: type a question of your own. An answer with a table means the key works. (A suggested question shows a saved answer, so it works even without a key.)
   - **Send to Sheets** (on any table): "Sent. Open the workbook" means the Sheets setup works.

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
| "This deployment has no model key, so only the suggested questions work here" | Add the key in Settings > Secrets, above `[gcp_service_account]`. |
| "15 of 15 questions used in this session" or "300 of 300 questions used today" | A cap was reached (see Analyst caps). Raise it in Settings > Secrets, or wait: the daily count starts again tomorrow. |
| "Invalid TOML" when saving secrets | A value is missing its quotes, or a line from the key file was pasted without `name = ` in front. |
| Send to Sheets: "Google refused access" | Share the sheet with the `client_email` as Editor. |
| Send to Sheets: "No Google Sheet has the id in SHEETS_SPREADSHEET_ID" | Copy the ID again from the sheet's URL, between `/d/` and `/edit`. |
| The numbers differ from the README | `YUPANA_AS_OF` is missing, so the data ends today. Add it, then Reboot app. |
| The app shows an error on first start | Reboot app. If it stays, the log (Manage app, bottom right) shows the cause. |
