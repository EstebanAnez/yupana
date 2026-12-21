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
| 20 | "SAP tables only" in the evaluation means no metrics.yaml and none of the tables built from it | Keep the ready made tables and hide only the text | Otherwise the comparison would still use the definitions and look better than it is |
| 21 | eval/feedback.jsonl stays out of git | Commit it | It holds what users typed |
| 22 | The SQL tab uses the copy icon of st.code | A separate Copy button | Streamlit has no clipboard button, and the icon does the same |
| 23 | Follow up chips and column labels come from the LLM, but a chip that claims a money amount or percentage not in the definitions is dropped | Fixed chips per metric | Chips should fit the question. A number the engine did not produce may not appear anywhere |
| 24 | Evaluation question q07 expects the buyer with the largest avoidance (Silas Verhoeve, $7.0M beside $17K hard savings) | All 6 buyers with more avoidance than hard savings | The question asks for one buyer. It could be worded more clearly |
| 25 | Negotiation scores always use 12 months and all suppliers; filters on the Suppliers page only choose which rows show | Score again inside the filter | A rank that changes with a filter can't be quoted in a meeting |
| 26 | Weights set on the Suppliers page also apply in the supplier drawer | Default weights in the drawer | The same supplier must not show two scores |
| 27 | Time words are fixed in metrics.yaml (this year is the calendar year, last quarter is the last 3 months, and so on), and the answer always shows the period | Let the LLM decide | "Last quarter" has two common meanings. The user sees which one was used |
| 28 | Python checks every plan before showing it: metric defined and read from its table, a period on every dated table, no order or line counted twice, no number typed into the SQL, savings never added to avoidance. A failed check goes back to the LLM, at most twice | Trust the SQL if it runs | A wrong number that looks verified is worse than no answer |
| 29 | An empty result is an answer after the second empty try | A third try | Asking again only invites the LLM to change the filter until something appears |
