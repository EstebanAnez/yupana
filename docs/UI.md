# Yupana UI guide

Users are supply chain analysts, buyers and planners who live in SAP (Fiori and classic GUI), Excel or Google Sheets, and Power BI. Yupana should feel like those tools on a good day: familiar layouts, familiar colors, no learning curve. Build every page from these rules.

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
2. KPI row: at most 4 metrics (st.metric with delta and a sparkline where a trend exists). The most important one sits first (top left). Use st.grid for the row if available, otherwise st.columns(4).
3. Filter bar: one horizontal row: Buyer, Category, Vendor, Period (last 3, 6, 12 months). Filters live in st.session_state so they carry across pages. Show the active filters as a short line ("Category: SENS · Last 12 months") with a Clear link.
4. Exceptions first: the "needs action" table or cards come before any overview chart.
5. Hybrid view: one chart and its table together; selecting a row in the table opens the detail drawer.
6. Detail drawer: st.dialog(position="right") as the object page: header facts, then sections, every number with its source rows.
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
| Bad / negative | At risk order, failed check, OTIF below 90%, p chart drift | #BB0000 | 🔴 "At risk" / "Fail" |
| Warning / critical | Expiring contract, lead time rising, PPM above plant average | #E9730C | 🟠 "Watch" |
| Good / positive | Covered order, check passed, OTIF at or above target | #107E3E | 🟢 "OK" |
| Neutral | Everything without a status | #6A6D70 | none |

Rules:
- Never rely on color alone: always pair it with an icon and a word (color blind users, printed screenshots).
- Use semantic colors only when there is a status. Decoration never uses red, amber or green.
- One brand accent for buttons, links and the selected state: #0F5C8C (deep blue). Charts use the accent for the main series and grays for context; status colors only when the chart shows status.
- Light theme by default (business users and screenshots); dark theme can exist but is not the demo theme.

## 5. Tables (users judge the app by its tables)

Use st.dataframe with st.column_config on every table:
- Money: NumberColumn with "$%,.0f" style formatting; large totals in KPIs as $1.2M.
- Percent: one decimal ("87.4%"). OTIF and health score can use ProgressColumn.
- Trends: LineChartColumn sparkline (for example 12 months of OTIF per vendor).
- Status: a text column with icon + word ("🔴 At risk"), sortable.
- Dates: "Jan 5, 2027".
- Headers in plain English; the SAP field goes in the column help tooltip ("PO number", help "EKKO.EBELN"). This shows SAP fluency without making the table hard to read.
- Default sort = most urgent first. Hide the index. Enable single row selection to open the drawer.
- Every table has a "Download CSV" and, where the Sheets export exists, "Send to Sheets".

## 6. Page by page

Data health
- KPIs: Health score (%), Flagged lines, Spend at stake ($), Checks failing (of 4).
- Four check cards in a row (st.grid or columns): name, count, spend at stake, one line on why it matters, status color.
- Duplicate vendor callout: "Halvorsen Castworks appears twice. Merged, it moves from #14 to #4 by spend" (numbers from the engine).
- Fix list table: check, record, issue, suggested fix, Status (Open / Fixed in SAP / Not an error). Button: "Send fix list to Sheets".

Supply risk
- KPIs: Orders at risk (next 30 days), Value at risk ($), Short components, Suppliers involved.
- At risk orders table first: order, start date, product, short component, supplier, reasons as chips (🔴 Late supplier, 🟠 Lead time rising, 🔴 Quality drift, 🟠 No contract), value at risk.
- Selecting an order opens the drawer with the root cause trail drawn as a short left to right chain: Order → Component → Supplier → Reasons, each reason showing its number (on time 95% → 70%, lead time +30%, p chart flag, contract status).
- Below: supplier lead time trend chart (line per selected supplier, shaded normal range) and on time trend.

Analyst
- Chat layout: st.chat_input at the bottom, conversation above.
- Before the first question, show 4 to 6 suggested questions as clickable chips (st.pills), starting with "Which production orders next month are at risk, and why?".
- Each answer is a card: the headline number large, a two sentence explanation, then tabs: Rows | SQL | Definitions used. Buttons: Export to Sheets, Copy SQL.
- When the AI asks a clarifying question or refuses, show it as a calm info message, not an error.
- Show a short step indicator while it works ("Reading definitions → Writing SQL → Checking → Running").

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

```toml
[theme]
base = "light"
primaryColor = "#0F5C8C"
font = "sans-serif"
baseFontSize = 15
baseRadius = "0.5rem"
showSidebarBorder = true
```
Set chartCategoricalColors to the accent first, then neutral grays, if the installed Streamlit supports it (check config docs for the installed version before using any option).

## 10. Demo readiness

- Design for a 1440 px wide window at 100% zoom; the KPI row and the first table must be visible without scrolling.
- Large readable text for video (at least 15 px base).
- Every number on screen traces to the engine; nothing hard coded.
- A judge or interviewer should get each page's answer in 5 seconds from its title, KPI row and first table.
