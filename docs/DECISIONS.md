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
| 8 | The clean views are stored as computed tables in the read only DuckDB file; raw tables stay views over parquet | Plain views everywhere, relying on caching alone | Same names, same results, 4 to 8 times faster, which meets the 1 second page target. A new data file or definition builds a new file |
| 9 | On Data health the KPIs, cards and chart always cover all data; filters only shorten the fix list | Filter everything | A health score of one buyer's lines would not match the score people quote. The line under the filters says so |
| 10 | On Supply risk the period only changes the trend charts | Hide it on this page | The risk window is fixed at 30 days by metrics.yaml, and filters carry across pages |
| 11 | Owner on the fix list starts with the buyer who placed the order | A Buyer column plus an empty Owner | Saves a column so the table fits 1440 px, and the buyer is the person who can fix it |
| 12 | The orders at risk table shows short supplier and product names; the drawer has the full ones | Horizontal scrolling | All reasons must be readable at 1440 px without scrolling |
| 13 | The "Open" column comes first | Last column | It stays visible on narrower windows |
| 14 | SPEC's spend by category, buyer and month share one chart with a switch | Three charts | UI.md allows 6 to 8 visuals per page |
| 15 | Each data check now has a plain `why_it_matters` in metrics.yaml | Show the technical description | UI.md keeps SAP codes out of page text |
| 16 | On Supply risk a filter chooses the orders; each chosen order keeps all its parts, suppliers and reasons | Show only the parts that match the filter | Half a reason list would blame the wrong supplier |
| 17 | contract_gap_or_expiring means no contract and no valid info record, or an expiring contract | Any supplier without a contract | Matches story 1 and the "Agreements that need a decision" table. 43 of 58 suppliers have no contract, most of them with info records |
| 18 | The metric engine writes ready made tables (vendor_facts, order_risk, savings_lines and others) into the DuckDB file, and the analyst queries those | Let the LLM rebuild each metric in SQL from the definition | The answers then always match the pages, and the SQL stays short enough to read. The definitions still go into the prompt and under every answer |
| 19 | engine/scores.py was built before the analyst | Keep the phase order | Three evaluation questions need negotiation_priority, kraljic_quadrant and safety_stock |
