# Yupana polish: motion and features

Target screens: `docs/design/07-motion-system.png` to `10-finishing-touches.png` (plus 01 to 06 from UI_DESIGN.md). Brand: `docs/BRAND.md`. Build pieces in `ui/brand.py` and `ui/motion.py`; logic in `engine/`.

Priority: **Must** items ship before the feature freeze. **Should** if time allows. **Could** only if everything else is done and tested.

## 1. Motion system (Must)

Timings follow SAP Fiori's duration classes, so motion feels familiar to SAP users: under 150 ms for direct feedback, 150 to 250 ms for small moves, 250 to 500 ms for large moves, 500 ms and up only for loading.

| Token | Duration | Easing | Use |
|---|---|---|---|
| `--yp-instant` | 100 ms | ease-out | Hover, press, row highlight |
| `--yp-small` | 200 ms | cubic-bezier(0, 0, .35, 1) | Chips, badges, text reveal |
| `--yp-large` | 350 ms | cubic-bezier(.5, 0, .5, 1) | Drawer content, chain trace |
| `--yp-continuous` | 500 ms and up | linear | Counting loader, first start |

Rules:
- Every animation answers a question: what changed, what is loading, what was checked.
- Exits are about 75% of the entrance.
- Play once. Loops only while something is actually loading.
- Tables and numbers people compare never move.
- `@media (prefers-reduced-motion: reduce)` turns every animation off and shows the final state at once.
- Pure CSS keyframes in the CSS injected by `ui/brand.py`. No JavaScript is needed, except the keyboard shortcuts.

Pieces (live demos on the canvas, `07-motion-system.png`):

| Piece | Motion | Where |
|---|---|---|
| Counting loader | The 6 counters light one by one (180 ms apart), gold last, loop | Analyst while thinking; any step over 400 ms; first start |
| Analyst sentence | Fade up 8 px, 250 ms | Top of every page, once per page load |
| Headline count up | KPI value counts from 0, 500 ms, CSS `@property` integer | The first KPI of each page only, once per session |
| Verified stamp | After "checking totals…", scale .85 → 1.06 → 1, 300 ms | Analyst answer, Sheets dialog |
| Counters fill | Flagged counters fill with a 30 ms stagger, 600 ms cap | Data health check cards |
| Cause trace | Chain nodes appear left to right, 250 ms apart | Order drawer |
| Chart draw | Line draws in once; values animate on data change | Charts moved to `st.echarts_chart` (see 3) |

## 2. What-if scenarios on Supply risk (Must)

What-if scenario simulation is a core feature of supply chain control towers. Here it turns Yupana from a report into a decision tool. Target: `08-what-if.png`.

- A "What if…" panel to the left of the results, with:
    - "Orisento ships later by" (0 to 30 days), shown for any supplier picked in the filter
    - "Expedite PO …": pick an open PO and a new date, with an editable expedite cost
    - "Quality back to normal" for a drifting supplier
    - "Safety stock on component" (0 to 200 units)
- Engine: `engine/scenario.py` takes a scenario dict and reruns the production order risk with shifted expected dates, added stock or changed quality. Same code path as the baseline, never a copy.
- Output:
    - an analyst sentence ("If Orisento slips 10 more days, 2 more orders miss their start…")
    - 3 KPIs showing before (struck through) and after
    - a bar chart of value at risk by order, baseline dashed vs scenario filled, labeled "now at risk" or "saved"
- Save scenarios in session state (A, B…) and list them with their totals. "Send scenario to Sheets" adds a Scenario tab. The scenario goes into the URL (`?scenario=`).
- Tests: a zero scenario equals the baseline exactly; more delay never lowers the number at risk; expediting the blocking PO removes the order from at risk.

## 3. Charts on st.echarts_chart (Must)

Streamlit recommends `st.echarts_chart` for new 2D charts. It follows the app theme and animates values when a widget changes the data. Move the supplier trend lines and the what-if bars to it. Give each chart a stable `key` so it doesn't replay its entry animation on every rerun. Keep the series order from BRAND.md: focus series Indigo, the rest Gray, threshold dashed red with a label, normal range as an Indigo 50 band.

## 4. Guided tour (Must)

A 60 second tour for judges and first-time visitors. Target: `09-guided-tour.png`.

- "Take the 60 second tour" in the sidebar, and `?tour=1` in the URL.
- Four steps that switch pages:
    1. Check (Data health)
    2. Find (Supply risk, drawer opened on 1000453)
    3. Explain (Analyst with the saved answer)
    4. Hand off (the Sheets dialog, or the brief when Sheets isn't set up)
- Each step shows a card at the top of the page: the step dots, a one-sentence headline, one sentence with the real numbers, and Back / Next / Skip tour buttons.
- Highlight the analyst sentence with an Indigo 200 ring, using the container's `st-key-` class.
- Step state lives in session state. Works with no API key.

## 5. Finishing touches (Should)

Target: `10-finishing-touches.png`.

1. **Explain any number:** a "ƒx how?" `st.popover` on each KPI with the formula, the actual arithmetic, the input tables, "Open the rows" and "Copy SQL". Text comes from metrics.yaml plus engine values.
2. **Jump to anything:** a search box in the sidebar (selectbox with search, or text input with live updates). Results are grouped into Orders, Purchase orders and Suppliers, each with a status chip. Choosing one opens its drawer.
3. **Act on it:** in the order drawer, Status (Open, In progress, Done) as `st.segmented_control`, plus Owner and Note. Kept in session state and written to the workbook's Owner, Status and Notes columns.
4. **Supplier brief:** the existing brief gets a Cream card with a "Numbers checked" badge (only when every number matches the engine), plus Copy, "Open as email" (a `mailto:` link with subject and body, no sending) and "Add to workbook".
5. **Share the view:** "Copy link" builds the URL with filters and scenario from `st.query_params`.
6. **First start:** while data builds, show the page outline as a shimmering skeleton with the counting loader and "Building the demo data, about 5 seconds".
7. **Demo reset:** a sidebar button that clears statuses, notes, scenarios and the tour, then returns to Data health.

## 6. Keyboard (Could)

`/` focuses Jump to anything; `g h`, `g r` and `g a` go to Data health, Supply risk and Analyst; `Esc` closes the drawer. This needs `st.html(..., unsafe_allow_javascript=True)` with a small fixed script that has no user input in it. Skip it if it fights Streamlit's own focus handling.

## Done means

- All tests pass on Python 3.12, including new tests for the scenario engine, tour steps, brief checks and reduced motion (the CSS contains the media query).
- Playwright screenshots of: every page, the drawer, the what-if panel with a scenario, each tour step, and the KPI popover. Compare them with `docs/design` and list any differences in `docs/PROGRESS.md`.
