# Backup host on Render

The app runs on Streamlit Community Cloud ([DEPLOY.md](DEPLOY.md)). If Community Cloud is down while the judges look, the same app can run on Render from [render.yaml](../render.yaml). It is not deployed until you need it.

## When to switch

- The app's address shows a Community Cloud error page, or keeps loading for more than 5 minutes, and a reboot from [share.streamlit.io](https://share.streamlit.io) does not help.
- Judging is under way, so waiting for Community Cloud to come back costs more than the switch.

Do not switch for a sleeping app: its wake up button brings it back, usually in under a minute and at most in about 3 minutes (153 seconds was seen on Dec 22).

## Steps, about 10 minutes

1. Open [dashboard.render.com](https://dashboard.render.com) and sign in with GitHub.
2. **New** > **Blueprint**. Connect `EstebanAnez/yupana`, branch `main`. Render reads `render.yaml` from the repo.
3. It asks for `OPENAI_API_KEY`: paste your key. Every other setting is in `render.yaml` (the data date 2026-12-20, gpt-5.4-mini, the caps of 15 a session and 300 a day). Leave the key out to run with no live questions; the tour and the seven suggested questions still work.
4. Press **Apply**. The first build installs from `uv.lock` with uv (`uv sync --locked --no-dev`) and takes a few minutes. Then the app starts with `streamlit run app.py --server.port $PORT --server.address 0.0.0.0` and builds its data, about 10 seconds.
5. Open the address Render gives, such as `https://yupana.onrender.com`, with `?tour=1` at the end, and run the checks in [DEPLOY.md](DEPLOY.md), step 4. The score is 96.5% and 5 of 68 orders are at risk, as on Community Cloud.
6. Google Sheets is not set up there: "Send to Sheets" offers the .xlsx download instead. The service account key is never put in `render.yaml`.

## Links to swap

Replace the Community Cloud address with the Render one, keeping `?tour=1`:

- `README.md`, the "Try it in 60 seconds" link.
- `site/index.html`, the "Launch the app" button. Vercel deploys it again on push.
- Devpost: the "Try it out" link and the live demo line in the description (and `DEVPOST.local.md` on your laptop).

Swap them back when Community Cloud is up again.

## The tradeoff

Render's free plan also sleeps: after 15 minutes with no visitors the service spins down, and the next visit waits about a minute while it starts again and builds the data. Community Cloud's wake up usually takes under a minute, at most about 3. So Render is a backup for an outage, not a faster host. The landing page's tour GIF tells the story while either one wakes.

The free plan also runs on less memory than a laptop, and Render may restart free services at any time; the data is built again on each start, the same numbers every time.
