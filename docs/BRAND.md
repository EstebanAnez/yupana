# Yupana brand

Yupana is the supply chain analyst that shows its work: it checks the data first, finds the orders at risk, traces why, and hands over a workbook built on live formulas anyone can audit.

- **Promise:** every number traces back to its source.
- **Tagline:** The supply chain analyst that shows its work.
- **Name:** a yupana is an Inca counting board. Counters are the data; the gold counter is the checked answer.

Logo files and usage: `assets/brand/README.md`.

## Personality

The careful colleague who checks before speaking.

| Trait | What it means | Sounds like | Never |
|---|---|---|---|
| Rigorous | Checks the data before it answers | "20 receipts are dated before their PO. They are left out of on time rate." | Pedantic, or a wall of caveats |
| Transparent | Shows the source, the formula and the rows | "From EKBE and EKET, 68 orders. Open the rows." | A number with no way to check it |
| Calm | States severity plainly, in proportion | "5 of 68 orders are at risk: $11.9M." | Alarmist, red everywhere |
| Plain spoken | SAP terms when they help, plain words otherwise | "Duplicate supplier: Halvorsen Castworks appears twice." | Jargon, buzzwords, hype |
| Helpful | Ends with the next step and who owns it | "Next: confirm the merge with the vendor master owner." | Pushy, or advice with no action |
| Humble | Says what it doesn't know and asks | "On time by the first promised date, or the latest one?" | Hedging every line, or bluffing |

## Voice

1. Lead with the number or finding, then the reason.
2. Sentences under 20 words in the app.
3. Name the source: SAP table, check name or sheet tab.
4. Verbs and numbers, not adjectives.
5. Never: revolutionary, magic, seamless, unlock, supercharge, game changer, "AI powered insights".
6. No exclamation marks or emoji in the app.
7. Fixed severity words: **At risk**, **Needs review**, **OK**, **No data**.
8. When unsure, ask one clear question instead of guessing.

| Moment | Write | Don't write |
|---|---|---|
| Data health finding | 12 PO lines have a price unit error. As keyed: $4.47M. Expected: $44.8K. | Huge pricing anomalies detected! |
| Risk headline | 5 of 68 production orders are at risk: $11.9M. Main cause: Orisento's on time rate fell from 95% to 70%. | AI has identified critical supply chain threats. |
| Analyst can't answer | I can't answer that from this data. The closest check is "receipts before PO". Run it? | Sorry, something went wrong. |
| Empty state | No open exceptions. Last checked 9:42 AM. | All good here! |
| Export done | Workbook ready: 11 tabs, live formulas. The Check tab matches the app. | Your amazing report has been generated! |
| Error | Couldn't reach Google Sheets. Your data is safe. Try again or download the .xlsx. | Error 500. |

## Color

Contrast measured against WCAG 2.2 (4.5:1 text, 3:1 graphics).

| Name | Hex | Role | Contrast |
|---|---|---|---|
| Indigo | `#2A2470` | Primary: buttons, links, focus chart series, mark | 13.3:1 on white |
| Night | `#17153A` | Text, dark backgrounds | 15.7:1 with Cream |
| Cream | `#F6F3EA` | Warm light background, text on dark | Indigo on Cream 11.9:1 |
| Gold | `#F5B700` | The checked answer only: logo counter on dark, Verified badge fill | 9.7:1 with Night text |
| Gold on light | `#E3A500` | Logo counter on light backgrounds only | Logo, exempt |

Indigo scale: 50 `#F2F2F6` (sidebar, panels), 100 `#E1E0EB` (borders, table headers), 200 `#BFBDD4`, 400 `#726EA1`, 500 `#4C4787` (hover), 600 `#2A2470` (primary), 700 `#1D194E` (pressed).

Status colors stay as in `docs/UI.md`: At risk `#BB0000`, Needs review `#E9730C` (icon, fill or bold label only, never small text), OK `#107E3E`, No data `#6A6D70`. Always icon plus word.

Charts: series order `#2A2470`, `#726EA1`, `#7A8B99`, `#BFBDD4`, `#C5CDD4`. To make a point, focus series Indigo, the rest Gray. Gold never appears in charts.

Gold rules: it marks only the checked answer; in the app it is a fill behind Night text, never text on a light background; about 5% of a screen at most.

## Typography

| Typeface | Weights | Job |
|---|---|---|
| Space Grotesk | 500, 600, 700 | Wordmark, page titles, section headings, KPI values |
| Inter | 400, 500, 600 | All interface text, tables, labels |
| JetBrains Mono | 400, 500 | SQL, formulas, source references |

All SIL Open Font License, on Google Fonts.

| Role | Font | Size / line height | Weight |
|---|---|---|---|
| Page title | Space Grotesk | 28 / 34 px | 700 |
| Section heading | Space Grotesk | 20 / 26 px | 600 |
| KPI value | Space Grotesk | 30 / 36 px | 600 |
| Body | Inter | 15 / 22 px | 400 |
| Table, label | Inter | 13 / 18 px | 400 (500 headers) |
| Caption, source line | Inter | 12 / 16 px | 400 |
| Formula, SQL | JetBrains Mono | 13 / 20 px | 400 |

Numbers: right aligned in tables, units in the column header. Money as $11.9M in KPIs and headlines, full $11,912,400 in tables and the workbook. Health scores with one decimal (96.5%). Dates as Dec 21, 2026 in the app, ISO 2026-12-21 in exports.

## Streamlit theme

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

## Where it shows up

| Place | Rule |
|---|---|
| App chrome | `st.logo` with the lockup, page icon from the small icon, tab title "Yupana" |
| App copy | Headlines, empty states and errors follow the voice rules; a Verified badge (gold fill, Night text) on answers that passed their checks |
| Sheets workbook | Header rows Indigo with white Inter text; the Check tab shows a gold Verified cell when it matches the app |
| README | Animated lockup header, tagline as the first line, screenshots in the current theme |
| Demo video | Opens on `assets/brand/yupana-intro.mp4`; Space Grotesk titles; ends on the lockup and tagline |
