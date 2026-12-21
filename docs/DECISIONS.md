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
| 20 | "SAP tables only" in the evaluation gives the model the raw SAP tables, without metrics.yaml and without anything built from it (clean views, ready made tables) | Keep the clean views | Clean views already hold the merged supplier and the blanked prices, so the comparison would hide part of what the definitions do, and three questions about data errors could not be answered at all |
| 21 | eval/feedback.jsonl stays out of git | Commit it | It holds what users typed |
| 22 | The SQL tab uses the copy icon of st.code | A separate Copy button | Streamlit has no clipboard button, and the icon does the same |
| 23 | Follow up chips and column labels come from the LLM, but a chip that claims a money amount or percentage not in the definitions is dropped | Fixed chips per metric | Chips should fit the question. A number the engine did not produce may not appear anywhere |
| 24 | Evaluation question q07 expects the buyer with the largest avoidance (Silas Verhoeve, $7.0M beside $17K hard savings) | All 6 buyers with more avoidance than hard savings | The question asks for one buyer. It could be worded more clearly |
| 25 | Negotiation scores always use 12 months and all suppliers; filters on the Suppliers page only choose which rows show | Score again inside the filter | A rank that changes with a filter can't be quoted in a meeting |
| 26 | Weights set on the Suppliers page also apply in the supplier drawer | Default weights in the drawer | The same supplier must not show two scores |
| 27 | Time words are fixed in metrics.yaml (this year starts on January 1, last quarter is the full calendar quarter before this one, no period means the last 12 months), and the answer always shows the period | Let the LLM decide | "Last quarter" has two common meanings. The user sees which one was used |
| 28 | Python checks every plan before showing it: metric defined and read from its table, a period on every dated table, no order or line counted twice, no number typed into the SQL, savings never added to avoidance. A failed check goes back to the LLM, at most twice | Trust the SQL if it runs | A wrong number that looks verified is worse than no answer |
| 29 | An empty result is an answer after the second empty try | A third try | Asking again only invites the LLM to change the filter until something appears |
| 30 | The brief is written in its own drawer, opened by "Write brief" in the supplier drawer, and kept for the session | A tab in the supplier drawer | It needs the full height, and the way back is one button |
| 31 | Each point of a brief must cite a fact, and each number in it must stand in a fact that this point cites. "Half", "double" and calculated numbers are refused | Check numbers against all facts together | A right number with the wrong source would pass |
| 32 | If three tries give no correct brief, only the facts are shown | Show the brief without the failing points | A brief with silent gaps is worse than a list of facts |
| 33 | Talking points may not mention a missing second source or the value of orders at risk | Leave it to the model | The first real brief told the supplier how much depends on them |
| 34 | A price that did not rise, an OTIF of 90% or more and a defect rate at or below the average are never shown as a main reason (metrics.yaml negotiation_priority) | Show the top points whatever they are | "OTIF 96%" is no reason to renegotiate. The score itself is unchanged |
| 35 | With all weights at zero the default weights count, and the page says so | Rank everyone equal | A list sorted by supplier number looks like a recommendation |
| 36 | The grader wants a single number as a headline, checks labels for "Asia vs domestic", wants a reason beside each order for "and why?", and compares the first five suppliers for "renegotiate first" | Accept the right number anywhere | A number that a user would read wrongly is not a right answer |
| 37 | A live evaluation is not saved when the provider failed on a question | Count it as wrong | A busy provider says nothing about accuracy |
| 38 | A number in a brief must match its fact in kind too: dollars with dollars, percent with percent, days with days. "From 69 to 89" must run in the direction of the fact | Compare the digits only | "90 day payment terms" passed because a fact mentioned the last 90 days |
| 39 | When rewriting a brief fails, the earlier correct brief stays, with a message | Replace it with the facts | The user would lose a good brief by asking for a better one |
| 40 | A metric that a plan lists but does not read is removed from the answer, as long as another listed metric is read | Send the plan back | Models list the drivers behind a score. The line above the answer then names only what was used |
| 41 | A sum after a join is refused unless the join compares the whole key of the other table (ai/joins.py lists the keys, a test compares them with the data) | Refuse only order values | Spend joined to receipts counts every order line once per receipt |
| 42 | The stated period is compared with the dates in the SQL. "Last 12 months" must go back 12 months, "last quarter" must start where a quarter starts | Require only some date filter | "Last 12 months" above 24 months of spend looked verified. A year typed into the SQL (2026) is not compared |
| 43 | Two gaps stay open: the filter chips above an answer are not compared with the SQL, and a "first" headline may come from a result with many rows | Parse every filter back into words | The SQL and all rows are one click away. A check for this would refuse more right answers than wrong ones |
