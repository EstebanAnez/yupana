# Yupana UI guide

Users are supply chain analysts, buyers and planners who live in SAP (Fiori and classic GUI), Excel or Google Sheets, and Power BI. Yupana should feel like those tools on a good day: familiar layouts, familiar colors, no learning curve. Build every page from these rules.

Brand colors, type and voice: [BRAND.md](BRAND.md). What each brand piece is and how it is built in Streamlit: [UI_DESIGN.md](UI_DESIGN.md). Target screens: [design/](design/). Where this guide and BRAND.md disagree on color, BRAND.md wins.

## 0. Keep what users like, drop what frustrates them

Users like SAP for its dense, reliable data and Excel for its flexibility. They dislike the clicks, the hunting and the black boxes. Every rule below comes from real complaints about SAP GUI, Fiori, Ariba and Coupa.

| Frustration users report | Where it comes from | Yupana's rule |
|---|---|---|
| "Scrolling replaces scanning": fewer columns, detail pushed into extra pages | Fiori list reports vs classic ALV | Tables stay dense like ALV: 8 to 12 useful columns, a totals row, compact rows. The drawer adds detail; it never hides what you need to decide. |
| One job split across many apps | Fiori (one GUI transaction became several apps) | One continuous flow: from an at risk order, one click to its supplier, one click to the brief, one click to Sheets. Filters and context carry over. |
| Hunting for features; hidden apps; can't tell "no access" from "doesn't exist" | Fiori launchpad, role catalogs | Five pages, always visible, each with a one line purpose. No hidden menus. Suggested questions show what the analyst can do. |
| Slow screens, waiting on every click | Fiori latency, Ariba and Coupa reviews | Precompute and cache (st.cache_data). Target under 1 second per page change on the demo data; show a spinner with a message only when something truly takes time. |
| Lost saved selections (variants) and constant Excel exports | Power users in SAP GUI and Fiori | Saved views: named filter presets ("My buyer group", "Sensors, last 6 months"). Every table exports to CSV and Sheets, and the export matches the screen exactly. |
| No way to tell which screen you're on or share it | Fiori has no screen identifier | Page title always visible; filters are written into the URL (st.query_params) so a link reproduces the exact view. |
| Hundreds of fields, cryptic codes, T codes to memorize | SAP GUI (for example VA01, ME21N) | Plain language first; SAP codes only in tooltips and the SQL tab. Show only what helps the decision. |
| "Click tax": many steps for simple tasks | Ariba, Coupa, SAP reporting | Any answer within 3 clicks from landing. Primary actions are buttons on the page, not inside menus. |
| Confusing terms, no help when stuck | Ariba and Coupa reviews | Every metric has a hover tooltip with its plain definition (from metrics.yaml). Empty states and errors say what to do next. |
| Too many alerts, so people ignore all of them | Control towers, monitoring tools | Show few exceptions, ranked by dollar impact. Every exception states why it matters and has a status and owner column. Routine updates never look like alerts. |
| "Why doesn't this match our dashboard?" AI answers nobody can verify | Generative AI in analytics | The analyst uses the same engine as the pages, so numbers always match. Every answer shows rows, SQL and definitions, and says plainly when it could not answer. |
| Rigid reports force people into Excel, where governance is lost | SAP reporting | Hand them a Google Sheet built on live formulas, with a Check tab that proves it matches the engine. Flexibility without losing trust. |

What to keep from SAP and Excel: dense tables, totals, sort and filter on every column, red/amber/green status, SAP field names available for experts, and export everywhere.

## 1. Mental models to borrow

| Users already know | What it looks like | Where Yupana uses it |
|---|---|---|
| SAP Fiori analytical list page | KPIs at the top, a filter bar, then a chart and table together, drill into one record | Every analysis page (Data health, Supply risk, Spend, Suppliers) |
| SAP Fiori object page | One record: header with key facts, then sections | The detail drawer for one vendor, one production order or one flagged record |
| Excel / Google Sheets | Sortable tables, number formats, red/amber/green conditional formatting | All tables, and the exported Sheet looks the same as the app |
| Power BI | KPI cards top left, read left to right, top to bottom; detail lower down | Page layout order |
| Control tower / exception lists | Start from what needs action, not from everything | Each page opens with its exceptions first |

## 2. Page skeleton (same on every page)

1. Title row: page name, one sentence saying what the page answers, "Data as of <date>" and a small "Synthetic demo data" badge.
2. KPI row: at most 4 metrics (st.metric with delta and a sparkline where a trend exists). The most important one sits first (top left). Use `grid = st.grid(4)` then `grid.metric(label, value, delta, border=True)`. Put section headings outside the grid (a heading inside it takes a cell).
3. Filter bar: one horizontal row: Buyer, Category, Vendor, Period (last 3, 6, 12 months), plus a Saved views selector. Filters live in st.session_state so they carry across pages, and are mirrored into st.query_params so the URL can be shared. Show the active filters as a short line ("Category: SENS · Last 12 months") with a Clear link.
4. Exceptions first: the "needs action" table or cards come before any overview chart.
5. Hybrid view: one chart and its table together. Each table row has an "Open" button (st.column_config.ButtonColumn with a key) that opens the detail drawer. Use row selection (on_select="rerun", selection_mode="multi-row") only for bulk actions such as "Send selected to Sheets", not for opening details.
6. Detail drawer: `@st.dialog(title, position="right", width=600)` as the object page (only one dialog can be open per run; widget clicks inside it rerun only the dialog): header facts, then sections, every number with its source rows. Use it for extra detail only; the table row already shows what is needed to decide. Inside the drawer, give the next step as a button ("Open supplier", "Write brief", "Send to Sheets").
7. Trust footer on every AI answer and computed figure that matters: "How this was calculated" expander with the metric definition from metrics.yaml and the SQL.

Never more than 6 to 8 visuals on one page. Use another page or a tab instead.

## 3. Navigation

st.navigation with st.Page entries, each with an icon and a help tooltip, in this order:
1. Data health ("Can we trust the data?")
2. Supply risk ("What will break next month, and why?")
3. Analyst ("Ask a question in plain English")
4. Spend and savings ("Where does the money go?")
5. Suppliers ("Who should we talk to first?") (only when built)

Default landing page: Data health in the demo flow. Keep the sidebar for navigation only; filters go on the page.

## 4. Color

Semantic colors carry meaning, the same meaning everywhere, matching SAP Fiori and Excel traffic lights:

| Meaning | Use for | Color | Icon + word (always with the color) |
|---|---|---|---|
| Bad / negative | Production order at risk, and the supplier reasons behind it (late supplier, quality drift) | #BB0000 | Red dot, "At risk" |
| Warning / critical | Data quality check with findings, expiring contract, lead time rising, OTIF below 90%, PPM above plant average | #E9730C | Orange dot, "Needs review" |
| Good / positive | Covered order, check passed, OTIF at or above target | #107E3E | Green dot, "OK" |
| Neutral | No status, or nothing to measure | #6A6D70 | Gray dot, "No data" |

The words are fixed (BRAND.md, Voice 7): At risk, Needs review, OK, No data. Red "At risk" is only for production orders that will stop a line. The app uses no emoji: the icon is a colored dot or a colored chip.

Rules:
- Never rely on color alone: always pair it with an icon and a word (color blind users, printed screenshots).
- Use semantic colors only when there is a status. Decoration never uses red, amber or green.
- One brand accent for buttons, links and the selected state: Indigo #2A2470 (BRAND.md). Charts use Indigo for the focus series and gray #C5CDD4 for comparison; status colors only when the chart shows status. Gold #F5B700 marks only a checked answer (the Verified badge), never charts or decoration.
- Light theme by default (business users and screenshots); dark theme can exist but is not the demo theme.

## 5. Tables (users judge the app by its tables)

Use st.dataframe with st.column_config on every table:
- Money: NumberColumn(format="$%,d") for whole dollars, format="dollar" when cents matter; KPI totals as $1.2M (format the string in Python, or format="compact" in tables).
- Percent: one decimal ("87.4%"). OTIF and health score can use ProgressColumn.
- Trends: LineChartColumn sparkline (for example 12 months of OTIF per vendor).
- Status: a colored chip with its word ("At risk", "Needs review", "OK", "No data"), sortable.
- Dates: "Jan 5, 2027".
- Headers in plain English; the SAP field goes in the column help tooltip ("PO number", help "EKKO.EBELN"). This shows SAP fluency without making the table hard to read.
- Default sort = most urgent first (by dollar impact where it exists). Hide the index. Open the drawer from the row's "Open" ButtonColumn.
- Dense by default: compact row height, 8 to 12 columns that matter, a totals row for money and quantities, no horizontal scrolling at 1440 px.
- Every table has a "Download CSV" and, where the Sheets export exists, "Send to Sheets".

## 6. Page by page

Data health
- KPIs: Health score (%), Flagged lines, Spend at stake ($), Checks failing (of 4).
- Four check cards in a row (st.grid or columns): name, count, spend at stake, one line on why it matters, status color.
- Duplicate vendor callout: "Halvorsen Castworks appears twice. Merged, it moves from #14 to #4 by spend" (numbers from the engine).
- Fix list table: check, record, issue, suggested fix, Status (Open / Fixed in SAP / Not an error). Button: "Send fix list to Sheets".

Supply risk
- KPIs: Orders at risk (next 30 days), Value at risk ($), Short components, Suppliers involved.
- At risk orders table first: order, start date, product, short component, supplier, reasons as chips (red Late supplier, orange Lead time rising, red Quality drift, orange No contract), value at risk.
- The row's "Open" button opens the drawer with the root cause trail drawn as a short left to right chain: Order → Component → Supplier → Reasons, each reason showing its number (on time 95% → 70%, lead time +30%, p chart flag, contract status). Draw it with st.graphviz_chart (rankdir=LR, boxes colored by status) or, if graphviz is unavailable, as a row of st.container(border=True) cards joined by "→". Every box is clickable through a button below the chain ("Open supplier", "Open p chart").
- Below: supplier lead time trend chart (line per selected supplier, shaded normal range) and on time trend.

Analyst
- Chat layout: st.chat_input at the bottom, conversation above.
- Before the first question, show 4 to 6 suggested questions as clickable chips (st.pills), starting with "Which production orders next month are at risk, and why?".
- Each answer is a card: the headline number large, a two sentence explanation, then tabs: Rows | SQL | Definitions used. Buttons: Export to Sheets, Copy SQL.
- When the AI asks a clarifying question or refuses, show it as a calm info message, not an error.
- Show a short step indicator while it works ("Reading definitions → Writing SQL → Checking → Running").
- Interpretation line at the top of every answer, before the number: "I read this as: metric on_time · supplier group Sensors · last 6 months". Each part is a small chip; this is how users catch a misread question in two seconds.
- After each answer, 2 or 3 suggested follow ups as chips ("Break down by supplier", "Same for last quarter", "Write a brief for the top supplier").
- Follow ups keep context (the previous metric and filters) and show what changed: "Changed: period last 12 months → last 3 months". A "New question" button clears the context.
- Thumbs up / down on each answer, saved to a local log (eval/feedback.jsonl) so wrong answers become new eval questions.
- Common synonyms map to defined metrics ("on time delivery", "OTD", "late rate" → on_time; "defect rate" → defect_ppm). If a word matches nothing in metrics.yaml, ask a clarifying question instead of guessing.

Spend and savings
- KPIs: 12 month spend, Hard savings, Cost avoidance (always separate cards, never summed), Spend under management.
- Pareto chart (bars + cumulative line), spend by category, savings by buyer as grouped bars (hard vs avoidance).

Suppliers (if built)
- Ranked table with score 0 to 100 as a ProgressColumn and the top reason in words; weight sliders in an expander; Kraljic 2x2 scatter with quadrant labels.
- Drawer = supplier object page: facts, price trend, OTIF and PPM trends, contract, and the "Write brief" button.

## 7. Charts

- Plotly or ECharts, consistent everywhere. Line for trends, bars for comparisons, Pareto for concentration, scatter 2x2 for Kraljic. No pie charts beyond 3 slices, no gauges, no 3D.
- Title each chart with its finding ("Sensor supplier on time fell from 95% to 70%"), not its topic.
- Label axes with units. Hover shows exact values. Start bar axes at zero.
- Mark targets and control limits as thin dashed lines with a label.

## 8. Text and numbers

- Plain words: "At risk", "Late", "No contract", not codes. SAP codes only in tooltips and the SQL tab.
- Sentence case for titles and buttons. Buttons say what happens ("Send to Sheets", "Write brief").
- Empty states explain what would appear and why there is nothing ("No orders at risk in the next 30 days").
- Loading: st.spinner with a short message; cache engine queries with st.cache_data so pages open fast.

## 9. Theme (.streamlit/config.toml)

The same block as in BRAND.md, "Streamlit theme":

```toml
[theme]
base = "light"
primaryColor = "#2A2470"
backgroundColor = "#FFFFFF"
secondaryBackgroundColor = "#F2F2F6"
textColor = "#17153A"
font = "Inter:https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap"
headingFont = "'Space Grotesk':https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700&display=swap"
codeFont = "'JetBrains Mono':https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&display=swap"
baseFontSize = 15
baseRadius = "medium"
showSidebarBorder = true
redColor = "#BB0000"
orangeColor = "#E9730C"
greenColor = "#107E3E"
grayColor = "#6A6D70"
chartCategoricalColors = ["#2A2470", "#726EA1", "#7A8B99", "#BFBDD4", "#C5CDD4"]
```
These option names are from the Streamlit config.toml reference for 1.68. If the installed version rejects one, check `uv run streamlit config show` and drop only that line.

## 10. Demo readiness

- Design for a 1440 px wide window at 100% zoom; the KPI row and the first table must be visible without scrolling.
- Large readable text for video (at least 15 px base).
- Every number on screen traces to the engine; nothing hard coded.
- A judge or interviewer should get each page's answer in 5 seconds from its title, KPI row and first table.
