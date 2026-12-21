# Decisions

Choices made where the spec left room. Newest phase last.

| # | Decision | Alternatives | Why |
|---|---|---|---|
| 1 | Filters are widgets bound to the URL with Streamlit's `bind="query-params"` | Mirror session state into st.query_params by hand | The built in binding keeps values across pages and writes the URL itself, so the two can't drift apart |
| 2 | Totals sit in a strip directly under each table | A "Total" row inside the table | st.dataframe has no pinned bottom row; a total inside the data would move when a user sorts |
| 3 | "Send to Sheets" is not shown yet; every table has "Download CSV" | A disabled button | The Sheets export is a later milestone, and UI.md shows the button "where the Sheets export exists". A dead button is worse than none |
| 4 | Owner and Status edits last for the browser session and are part of the CSV | Save to a local file | The app is shared and read only; the Google Sheet is the lasting tracker (SPEC 4a) |
| 5 | Saved views are named presets in code; any other view is kept by bookmarking its URL | Let users save named views | Meets UI.md without storing user data |
| 6 | "On time 95% -> 70%" compares the last 90 days with the period 15 to 6 months ago (metrics.yaml on_time_trend) | The 12 months before the last 90 days, as in lead_time_trend | SPEC story 5 describes a fall over the last 6 months, so the reference has to end before the fall starts |
| 7 | Total spend at stake counts each flagged PO line once (metrics.yaml spend_at_stake) | Add up the four checks | A line can fail two checks |
