# Google Sheets setup

This connects Yupana to one Google Sheet. The setup takes about 10 minutes and is free. You need a Google account. Nothing here goes into git: `credentials/` and `.env` are ignored.

## 1. Create a service account and its key

1. Open https://console.cloud.google.com/ and sign in.
2. At the top, open the project picker, click **New project**, name it `yupana`, and click **Create**. Select the new project.
3. Open **APIs & Services > Library**. Search for **Google Sheets API** and click **Enable**. Go back to the library, search for **Google Drive API**, and click **Enable**.
4. Open **IAM & Admin > Service accounts** and click **Create service account**. Name it `yupana-sheets` and click **Done**. It needs no roles.
5. Click the new service account, open the **Keys** tab, and choose **Add key > Create new key > JSON > Create**. A JSON file downloads.
6. Move that file into the repository as `credentials/service_account.json`. Create the `credentials` folder if needed.
7. On the service account's page, copy its email address. It looks like `yupana-sheets@yupana-123456.iam.gserviceaccount.com`.

If your organization blocks key creation ("Service account key creation is disabled"), use a personal Google account for this project.

## 2. Create the Sheet and share it with the service account

A new service account has no Drive storage of its own, so it can't reliably create files. Create the Sheet yourself and let the service account edit it:

1. Open https://sheets.new. Name the Sheet `Kestrova Motors supply chain (Yupana)`.
2. Click **Share**, paste the service account's email, choose **Editor**, turn off **Notify people**, and click **Share**.
3. Copy the Sheet's id from its address: the part between `/d/` and `/edit` in `https://docs.google.com/spreadsheets/d/THIS_PART/edit`.

## 3. Tell Yupana

In `.env` (copy `.env.example` if you have none):

```
GOOGLE_SERVICE_ACCOUNT_FILE=credentials/service_account.json
SHEETS_SPREADSHEET_ID=the id from step 2.3
```

## 4. Build the workbook and check it

```bash
uv run python -m sheets.export   # builds every tab, about a minute
uv run python -m sheets.verify   # reads the Check tab back; prints "All checks match the engine."
```

Open the Sheet. The **Check** tab should show TRUE in every Match cell and in B1.

Run `sheets.export` again whenever the data changes. It rewrites the data tabs and keeps what people typed in Owner, Status and Notes on **Data_Health** and **Open_PO_Exceptions**. Formulas, pivot tables and comments stay.

In the app, the same thing happens with **Send fix list to Sheets** on the Data health page. **Send to Sheets** under any other table writes that table, as shown, to a tab of its own.

## On Streamlit Community Cloud

The key file stays on your computer. Put its contents into the app's secrets instead, as described in [DEPLOY.md](DEPLOY.md), step 3.

## If something goes wrong

| Message | What to do |
|---|---|
| Google Sheets is not set up yet: no service account key | The file is not at `credentials/service_account.json`, or `GOOGLE_SERVICE_ACCOUNT_FILE` points elsewhere |
| Google refused access | The Sheet is not shared with the service account's email as Editor, or an API from step 1.3 is not enabled |
| No Google Sheet has the id in SHEETS_SPREADSHEET_ID | Copy the id again (step 2.3), without `/edit` |
| The service account cannot create files of its own | Do step 2 and set `SHEETS_SPREADSHEET_ID` |
| Google Sheets is busy | Wait a minute. The free quota allows 60 writes per minute per user |
