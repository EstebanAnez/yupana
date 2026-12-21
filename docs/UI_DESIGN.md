# Yupana UI design: the brand inside the product

Mockups: the "App UI" page of the design canvas (6 screens). Brand rules: `docs/BRAND.md`. Layout rules: `docs/UI.md`. This file says what each new piece is and how to build it in Streamlit. Build new pieces in `ui/brand.py` (one function each) and inject the CSS once from `app.py`.

## The five personality rules

1. **The analyst speaks first.** Every page opens with one sentence that answers the page's question, in Space Grotesk on a Cream panel, with its sources underneath in JetBrains Mono.
2. **Counters are the motif.** Progress, loading and flagged counts are drawn as small round counters. They fill in Indigo; the last one turns gold only when checks pass.
3. **Gold means checked.** At most one gold element per screen: the Verified badge (or "Checks passed"). Never decoration.
4. **Calm severity.** Data quality issues are **Needs review** (orange). Red **At risk** is only for production orders that will stop a line.
5. **Show the work, quietly.** Sources, SQL and formulas in JetBrains Mono, small and gray, always one click away.

## Pieces to build

| Piece | Where | How in Streamlit |
|---|---|---|
| Sidebar brand | All pages | `st.logo("assets/brand/yupana-lockup.svg", icon_image="assets/brand/yupana-mark.svg", size="large")` |
| Numbered demo flow nav | Sidebar | `st.navigation` with titles "Data health", "Supply risk", "Analyst", "Spend and savings", "Suppliers" under a "Demo flow" header, each with a `:material/counter_1:` to `:material/counter_5:` icon (outlined circles). The one line purpose is each page's tooltip: native nav has no subtitles |
| Sidebar health card | Sidebar, under the nav (the sidebar has no bottom slot) | `st.sidebar.html(...)`: "Data health 96.5%", thin Indigo bar, "Data as of Dec 20, 2026", "Synthetic demo data" tag. The score comes from the engine, never hard coded |
| Step eyebrow | Top of pages 1 to 3 and the Sheets dialog | `st.html`: four 7 px dots (done Indigo 400, current Indigo, future Indigo 200) plus "STEP 2 OF 4 · FIND" in 11.5 px caps. Steps: Check, Find, Explain, Hand off |
| Page actions | Top right of the title row | `st.columns([3, 1])`: title left, buttons right. One primary button per page that moves the flow forward ("Next: supply risk", "Ask the analyst why") |
| Analyst sentence | Under the title, every page | `say(sentence_html, sources)` renders a Cream panel with the small mark (inline SVG), the sentence in Space Grotesk 21 px with key numbers in Indigo bold, and a mono source line. Built from engine results, never a fixed string |
| KPI cards | Row of 4 | Keep `st.metric(border=True)` in `st.columns(4)`; CSS makes the value Space Grotesk 30 px. Add the source in `help=` and as a mono caption under the row if needed |
| Check cards | Data health | `st.container(border=True)` each: name, orange "Needs review" chip, count in Space Grotesk 22 px, dollars, a strip of counters (one per flagged record, max 25, orange), and one line of why |
| Merge story | Data health | Container with a small inline SVG: two gray counters (#11, #13) joining into one Indigo counter labeled #4, then the sentence and an "Open duplicate" button |
| Status chips | Tables and cards | Text with a colored dot. In dataframes keep the existing colored pills; outside tables use `chip(label, kind)` HTML. Words are fixed: At risk, Needs review, OK, No data |
| Owners | Fix list | Plain names: initials in a circle can't be drawn in a dataframe cell |
| Charts | Supply risk | Focus series Indigo 2.6 px, comparison series Gray #C5CDD4, threshold as a dashed red line with a label, normal range as an Indigo 50 band. Titles state the finding ("Orisento on time fell from 95% to 70%") |
| Order drawer | Supply risk | Existing `st.dialog(position="right")`, titled "Production order" by the dialog itself. Add: order number in Space Grotesk 28 px with an At risk chip, a short Cream sentence ("29 of 44 radar modules are missing..."), the causal chain with counter dots as connectors, actions as buttons, and "How this was calculated" in mono with the actual arithmetic |
| Analyst answer | Analyst | Question as an Indigo bubble on the right. Answer card: "I read this as" chips, two big numbers, the gold Verified badge "Verified · matches Supply risk" when the answer's totals equal the page engine's, one sentence, tabs Rows, SQL, Definitions, Checks, then feedback and exports. "Ask next" as rounded buttons |
| Counting loader | Analyst and slow steps | The mark drawn as 6 counters that light up one by one, the gold one last, with "Counting… reading EKET, EKBE, LFA1 · 3 of 5 checks". Use `st.status` or a placeholder updated per step; the text names real tables and checks |
| Verified badge | Analyst answers, Sheets dialog, Check tab | Gold #F5B700 pill, Night text, small check in a Night circle. Only shown when the check really passed |
| Sheets dialog | Send to Sheets | `st.dialog`: "Workbook ready", the 11 tabs with one line each in mono, the Verified line read back from the Check tab ("Check tab: 178 of 178 totals match the app" on the demo data), buttons "Open in Google Sheets" and "Download .xlsx" |
| States | Everywhere | First run, loading, empty, error, clarifying question and toast, worded as on the canvas and in BRAND.md. Toasts use `st.toast` |

## CSS (inject once)

Write the CSS in `ui/brand.py` as one string and call `st.html("<style>...</style>")` at the top of `app.py`. Keep it to:

- Classes for the new pieces above (`.yp-say`, `.yp-chip`, `.yp-verified`, `.yp-steps`, `.yp-counters`).
- Metric values: `[data-testid="stMetricValue"]` in Space Grotesk 600.
- Headings already come from `headingFont` in the theme. Don't restyle Streamlit internals beyond metric values.

## Test

- `tests/test_brand.py`: each piece returns HTML with the expected classes, the sentence functions use engine numbers (patch the engine and check the text changes), and Verified only renders when its check passes.
- Playwright screenshots of every page and the drawer; compare against the canvas by eye and list differences in docs/PROGRESS.md.
