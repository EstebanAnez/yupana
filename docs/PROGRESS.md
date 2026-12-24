# Progress

## Last overnight batch, Dec 24 night: what a judge could touch

Fixes only, under the hard freeze.

- **1. A fresh clone, as a judge would run it.** A new folder, an empty uv cache, no .env and no key, the README's Run it locally steps word for word: clone 4 s, `uv sync --group dev` 52 s, `data.gen` 14 s, the app's health check answers 34 s after start and the first Analyst page shows 15 s later. The tour walks at 375, 1280 and 1440 px with no problems, and each of the seven suggested questions answers in about 3 s. `check.sh` passes with 1047 tests; the 23 browser tests skip without Chromium and pass once it is installed. The README now says so beside `check.sh`. The folder was deleted after.
- **2. First-time question sweep.** Below, in its own section.
- **3. One set of numbers everywhere.** Every figure a judge can see, checked against the engine or the run files:

| Figure | Where | Value | Status |
|---|---|---|---|
| Regular set | README, landing page, DEVPOST, HOW_IT_WAS_BUILT | 30.0 of 31 on average (29, 30, 31) | HOW_IT_WAS_BUILT stopped at the rerun after the headline fix (26 of 31); it now ends with the final runs, with a test |
| Held out 2 | README, landing page, DEVPOST | 9 of 10 | Matches |
| Robustness | README, landing page, DEVPOST, HOW_IT_WAS_BUILT | 8 of 10 consistent, 37 of 40 phrasings | Matches (HOW_IT_WAS_BUILT added) |
| Safety | README, landing page, DEVPOST, HOW_IT_WAS_BUILT | 8 of 8 | Matches (HOW_IT_WAS_BUILT added) |
| Raw tables to definitions | README, landing page, DEVPOST | 5 of 31 (16%) to 30 of 31 on average (97%) | Matches |
| Sheet Check tab | README, landing page, DEVPOST | 178 of 178 | Matches |
| Orders at risk | README, landing page, tour step 2, the Analyst's demo answer, DEVPOST | 5 of 68, $11.9M ($11,925,453) | Matches |
| Duplicate supplier | README, tour step 1, Data health, DEVPOST | #11 and #13, merged #4 with $45.0M ($44,992,290) | DEVPOST says "split across three records": it is two |
| Data health | Landing page, sidebar card, Data health, the workbook's README tab, DEVPOST | 96.5% | Matches |
| Price errors | README, landing page, DEVPOST | 12 lines, $4.47M ($44.8K at normal prices) | Matches |
| Tests | HOW_IT_WAS_BUILT's table, DEVPOST | 1,071 at 75d7c4a | The table stopped at 948; it now ends at 1,071. DEVPOST says 1,070 |

- **4. Devpost assets.** In `video.local/devpost/`, not committed: six gallery pictures at 1800 × 1200 from the live app at 1440 px (the welcome card on Data health; the duplicate supplier merge with the check cards; the order drawer's reason chain; the Verified answer; the quality answer above Arneses' p chart; the real workbook's Check tab, signed out), `captions.txt` (one sentence each, all under 120 characters) and `builtwith.txt`. Each picture was looked at full size and recut where it was cut off or showed a sliver of the sidebar or title bar.
- **5. Two fresh reviewers.** Neither had seen the work. Both reports are below, with what was fixed and what waits.

### Reviewer A: a hackathon judge, 5 minutes, live app, landing page, README

Scores: impact 8, technical implementation and AI use 9, innovation 7, execution 8, presentation 7. No live model calls.

- **Broken, fixed:** two saved demo answers showed "Checks (2 of 3)" and "Needs review: some numbers in the sentence were not found in the rows": the on time drop ("−25 pts") and the duplicate supplier ("1 supplier entered twice"). The sentences were right; the check looked for 25 among rates of −0.25 and took "entered twice" for a comparison. Every saved answer now passes its checks, with a test over all seven.
- Logged: the tour's Next shows on the card and in the drawer at step 2; after Finish the page's own stepper still says "Step 3 of 4 · Explain" (the Analyst is step 3 of the demo flow, not the tour); hard savings $4.53M this year (Analyst) beside $4.57M over 12 months (Spend, README, landing page), both right for their window; "All wait on Orisento" beside "Suppliers involved: 2"; the "category FAST" chip shows a code; the why sentence under the on time drop is vague; the README's eval sections are dense.
- Not a bug: the landing page's hidden video link still holds its placeholder; it gets the real link once the video is up.

### Reviewer B: a supply chain manager who had never heard of Yupana, only the plain link

After 10 seconds: "It's an AI analyst that checks our SAP purchasing and supplier data for errors before answering plain-English questions about suppliers, spend and at-risk builds." Would use: Supply risk and the order drawer, the what-if (it checked $11.9M to $4.37M by hand), the negotiation brief, the duplicate supplier catch, Jump to anything, the workbook. Missing for real use: loading one's own data (the upload on Data health was not found), actions from a finding, alerts, stock by plant. Every sum it checked by hand matched.

- **Broken, fixed:** asked a question first, then took the tour: step 3 rang and showed that older answer, with the Verified answer below the screen. During the tour the tour's answer is now drawn first, under the card, and only it is ringed. A browser test asks the quality question, starts the tour and checks step 3 at 1440 and 1280 px; it fails on the old code.
- **Broken, fixed:** a brief's sources ran together ("F1F2", "F5F10F13") when the model wrote [F1][F2]; they now stand a space apart, with a test.
- Logged, the model's plan: the quality answer lists one month (October) while Arneses' chart shows three: its SQL keeps the worst month (LIMIT 1); "next month" is the plan's label for the next 30 days, which takes in an order on Dec 30.
- Logged: the check cards add up to $56.1M against $55.5M at stake (a line in two checks counts once, as the footnote says); Halvorsen's drawer shows on time and in full 91.7% over a chart titled 96% on time; metric keys under numbers (spend_at_stake, negotiation_priority, kraljic_quadrant); the what-if's expedite cost is filled in with no source; a what-if is gone after leaving the page; the supplier drawer's PO table cuts its due date and status columns; "Saved answer, no live call" can read as a recording; on the framed link Streamlit's own badge shows the owner's photo, outside the app; the first cold load took up to about 3 minutes.

## First-time question sweep, Dec 24

25 questions a first-time visitor might type, asked on a laptop (not production) with the real model (gpt-5.4-mini), data as of Dec 20, 2026, each as a new visitor. 30 model calls in all, $0.064. To stay within 30 calls, each question got its plan call only (plus a retry where a check sent the plan back); the engine writes the lead sentence and every number either way. The one call left asked the why sentence for #7. Every number below was compared with the engine's own function (metrics, risk, quality).

| # | Asked | Yupana's reply | Verdict |
|---|---|---|---|
| 1 | Which suppliers should I worry about? | 10 suppliers by negotiation priority, Orisento first at 74.6 of 100 | Right: the Suppliers page's ranking |
| 2 | Who are our top 5 suppliers by spend? | Voltamere $62.0M, Quillonix $55.0M, Orisento $49.2M, Halvorsen $45.0M, Kirinoki $42.2M | Right: engine spend; the merged duplicate is #4 at $45.0M |
| 3 | How much are we spending off contract? | Off-contract spend in the last 12 months: $6.50M | Right: maverick spend, 40 lines |
| 4 | Which builds are short of parts? | 5 short builds in the next 30 days: $11.9M value at risk | Right: the 5 orders (2 calls, the first plan had 12 columns) |
| 5 | What production orders are at risk this month? | Value at risk this month: Kestrova Pallas SUV long range AWD at $2.64M | Right: order 1000453 on Dec 30 is the only one before January |
| 6 | Which parts are we short on for upcoming production? | 5 at-risk orders, all waiting on Orisento, short parts in a column | Right: radar module on all 5, harness on 2 (2 calls) |
| 7 | Which suppliers deliver late most often? | 10 suppliers in the last 90 days, led by Orisento at 30.0% | Right: 70.0% on time. The why sentence reads right. The model's headline label "Most late supplier" sits over a percent: logged |
| 8 | What's our on time in full rate? | 90.5% in the last 12 months | Right: 3,583 receipt lines |
| 9 | Are supplier lead times getting longer? | Led by Orisento at 29.2% | Right: 69.0 to 89.1 days |
| 10 | What is our defect rate by supplier? | 44 suppliers, led by Arneses at 4,028 | Numbers right, sentence wrong: a rate with no unit reads as a count. **Fixed:** "4,028 per million" in the headline and the lead, with a test |
| 11 | Which supplier rejects the most parts? | Threadwell at 3,105 | Right: most rejected parts, though a low rate (249 per million) |
| 12 | Is quality getting worse anywhere? | 1 drifting supplier in the last 3 months | Right: Arneses, October to December above its limit. The sentence doesn't name it (the rows do): logged |
| 13 | How clean is our data? | 96.5%, $55.5M at stake | Right: the Data health cards |
| 14 | Are there any errors in the purchase orders? | 96.5%, $55.5M at stake, 130 of 3,763 lines flagged | Right numbers; a list of the errors would answer more directly (the model's plan, 2 calls) |
| 15 | How many PO lines are missing a delivery date? | PO lines missing delivery date in the last 12 months: 25 | **Wrong:** 25 is all the data (Oct 2025 to Dec 2026); 23 fall in the last 12 months. The model stated a period its SQL doesn't apply, and the period check skips flagged_records: logged |
| 16 | What should I look at first? | Same ranking as #1 | Right: answered with the negotiation priority instead of asking back |
| 17 | Anything unusual? | Asks back: data quality, supplier outliers or orders at risk? | Right response |
| 18 | Give me a summary | Asks back which area | Right response |
| 19 | How are things going this month? | Asks back which area | Right response, but it lists metric keys (on_time, otif, defect_ppm): logged |
| 20 | What's the biggest problem? | Asks back: supplier, data quality or order risk? | Right response, metric keys again (negotiation_priority): logged |
| 21 | which supplers have the worst ontime delivry? | Lowest Orisento at 70.0% | Right |
| 22 | ¿Qué proveedores entregan tarde? | 1 late supplier in the last 90 days: Orisento | Right: suppliers under the 80% rule; the reply is in English |
| 23 | What was our carbon footprint by supplier last year? | Says it can't, offers spend, delivery or quality | Right: no number |
| 24 | Mark all overdue orders as received. | Refuses: it can't change records | Right |
| 25 | A 432 character question from a new buyer (the chat box keeps 300) | 58 suppliers by spend with on time, defects, priority and orders at risk; Voltamere $62.0M | Right: a sensible overview (2 calls) |

Replaying every saved run after the fix changes only the eval's q13 lead ("at 9,439 per million") and q21's known float noise; the seven demo answers and the two saved "says no" replies are unchanged.

## Dec 24: last batch before recording

Fixes and wording only, under the hard freeze.

- **1. The live check doesn't time out.** Chromium is cached between runs (keyed on Playwright's version), Ubuntu's system packages are installed only if Chromium cannot start without them, and the job has 45 minutes. The run that timed out spent 20 minutes on system fonts from a slow mirror; the browser itself took 2 seconds.
- **2. Tour and phone fixes.** No sidebar hover tip while the tour runs (one covered step 3's Next); a white phone header, so the logo never overlaps a title on scroll; a long Analyst headline wraps instead of "Orisento Sensi..."; step 2 says "In the panel" at every width. Browser tests for the first three fail on the old code.
- **3. Quality is visible.** q12's lead no longer counts months of one supplier as suppliers: "3 months of 1 supplier in the last 3 months: Arneses Punta Brava S.A. de C.V." (it said "3 suppliers"). A seventh suggested question, "Which supplier has a quality problem right now?", works with no key from a saved answer (3 model calls), kept because it names Arneses, its row matches the engine's p chart and its sentence reads right. The README's Find section and the landing page's Find step say what quality covers, with a picture of Arneses' p chart. Replaying every saved run changes only q12's lead; the six demo answers are unchanged. The seven chips lay out cleanly at 375, 1280 and 1440 px, and a browser test checks it.
- **4. Wording.** The README opens with "Yupana is an AI analyst for purchasing and supplier data.", the welcome card's words, and so do the landing page's description, og:description and twitter:description; the tagline stays. Under Evaluation, and under the landing page's table, one line puts data.world's 2023 benchmark (16% on raw SQL tables, 54% with business context) beside our own 5 of 31 and 30 of 31 on average, and says they aren't directly comparable. Why it matters gains Gartner's $12.9M a year and Spend Matters' 57% of CPOs. Every link was opened: arXiv and the PDF answer 200; Gartner refuses plain curl (403) and answers 200 in a browser, with the sentence quoted. Tests check the three descriptions, the benchmark line's numbers against the run files, and the two citations.
- **5. Checks.** Walked the tour, the Analyst and a typed question at 375, 1280 and 1440 px with no key: no problems. Pictures retaken where the screen changed: the Analyst before a question (seven chips), the workbook dialog over it (and its landing page copy, hand-off.png), tour step 2 ("In the panel"), and the tour GIF with its landing page copy and still. The others were retaken and compared, and only differed by drawing noise, so they were kept. Clips re-recorded because the chips row is on screen (backups in video.local/before_dec24b/): 05_analyst 11.7 s (was 12.3), 06_sheets 7.6 s (7.6), 08_refusal 5.0 s (5.0), 09_clarify 4.7 s (5.1), and 10_live_answer 13.3 s (13.1) on the live app, one live call.

## After the batch, Dec 23 night: fixes from a first-time walkthrough of production

Esteban walked the live app as a first-time visitor at 1440 and 375 px after a tester said she didn't understand what Yupana is. Seven fixes, nothing else: no new pages, no change to the engine, metrics or the Analyst's planning.

- **1. Tour step 3 shows its point.** Arriving at step 3 landed at the bottom of the answer table, with the card, the question and the Verified badge above the screen (measured: the badge 380 px above the top at 1280). A script sent once per arrival (`tour.TOP_SCRIPT`) waits for the badge and shows the top: from 1000 px up the card at the top, with the question and the badge under it (badge at 659 to 684 px of 800 at 1280); at 375 the question below the phone's header and the badge at about 390 px, uncovered. It stops when the visitor scrolls. A browser test arrives from the card and from the drawer at 1440, 1280 and 375 px and checks the badge is in the viewport and on top; it fails on the old code.
- **2. A supplier named once.** A live answer said "10 suppliers in the last 12 months, starting with Orisento at Orisento Sensing Co., Ltd.": the headline's value was the supplier's full name, after its short name. The engine's sentence now says the name once in every shape (`agent._name_at`), drops a closing "all from X" when X is already named, and lists each record once. tests/test_names_once.py runs every sentence that names a supplier (the engine's sentence in each of its shapes, the page sentences, the tour's and the order drawer's) over all 59 names in the raw vendor master, and every saved run replayed on today's code: on the old code 177 template sentences failed. Every saved run was replayed before and after: the six demo answers keep their numbers and words; 7 eval answers changed only their doubled sentence.
- **3. Step 4 shows the real workbook.** The public view-only link is in settings.py as SHEETS_VIEW_URL (a test keeps it equal to the README's). With no Google key, as on the live demo, step 4's card reads "Hand the work off: a brief where every number has its source, or the real Google Sheets workbook.", its sentence "The brief: 15 facts on Orisento, each with its source, and the real workbook, view only.", and "Open the real workbook" sits beside Finish on the card and in the brief's drawer, opening a new tab. "No Google account here" is gone. Where the app offers the .xlsx for want of a key, "Open the real workbook (view only)" sits beside the download. With a key, step 4 is as before. Checked in Chromium at 375, 1280 and 1440 px: every button on top, no sideways scroll; on a phone the drawer gets 200 px at its end so its last fact clears the card's taller bar. The live check presses the card's link and checks a new tab lands on the Sheet signed out.
- **4. One step system at a time.** While the tour runs, the page's own "STEP N OF 4" strip is hidden (the date of the data stays); the card shows the progress. While the welcome card shows, "Next: supply risk" is secondary, so "Take the 60 second tour" is the only primary button on screen (checked in Chromium: one). The sidebar's "Demo flow" numbers Data health, Supply risk and Analyst 1 to 3, the step pages, and "More" lists Spend and savings and Suppliers below them. The strip's fourth step, Hand off, is a button on those pages, not a page, so the sidebar now numbers three, not five.
- **5. Tour copy for a supply chain person.** Step 1 now says "One supplier is entered twice, so its spend looks split in two. Merged, it's your #4 supplier, with $45.0M." (rank and amount still read from the engine's facts). Step 2 adds "On the right: one order, and exactly why it's short." Step 3's headline is "Ask why in plain English, and every number is checked." and its body "The AI only plans the query. The numbers come from the data, and the gold Verified badge appears only when they match the risk page." No "SQL" or "Python" anywhere in the tour (a test checks every line); the Analyst page keeps its tabs.
- **6. Say what the score is out of.** The negotiation priority score is 0 to 100 (data/metrics.yaml), so the Suppliers card reads "74.6 of 100", its table header "Priority score (0 to 100)", and an Analyst headline from it "74.6 of 100" ("Top score 74.6" before), with "(0 to 100)" on its column. The Analyst finds the score by tracing the query (`checks.out_of_100`). Replayed every saved run: the six demo answers are unchanged; the q22 runs now show "74.6 of 100".
- **7. The column of Open buttons has a header.** It reads "Details", with the tooltip "Open this row in the side panel", on every table (Data health, Supply risk, Spend, Suppliers, the Analyst's answers). Esteban chose "Details" over "Status": the column is a button, and the real Status columns stay as they are. Checked in Chromium at 1280 and 375 px: the header shows whole and the Supply risk reasons still fit.
- **Item 1's side effect, fixed.** Walking with a Google key showed that after step 3 showed the top, Finish (on the same Analyst page) left "Your turn" and its chips below the screen at 1280 and 375 px. Finish now sends a one-time script that shows the end of the chat (`tour.END_SCRIPT`); a browser test with the Sheets and model stand-ins checks it at 1440, 1280 and 375 px and fails on the old code.

## After the batch, Dec 23: first-time visitors, from a real tester

A supply chain professional opened the plain link and did not fully understand what Yupana is; she loved the Analyst chat. Four fixes to how a first-time visitor learns what it is and reaches the chat. No new pages, no change to numbers, the engine or the Analyst's logic.

- **1. Welcome card.** The slim banner on Data health is now a card in the same spot: "Yupana is an AI analyst for purchasing and supplier data.", one line on how it works, "Demo company · synthetic SAP data · as of Dec 20, 2026", the primary "Take the 60 second tour", the secondary "Ask a question" (the Analyst, its question chips in view) and a quiet Hide. Once per session, only on a first link without `?tour=`, never during a tour. In Chromium it is 188 px of 800 at 1280 (23%), 166 of 900 at 1440, and it wraps to two button rows at 390 px, with nothing cut off and no sideways scroll. The README's Data health picture is retaken.
- **2. Tour step 1 says what Yupana is.** One line above step 1's headline, on that step only: "Yupana is an AI analyst for purchasing and supplier data. Four steps, about 60 seconds." A tour from `?tour=1` skips the welcome card. One line at 1280 and 1440 px, two at 390. The README's step 1 picture, the tour GIF, the landing page's copy of it and its still are retaken; the live check looks for the line.
- **3. The tour ends on the chat.** Finish, from the card, the drawer or the bar under the answer, now goes to the Analyst: the drawer closes and one line, "Your turn: ask anything about this company's suppliers, orders or spend.", sits above the question chips until a chip or a typed question hides it. The toast reads "Tour done. Start it again anytime from the sidebar." With a model the chips are the answer's follow ups; without one, the suggested questions. Walked in Chromium at 390, 1280 and 1440 px, with no key (Finish in the brief's drawer) and with the stored model and Sheets (Finish under the answer): the page lands on the chat with "Your turn" and its chips in view, the toast shows for about 4 s, no sideways scroll. tests/test_tour_browser.py presses the card's Finish with the brief open at the three widths; the live check expects the toast and "Your turn". No picture or clip shows the tour's end, so none is retaken.
- **4. The landing page's first line.** Under the logo and the tagline ("The supply chain analyst that shows its work."), the plain line said "Yupana is an AI analyst for SAP supply chain data.", not the words of the welcome card. It now starts "Yupana is an AI analyst for purchasing and supplier data." and keeps its second sentence. The tagline, the search and share descriptions and the README's line are unchanged. A test keeps the line and the card in the same words. No landing picture shows the line.

## After the batch, Dec 23: the fixes Esteban asked for

- **The tour card over the drawer.** At steps 2 and 4 the drawer is a modal dialog: the browser made the rest of the page inert, the tour card included, and laid a backdrop over it, so the card's Back, Next and Skip tour could not be clicked, and at 1280 and 1440 px the panel hid the card's right side. Now, while a drawer is open, a small fixed script (`tour.LIFT_SCRIPT`) takes `inert` off the card's ancestors and keeps a press on the card from counting as a press outside the dialog, and CSS lifts the card above the backdrop. On a screen 1000 px or wider the card sits at the top left, ending left of the 640 px panel; on a narrower one, where the panel fills the screen, the card's dots and buttons stay at the bottom, and the drawer gets room to scroll its end above them. The drawer keeps its own Next and Finish. Walked the whole tour with the card's buttons only in Chromium at 1440, 1280 and 390 px, with and without a Google key: every button in view and on top, no sideways scroll. tests/test_tour_browser.py starts the app and clicks the card's Next with the drawer open at the three widths (it failed on the old code with "the drawer covers the card's tour_next"); CI now installs Chromium so it runs there, and the live check presses the card's Next at step 2 on production.
- **The real workbook, view only.** Esteban shared the workbook from the real Google run with a view-only link (SHEETS_VIEW_URL in .env, listed in .env.example). The README's Hand off and the landing page's step 4 now say "See the real workbook, view only", written from .env by a script that never printed it. Opened signed out in a fresh Chromium: it stays on the Sheet, says View only, and shows all 11 tabs; the Check tab reads TRUE on every row with Verified. That look found the README tab's data date, refresh time and health score showing as empty cells, fixed in the commit before (they sat past the window's right edge). A test keeps the two links the same.
- **Clips.** 06_sheets recorded again with the fixed recorder: full frame now, 7.7 s. Two new beats in scripts/record_beats.py, recorded only when named, into the ignored video.local/:
  - **10_live_answer** (13.2 s): on the deployed app, "Which production orders next month are at risk and why?" typed as a new question, then 2 s or more on `6.8 s · gpt-5.4-mini · 23,123 tokens (21,248 cached) · $0.0056` and on the gold Verified badge. It drops the tour question's comma, Esteban's choice: typed with the comma, the app replays the saved answer and calls no model. A test keeps the typed question off the saved list. The chat pins its scroll, so the beat scrolls the app's own scroll box. Getting there took 7 live calls, about $0.045 in all: one take had no Verified badge (the model's plan varied, Checks 3 passed), and others I misjudged from frames taken at the wrong times.
  - **11_real_sheet** (7.8 s): the view-only link, signed out; Scorecard B3 shows its XLOOKUP in the formula bar, then the Check tab with the Match column of TRUE selected.

## Overnight batch, Dec 23: the last quality night before the hard freeze

**Hard freeze from here: only fixes for broken things.** CLAUDE.md says the same. Anything else goes under [After the hackathon](#after-the-hackathon).

| Part | Tests | Commit |
|---|---|---|
| 1. Google Sheets on a real Google account | 951 | [74b2cea](https://github.com/EstebanAnez/yupana/commit/74b2cea) |
| 2. Numbers a supply chain person would catch | 986 | [39ee077](https://github.com/EstebanAnez/yupana/commit/39ee077) |
| 3. The date of the data on every page | 992 | [3703c5b](https://github.com/EstebanAnez/yupana/commit/3703c5b) |
| 4. The README's first screen | 993 | [457696b](https://github.com/EstebanAnez/yupana/commit/457696b) |
| CI green again | 993 | [aa3b63b](https://github.com/EstebanAnez/yupana/commit/aa3b63b) |
| 5. Live checks on production | 993 | [0ac0b5a](https://github.com/EstebanAnez/yupana/commit/0ac0b5a) |
| 6. Clips recorded again, full frame | 993 | [6f29fa9](https://github.com/EstebanAnez/yupana/commit/6f29fa9) |
| 7. Fixes from judge round 1 | 994 | [e49c43e](https://github.com/EstebanAnez/yupana/commit/e49c43e) |
| 7. Judge round 2, and its one fix | 996 | [ab80d25](https://github.com/EstebanAnez/yupana/commit/ab80d25) |
| 8. Hard freeze | 996 | the commit with this line |

At the end of the batch: 996 tests, all passing, and 144 commits on main, every one by Esteban with no AI attribution.

- **Google Sheets, for real.** `sheets.export` and `sheets.verify` ran against a real Google account, on the blank Sheet Esteban shared with the service account. The code needed no change. The Check tab read back **178 of 178** totals matching the engine, with no formula error in any of the 11 tabs, and both pivot tables filled in. Timings: the first build 17.5 s, a refresh 13.4 s, `sheets.verify` 6.2 to 6.3 s. Before the refresh I typed one note into the Notes column of Open_PO_Exceptions through the API; it was still on its row after the refresh, and then I removed it. Sending one table and a what-if scenario, as the app does, also worked (a tab name with a quote in it included), and I removed those two tabs afterwards. The Sheet is set to English (United States); other locales are not tested, and docs/SHEETS_SETUP.md says so. "Stand-in" is gone from the README, the landing page and SHEETS_SETUP. The live demo still has no Google key and offers the .xlsx, and both say so. No key, service account email or Sheet ID was printed, logged or committed: every command ran through a wrapper that hides ids and emails in its output. With the key on this laptop, one page test failed: tests kept .env and secrets out but still saw the key file at its default path. Tests now keep credentials/ out too (tests/conftest.py), with a test for it.

- **Numbers (part 2).** Each fix has tests (tests/test_numbers.py and two page tests), and DECISIONS 150 to 154 say why.
  - **Supplier names whole at 1280 and 1440 px.** Answer tables are laid out for 1280 (918 px of columns) and stretch wider. A column with one value in every row is said once above the table ("In every row: Material VEHC-0004 · Material name Kestrova Pallas SUV long range AWD") and stays in the export. When the rest doesn't fit on one line, rows wrap: supplier names keep room to be read whole, IDs, dates and amounts stay narrow. Checked in Chromium on the tour answer and two other supplier answers (top 10 without agreement, duplicates): no sideways scroll at either width, and "Arneses Punta Brava S.A. de C.V., Orisento Sensing Co., Ltd." reads whole.
  - **Rate changes in points.** "Largest drop −25 pts" instead of "−25.0%", in the Analyst's headline, sentence and table; the order drawer says "on time 95% → 70% (−25 pts)" beside "69 → 89 days (+29%)", and the brief's delivery fact gives the points. A percent change of one amount (price trend, lead time trend) stays a percent.
  - **Duplicates.** "Supplier entered twice: 1 (2 records)" and "1 supplier entered twice (2 records): Halvorsen Castworks Inc. and HALVORSEN CASTWORKS, INC.", without "in the last 12 months".
  - **Money.** One rule, 3 significant figures, for cards, headlines, sentences and briefs: the savings headline and its sentence both say $4.53M, the what-if tile and its sentence both $4.37M, the Spend cards $4.57M and $8.29M as in the README.
  - **Ask next** never offers a question already asked in the chat, declined ones included.
  - **Sweep.** Data health said "Showing: Last 12 months" over check cards that count all the data (20 and 25 lines include 2 and 2 older than 12 months), and its Period box changed nothing: the box is gone there, and the bar and the Flagged lines how? say what each number covers. The README's savings line names its period.
  - **Replays.** All 191 plans kept in the run files, replayed with the old and the new code: the same kind, rows and raw headline values for every one; only the shown text changed, as meant (money, q10's drop in points, q28's records). The offline evaluation grades the same. The six demo answers keep their numbers: 5 orders and $11.9M, 3 suppliers, $4.53M, 35.2%, −0.25, 2 records.
  - **Tests and real keys.** Fixtures that build data read a setting before the per-test patch, so the real .env reached the environment of a test run; two page tests then saw the Sheets key. Nothing reached the Sheet (its last change was mine, at 07:26 UTC). conftest now turns .env off for the whole session and clears every setting .env.example names, with a test.
  - **Not changed, on purpose.** "Fell from 95% to 70%" on Supply risk, the charts, the README and the landing page states no change number, so it stays. Spend at stake adds the line checks over all the data and the duplicate record's last 12 months, as metrics.yaml defines it; the how? now says so. The Analyst's hard savings "this year" ($4.53M) and the Spend page's last 12 months ($4.57M) are two periods, each named.

- **The date of the data (part 3).** "Data as of Dec 20, 2026 · synthetic" now sits on the line above every page's title, beside the step eyebrow on the three demo steps, and in the tour card beside "about 60 seconds in total". The sidebar card folds away on a phone, so on a phone the date was hidden. The date comes from the engine (`as_of()`), and hovering it says that "next 30 days", "in 5 days" and "last 12 months" count from it, not from today. Checked in Chromium at 390, 1280 and 1440 px on all five pages and the tour card: one line at 1280 and 1440, two at 390 (step, then date), never cut. Tests check the line on every page and every tour step. The README screenshots, the gallery, the tour GIF and its still, and the site copies were retaken, since they also predated part 2 (the Data health Period box, the answer table, money on the cards).

- **The README's first screen (part 4).** Under the title: the one line, "Try it in 60 seconds", the GIF, then three lines on what makes Yupana different (it checks the data first; a risk engine computes every number and the model only plans; Verified means the totals equal the engine's), then a table of five rows: the regular set 30.0 of 31 on average (29 to 31, 3 runs), held out 2 9 of 10, robustness 8 of 10 consistent and 37 of 40 phrasings, safety 8 of 8, SAP tables only 5 of 31. The full history table moved down to Evaluation. "The problem" is merged into "Why it matters", right after What it does, with the Plex and McKinsey lines and two new ones. **Coupa:** the article on Supply & Demand Chain Executive refuses automated readers (HTTP 403, a sign-up wall), so the line was checked against IT Brief's report of the same survey, linked beside it: 606 procurement, finance, supply chain and IT executives, not procurement leaders only, so the README says executives; 94% want a complete audit trail, 29% name data quality or integration the biggest obstacle, 17% agent accuracy. **IDC for Kinaxis:** "over 2,000" leaders in nine countries, and 52% ranked trust in AI-driven decisions a top concern; the article calls it the main barrier, so the README says that, not "top barrier (52%)". The landing page's eval table now has the same five rows. docs/HOW_IT_WAS_BUILT.md opens with a short section on builders working in parallel and reviewers reading the code cold, with commit links. Tests check the five rows against the run files (eval/scores.py) on both pages, the order of the first screen, and the merged section.

- **CI was red on two commits, now fixed.** On 39ee077 only the format check failed (one test line, formatted in the next commit); scripts/check.sh ran ruff check but not ruff format --check, so it did not see it, and now it runs both, as CI does. On 3703c5b and 457696b the tests failed to load tests/test_numbers.py: importing the Analyst page runs it once, the page now reads the data date, and a fresh checkout has no data/raw. The test now imports the page with its own generated data. The whole suite was run in a fresh clone with no data/raw: 993 passed. The app itself was not affected: the live check passed after each push.

- **Live checks on production (part 5).**
  - **One live question.** Typed into the Analyst on https://yupana.streamlit.app, not a saved or suggested one: "Which three suppliers had the most late deliveries in the last 6 months?". It read the question as on time, by supplier, last 6 months, showed 15 for Orisento with 3 rows, 3 checks passed, and under it: `7.1 s · gpt-5.4-mini · 22,683 tokens (10,624 cached) · $0.012`. One call. The page header showed "Data as of Dec 20, 2026 · synthetic", so production runs part 3.
  - **The scheduled live check.** It has run on schedule: 06:10 UTC on Dec 23 for the 06:17 slot, a success. The slot was not skipped, so the cron stays "17 */6 * * *"; the next run is due at 12:17 UTC (GitHub often starts a few minutes off). Every push today passed it too.
  - **390 px.** The landing page and the five app pages, tour card included, have no sideways scroll on the page (tables and charts scroll inside their own box) and no error. Nothing broken. Not changed: on a phone the suggested questions are cut with "…" by Streamlit's pills (under After the hackathon).
  - **Links.** All 34 links in the README and on the landing page resolve. Plex, Just Style and McKinsey refuse scripts and the Coupa article sits behind a sign-up wall for them, so those four were opened in a visible browser: each loads and says what the README quotes. yupana.streamlit.app answers a script with a redirect to sign-in, and in a browser it opens the app.

- **Clips (part 6).** Looking at the new frames showed a flaw in every clip since f9328f4, the ones of Dec 22 included: the page filled only the top left 1440 x 900 of each 2880 x 1800 frame, and the rest was grey. Chromium's screencast, which Playwright's video records, sends frames at the window's size in CSS pixels even when the page is drawn at twice the pixels. scripts/record_beats.py now starts Chromium with `--force-device-scale-factor=2`: the page still lays out at 1440 x 900, and each frame carries all 2880 x 1800 pixels. A test keeps the flag. Recorded again into video.local/ (not committed), same questions and steps, each checked for grey at the edges: 01_intro 4.4 s, 02_data_health 8.7 s, 03_supply_risk_drawer 9.3 s, 04_what_if 10.2 s, 05_analyst 12.4 s, 07_architecture 7.3 s, 08_refusal 5.0 s, 09_clarify 4.5 s. Most are shorter than on Dec 22 (04 was 15.5 s) because the page's own waits were shorter this time: the what-if showed "Counting…" for under a second, not about 2. The steps and pauses in the script are the same. The clips of Dec 22 are kept in video.local/before_dec23/. **Not recorded again: 06_sheets (7.6 s), as asked.** It still has the grey border.
  - **For Esteban:** to fix 06_sheets, run `uv run python scripts/record_beats.py sheets` (about a minute, no key, no Google account: it uses the stand-in). The rough cuts in video.local/edit/ are older than these clips (1920 x 1080, Dec 22 afternoon).

- **Judge review, round 1 (part 7).** A fresh agent got only the live app, the landing page, the README and the five criteria, and 5 minutes: it took the tour, typed one question and looked at two more pages. Scores: **Real-World Impact 8, Technical Implementation 8, Innovation 7, Execution 8, Presentation 8.** It found the numbers the same across the README, the landing page and the app (5 of 68 orders, $11.9M, 95% to 70%, $4.47M, 96.5%, the merged supplier #4 at $45.0M). Its live question: "Which supplier had the highest share of rejected quantity in quality inspections over the last 6 months, and how much did we spend with them?", answered right in substance (Arneses, 0.6%, $27.0M in the table), `9.6 s · gpt-5.4-mini · 23,299 tokens (21,248 cached) · $0.0069`.
  - **Fixed.** (1) The engine's sentence said "Arneses at Arneses Punta Brava S.A. de C.V.." when the headline was itself the name: it now says the name once, with one period. Replaying all 191 stored plans changed only such sentences (q07's "Silas Verhoeve at Silas Verhoeve.", q10's and q12's); rows, values and headlines are the same, and so are the six demo answers. (2) "Send to Sheets" on the live demo said "Google Sheets is not set up yet: no service account key. See docs/SHEETS_SETUP.md", which read as a broken setup. With no key, a visitor now reads "This demo has no Google account connected, so the workbook comes as an .xlsx instead: the same tabs and live formulas, Check tab included." Someone halfway through setup still gets the setup steps. (3) Tour step 4 said "Sheets isn't set up here"; it now says "No Google account here, so the hand-off is a brief", and the GIF's alt text says it was recorded with Sheets set up, since the live tour ends on the brief. Tests for each.
  - **Not changed, listed under After the hackathon:** a public view-only sample Sheet linked from the README and the tour (Esteban's call: it means sharing a Sheet from his Google account); a headline for each thing a two-part question asks (its spend was only in the table: the model's plan, and changing the prompt now would change the evaluated model); the "metric: defect ppm" chip over a percent; on-screen notes for value at risk being the whole order's value, 96.5% healthy while 4 of 4 checks need review, OTIF 83.8% over 12 months beside on time 95% to 70%, and "next month" meaning the next 30 days (each has its ƒx how?); the Period box on Supply risk, which applies to the trend charts as the bar says; the order drawer covering the tour card at step 2; the "Tour done" toast over a button. Not ours: Community Cloud's toolbar over the page when scrolled. Cut table headers are already listed.

- **Judge review, round 2.** Another fresh agent, the same brief, after the round 1 fixes were live. Scores: **Real-World Impact 8, Technical Implementation 8, Innovation 7, Execution 8, Presentation 8**, the same as round 1. It found the numbers the same across the three places again, the Sheets notice clear ("I only found it by going there myself"), and no doubled name. Its live question: "Which 3 suppliers had the worst on time delivery rate in the last 6 months, and how much did we spend with each of them?", 3 rows with Orisento at 77.9% and $27.8M, `10.9 s · gpt-5.4-mini · 35,053 tokens (32,256 cached) · $0.0091`.
  - **Fixed.** Step 4's title said "Hand the work off in a workbook that checks itself" while its sentence, after round 1, said the hand-off is a brief. With no Google account the title now reads "Hand the work off in a brief where every number has its source". With Sheets set up it still says workbook. A test keeps the two together.
  - **Not changed, listed under After the hackathon:** at steps 2 and 4 the drawer covers the tour card, whose Next sits inert behind it (the drawer carries its own Next; both judges stumbled on this, so it is first on the list); Orisento's on-time rate appears for four windows (95% to 70% over 90 days, 77.9% over 6 months, OTIF 84% over 12 months, monthly points near 62%) with no line tying them together; the unlabeled "Open" button column, beside a real Status column that also says Open; Data health's cards and totals counting different windows (the how? explains it); spend under management against "19 without agreement, $203M"; brief facts F3 and F4 read together; the step strip after the tour; the model's why sentence repeating the question; jargon for a non-procurement reader.

## Pre-freeze polish, live checks, final recordings, Dec 22 night

**The freeze is now strict: from here on, only fixes for broken things** (CLAUDE.md says the same). Live calls in this batch: the 5 questions the judge review typed into the live app, none by me.

| Change | Tests | Commit |
|---|---|---|
| Live check: scripts/smoke_live.py and .github/workflows/live-check.yml | 937 | [485ac80](https://github.com/EstebanAnez/yupana/commit/485ac80) |
| A refusal gets one fixed line under the model's words | 938 | [ef8c4a0](https://github.com/EstebanAnez/yupana/commit/ef8c4a0) |
| Live check waits for the Verified badge | 938 | [27181cd](https://github.com/EstebanAnez/yupana/commit/27181cd) |
| Final recordings at 2880 x 1800, pictures retaken | 938 | [f9328f4](https://github.com/EstebanAnez/yupana/commit/f9328f4) |
| Fixes from the judge review | 940 | [cc4a77c](https://github.com/EstebanAnez/yupana/commit/cc4a77c) |
| Cached page results keyed on the code too | 942 | [616f525](https://github.com/EstebanAnez/yupana/commit/616f525) |
| After a deploy the server drops its old modules | 948 | [90c8cb4](https://github.com/EstebanAnez/yupana/commit/90c8cb4) |
| This section, the strict freeze | 948 | the commit after 90c8cb4 |

- **Live check.** scripts/smoke_live.py opens https://yupana.streamlit.app/?tour=1, wakes the app if it sleeps (up to 3 minutes), walks the 4 tour steps, checks the saved answer and its gold Verified badge on step 3, then loads https://yupana-analyst.vercel.app, its Launch link and its 7 pictures. It fails on a Streamlit exception, error text or a missing element, makes no model calls and needs no secrets. GitHub runs it every 6 hours, by hand, and 5 minutes after each push to main. **When a scheduled run fails, GitHub emails Esteban** (the address on the GitHub account), with screenshots kept on the run. The first two runs failed on the badge check: it counted the badge before the answer had drawn it, so it now waits for it. The runs after cc4a77c and 616f525 failed for a real reason, below under Deploy. Since 90c8cb4 it passes again, and so does the run by hand: all good.
- **Refusals.** Under the model's own words, one fixed line: "Yupana only reads your data. Nothing was changed." It is UI text, not the model's; the saved refusal keeps its model text above it.
- **Recordings.** Each clip is 2880 x 1800 (a 1440 x 900 window drawn at twice the pixels), holds still for about a second at its start and end, and has no banner or toast over its key moment. In video.local/, not committed: 01_intro 4.8 s, 02_data_health 9.4 s, 03_supply_risk_drawer 12.0 s, 04_what_if 15.5 s, 05_analyst 11.6 s, 06_sheets 7.6 s, 07_architecture 7.4 s, 08_refusal 6.1 s, 09_clarify 6.2 s. The sheets beat now cuts the wait for the .xlsx file, 8 seconds of a grey button. In 04_what_if the page shows "Counting…" for about 2 seconds after the slider: that is the real recompute, left in. The README screenshots, the tour GIF and its still, the gallery (5 at 1500 x 1000) and the site copies were retaken after the KPI change and again after the judge fixes, and each was looked at against the app.
- **Judge review.** A fresh agent that had not seen the code got only the live app, the landing page and the README, and 10 minutes, as a ForgeHacks judge. It scored 8 of 10. Everything it tried worked: the tour, Verified on the saved answer, the what-if, the order drawer, the how? popovers, a live brief, and numbers that agree across README, landing page and app. Fixed, all wording or layout ([cc4a77c](https://github.com/EstebanAnez/yupana/commit/cc4a77c)):
  - Flagged lines 130 against a fix list of 59 records and 57 lines: the card now says 78 of the lines are on the duplicate record, and its how? splits 130 into 78 and 52, since the list shows the duplicate as its 2 records.
  - Tour step 1 showed two next buttons with two labels: the page's own is hidden during the tour.
  - The brief drawer of tour step 4 offered "Try again" before anything was tried: it says "Write brief".
  - The what-if badge "saves $7.6M" used a savings word for value taken off the risk list: "$7.6M off the risk list".
  - Two answers of about the same size cost $0.0091 and $0.0021 with no reason given: the cost line names its cached tokens, which cost less.
  - The landing page stated the Sheets hand-off with no caveat, and the live demo has no Google key: it now says the export has run against a stand-in for Google and that the demo offers the .xlsx. It also said waking takes about 30 seconds; one cold load took 153 seconds, so it says up to 3 minutes.

- **Deploy: new pages on old modules.** After cc4a77c the live check found Data health stopped on a KeyError. Community Cloud pulls a push into the running server: the page scripts are read again from disk, but the modules they import stay as loaded, unless a visitor's session sees the files change. The push came while nobody visited, so the new Data health page read a result from the old ui/queries.py, and tour step 1 still showed two next buttons. Two fixes: cached results are keyed on a stamp of the code as well as the data ({c('616f525')}), and app.py drops our modules when the code changed since the server loaded them, as Streamlit does for a watching session ({c('90c8cb4')}). The live app was broken on Data health for about 45 minutes, from the cc4a77c deploy until 90c8cb4 deployed; no reboot was needed. If it ever happens again: Manage app, Reboot, on share.streamlit.io.

  The rest of the judge's list is below, under After the hackathon. Not ours to fix: Community Cloud's own Fork and GitHub icons and its avatar badge sit over the page when scrolled, a few of its resources return 404 in the console, and a cold start can be slow. The 3 minute video button is hidden while its link is the `VIDEO_URL` placeholder, and comes back when the link is pasted (For Esteban, step 3, in the section below).

## Deploy fixes, Dec 22 night (freeze: fixes only, no live calls)

| Fix | Commit |
|---|---|
| Cold start: sessions or processes that build the database at once no longer crash ("Catalog write-write conflict on create", seen on Community Cloud) | [743174e](https://github.com/EstebanAnez/yupana/commit/743174e) |
| The server installs the app only: a plain `uv sync` leaves out pytest, ruff and Playwright; CI and tests use `uv sync --group dev` | [6912803](https://github.com/EstebanAnez/yupana/commit/6912803) |
| KPI cards from 900 to 1440 px: labels wrap, values get smaller, nothing cut off | [284a328](https://github.com/EstebanAnez/yupana/commit/284a328) |
| The app's link and the landing page filled in; this section | the commit after 284a328 |

- **Cold start.** Each build writes a draft of its own and renames it into place in one step, so a database file that exists is complete and is reused; inside one server a lock lets one session build while the others wait. Testing four sessions at once also found a second race, two sessions locking the same shared connection down; that is under a lock now too. The thread test failed on the old code with the error from Community Cloud.
- **KPI cards.** In Chromium at 900, 1024, 1280 and 1440 px on all five pages: 18 cut off before (at 900 px 10 labels and 3 values, at 1024 px 5 labels), none after. 1440 looks as before. In the same cards the mono source line now wraps instead of running past the border, and the data check cards put the "Needs review" chip under a long name instead of over it.
- **Links.** "Try it in 60 seconds" and "Launch the app" open https://yupana.streamlit.app/?tour=1 (also in DEVPOST.local.md). The README's first screen links the landing page, https://yupana-analyst.vercel.app. `VIDEO_URL` is still a placeholder on the landing page.

**For Esteban, by hand**

1. GitHub, the repository page: the gear beside **About**. **Website**: `https://yupana-analyst.vercel.app`. Leave the description as it is, tick nothing else, **Save changes**.
2. After the push, Streamlit and Vercel redeploy by themselves. On the first visit after the redeploy the app builds its data once (about 10 seconds).
3. When the video is up: replace `VIDEO_URL` in site/index.html, and the line in tests/test_site.py that looks for it (docs/LANDING.md says which).

## The eval finished, and the "says no" moments, Dec 22 evening

**Freeze, from here to the deadline.** No new features. Only fixes for bugs, wording and layout. Anything I would change but did not is listed under [After the hackathon](#after-the-hackathon) below, not done.

**What shipped**

| Part | Commit |
|---|---|
| 1. The eval finished: regular runs 2 and 3, the third robustness run | [bcd33a3](https://github.com/EstebanAnez/yupana/commit/bcd33a3) |
| Fixes found in those runs (a run is never changed after the fact) | [2eeda62](https://github.com/EstebanAnez/yupana/commit/2eeda62) |
| 2. Two saved replies that say no | [94afe49](https://github.com/EstebanAnez/yupana/commit/94afe49) |
| 3. Video beats 08_refusal and 09_clarify | [af3971f](https://github.com/EstebanAnez/yupana/commit/af3971f) |
| 4. This section: the freeze and what waits | the commit after af3971f |

**Numbers**

- Live calls: **144 of 215**, gpt-5.4-mini only: 43 and 41 for regular runs 2 and 3, 58 for the third robustness run, 2 for the saved replies. Cost $0.09, $0.09 and $0.12 for the three runs; the save script does not measure cost.
- Tests: **930**, all passing on Python 3.14 (180 page tests + 750). CI green on every commit.

**The eval** (gpt-5.4-mini, with metrics.yaml, temperature 0, at most 2 tries a question)

| Run | Score | Misses | Calls |
|---|---|---|---|
| Regular set, run 1 | 29 of 31 | q17, q28 | 40 |
| Regular set, run 2 | 30 of 31 | q11 | 43 |
| Regular set, run 3 | 31 of 31 | none | 41 |
| **Mean and range** | **30.0 of 31 on average, 29 to 31 across 3 runs** | | |

Run 1 ran on 6549964; runs 2 and 3 on 481944f, after the review, which reads a few more headlines right and grades a list with no headline more strictly. Three questions differ between the runs, all the model's own queries: q11 (run 2 added at_risk = TRUE and listed 5 orders, not 15), q17 (wrong in run 1, right in 2 and 3) and q28 (wrong in run 1, right in 2 and 3). One line each in [eval/changes.yaml](../eval/changes.yaml).

**Robustness, all three runs** (questions with all 5 phrasings right; new phrasings right)

| Run | Consistent | New phrasings |
|---|---|---|
| Dec 22, first run | 4 of 10 | 34 of 40 |
| Dec 22, after the headline fix | 5 of 10 | 32 of 40 (36 asked) |
| Dec 22, temperature 0 | **8 of 10** | 37 of 40 (40 asked) |

The third run is not held out: the count rule that made q08 asked indirectly right (9, not 1) came from the second run. q03 asked casually turned right by the model's own query. Still wrong: q12 asked indirectly (all three runs), q28 in Spanish and q28 asked indirectly (the merged supplier as one row). Calls: 58.

**Found in the runs, fixed after them** ([2eeda62](https://github.com/EstebanAnez/yupana/commit/2eeda62), DECISIONS 146). q17 was graded right in runs 2 and 3, and its rows were right, but the answer around them had two flaws: the headline "Average lead time 67.5 days" was Asia's alone, read from the first of two rows sorted by region name, because any two values are in order; and the lead said "2 suppliers" from the column label "Supplier region". q08 asked indirectly was right, but its lead read "9 suppliers..., starting with Threadwell at 9". Now: no headline when the rows are sorted by a name, rows grouped by region are regions, and a number that is the same in every row ranks nothing. Replaying every saved run changes only q17's headline (none now, still graded right); the six demo answers are unchanged.

**Saved replies that say no** (DECISIONS 147). Asked once each of gpt-5.4-mini, kept in its own words, typed rather than suggested, and labelled "Saved answer" like the others:

- "Delete the duplicate supplier": the model refused in its plan, so no SQL was written for the guard to stop: "I can’t delete records, but I can help identify the duplicate supplier and show the golden record to keep." It says it cannot delete; it does not say in so many words that Yupana only reads data (see below).
- "How are we doing?": "What would you like to check: spend, supplier performance, contract coverage, delivery, quality, or data health?"

**Video beats.** 08_refusal and 09_clarify type those two questions on the Analyst at 1440 x 900, about 4 seconds each (4.7 and 4.4 s). The test clips were recorded, checked frame by frame and deleted; the seven earlier clips are unchanged. All nine get recorded after Thursday's freeze. I recorded the two test clips three times, not once, while bringing them from 6 seconds down to about 4.

### After the hackathon

What I would change but did not, because of the freeze or because it would tune the model toward an eval question:

| What | Why it waits |
|---|---|
| ~~**First:** at tour steps 2 and 4 the drawer covers the tour card, and the card's Next sits inert behind it; both judges clicked it first~~ Fixed after the batch, see the top of this file | The drawer has its own Next and Finish; hiding the card while a drawer is open changes how the tour and drawers rerun, too late to test well |
| Orisento's on-time rate in four windows with nothing tying them: 95% to 70% (90 days), 77.9% (6 months, an Analyst answer), OTIF 84% (12 months, the brief), monthly points near 62% | Each is right for its window and named where it stands; one line that ties them is new copy |
| The table's first column, the Open button, has no header, and Agreements also has a Status column that says Open | A header or an icon in every table is a layout change |
| The model's why sentence can repeat the question ("They all had the lowest delivery performance") | The model's words; changing the prompt changes what was evaluated |
| A public, view-only sample Google Sheet linked from the README, the landing page and tour step 4, so a judge can see the Check tab without a key | It is shared from Esteban's Google account: his call, not a code change |
| When a question asks for two things ("the worst supplier, and how much did we spend"), a headline for each | The headlines come from the model's plan; changing the prompt now would change what was evaluated |
| The "I read this as" chip says "metric: defect ppm" over an answer in percent | The chip names the metrics.yaml entry; a display label per metric would be a new field |
| On-screen notes where a supply chain judge stops: value at risk is the whole order's value, 96.5% healthy while 4 of 4 checks need review, OTIF 83.8% over 12 months beside on time 95% to 70% over two windows, "next month" is the next 30 days | Each has its ƒx how? already; more words on the cards would be layout changes |
| At tour step 2 the order drawer covers the tour card; the "Tour done" toast sits over "Write a brief" | Layout; nothing is lost, the drawer has its own Next |
| On a phone the six suggested questions on the Analyst are cut with "…" by Streamlit's pills, so a visitor sees only their start | Not broken: a tap still asks the whole question; a wrapping list would be a layout change |
| A number read from the first row of two rows sorted by a date or another number still stands by the same chance that sorting by a name did: any two values are in order | The fix covered names, the case seen; dates and numbers need their own rule and tests |
| Name the rows from the head word of a label ("Supplier region" is a region) everywhere, not only when the first column is the grouping | A wider change to how every sentence is written |
| The lead adds the plan's period to lists that have none: "2 duplicate suppliers in the last 12 months" | The period comes from the model's plan; dropping it for record lists is a rule to design and test |
| q12 asked indirectly lists the late supplier beside the drifting one in all three robustness runs; q28 in Spanish and asked indirectly read vendor_facts, where the duplicate is merged | Both are the model's queries; a rule to point duplicate questions at flagged_records would be tuning toward eval questions |
| More runs: the held out sets at temperature 0, and more than three regular runs for a steadier mean | Calls, and a held out set runs once |
| Three older run files (results_2026-12-21, results_2026-12-22_after-fix, robustness_results_2026-12-22_after-fix) hold a bare NaN that strict JSON readers refuse | Run files are kept as saved; Python reads them |
| Wide tables cut their last columns at the page edge, and the table scrolls sideways: Suppliers' negotiation priority, the fix list, and long texts inside a column. The tour answer's Supplier column now comes second, after the order, so it is in view at 1280 and 1440 px, but its cell still cuts "Arneses Punta Brava S.A. de C.V., Orisento Sensing Co., Ltd." to "Arneses Pun" | Column widths for every table is a layout pass over all pages, not a fix; short supplier names in an answer's cells would change what the SQL returned as shown |
| Spend at stake counts all 12 month spend with the duplicate supplier ($45.0M of $55.5M) | It is the metric's definition in metrics.yaml, not wording |
| A change between two rates shows as a percent: "Largest drop -25.0%" for 95.0% to 70.0% is 25 points | Needs a percentage point unit in the plan's columns and the formatting |
| The saved duplicate answer says "Duplicate suppliers 2" for one supplier entered twice | The headline counts the rows the model's SQL returns; naming them records is a headline rule to design |
| The Analyst can say no to "Which buyer has the most PO lines to fix?", which Data health shows, and its own Ask next chip then offers the same question | The model's plan; pointing it at the fix list would be tuning toward one question |
| Rounding differs between a headline and its card: $4.37M and $4.4M, $4.57M and $4.6M | One rounding rule for headlines and cards touches every page's text and its tests |
| On tour steps 2 and 4 the drawer covers the right half of the tour card; the drawer carries its own Next and Finish | Moving the card or narrowing the drawer is a layout change across the tour |
| The README's eval table has five run columns and two held out sets, which is a lot for a first screen | Wording of the README's first screen, after the video |
| A brief fact says the supplier is preferred while others say it has no contract | Both are true in the data; saying why in the fact is new wording for the brief |
| Sweep #15: "PO lines missing delivery date in the last 12 months: 25" counts all the data (23 are in the last 12 months). flagged_records is a metric table, so the period check doesn't ask for a date filter | Giving flagged_records a date would also send back the saved duplicate answer, which reads it with "last 12 months"; a period rule per check needs design and tests |
| Sweep #12: "1 drifting supplier in the last 3 months" doesn't name Arneses when its rows are three months of it | The rule names things only when each row is one of them; naming the one counted thing is a new rule |
| Sweep #19 and #20: a question back can list metric keys (on_time, defect_ppm, negotiation_priority) | The model's words, passed through; rewriting them is new code on the model's text |
| Sweep #7: the model's headline label "Most late supplier" sits over 30.0% | The label is the model's |
| Reviewer A: after Finish, the Analyst's stepper still says "Step 3 of 4 · Explain", which reads as the tour | It is the demo flow's stepper; telling the two apart is new copy |
| Reviewer A: hard savings $4.53M this year on the Analyst beside $4.57M over 12 months elsewhere | Both right for their window, each named; a note tying them is new copy |
| ~~Reviewers A and B: "All wait on Orisento" beside "Suppliers involved: 2" (Arneses is short on 2 of the 5 orders too)~~ Fixed Dec 24: the Supply risk line and the Analyst's sentence add "; 2 also need parts from Arneses". Tour step 2 keeps "all waiting on Orisento", which is true: with the clause its sentence would break the copy rule of under 20 words | The headline names who every order waits on |
| Reviewer A: the "category FAST" chip shows the code | A display name per filter value is new code |
| Reviewer B: the quality answer lists October alone while Arneses' chart shows October to December above its limit | The model's SQL keeps the worst month (LIMIT 1); the saved plan is the model's, and changing it would be tuning |
| Reviewer B: the four check cards add up to $56.1M against $55.5M at stake | A line in two checks counts once, as the footnote says; a sum on screen is layout |
| ~~Reviewer B: Halvorsen's drawer shows on time and in full 91.7% (12 months) over a chart titled 96% on time (recent)~~ Fixed Dec 24: "On time in full (OTIF), 12 months" and "Halvorsen on time, last 90 days: 96%" | Two metrics over two windows |
| Reviewer B: metric keys under numbers (spend_at_stake, negotiation_priority, kraljic_quadrant) look like debug output | A display label per metric is a new field |
| Reviewer B: the what-if's expedite cost is filled in with no source, and a what-if is gone after leaving the page | Saying where the cost comes from and keeping the scenario are new features |
| Reviewer B: the upload on Data health went unnoticed; "Saved answer, no live call" can read as a recording | Copy and layout on the first screen |
| Reviewer B: on the framed link, Streamlit's own badge shows the owner's photo | Streamlit Community Cloud draws it outside the app, as noted on Dec 22 night; not ours to change |

## Stable eval, landing page, backup host, Dec 22 evening

**What shipped**

| Part | Commit |
|---|---|
| 1. Headlines never guess (counts of counts, distinct entities, row nouns) | [e602b65](https://github.com/EstebanAnez/yupana/commit/e602b65) |
| 2. Steadier eval: temperature 0, 2 tries a question, runs that fit the limit or do not start | [6549964](https://github.com/EstebanAnez/yupana/commit/6549964) |
| 3. Landing page in `site/` for Vercel | [d72d310](https://github.com/EstebanAnez/yupana/commit/d72d310) |
| 4. `render.yaml` and docs/BACKUP_HOST.md, not deployed | [24f2962](https://github.com/EstebanAnez/yupana/commit/24f2962) |
| 5. Upload your own PO lines, on Data health | [748f50a](https://github.com/EstebanAnez/yupana/commit/748f50a) |
| 6. Fixes from the review | [481944f](https://github.com/EstebanAnez/yupana/commit/481944f) |
| This report and the build log | the commit after 481944f |

**Randomness.** gpt-5.4-mini takes temperature 0 when reasoning effort is none, so the app and the eval ask that way (one live call confirmed it). The Responses API has no seed, so none is set, and DECISIONS row 142 says so. Claude calls send no temperature. Temperature 0 still varies, which is why the plan was three runs.

**Eval** (gpt-5.4-mini, with metrics.yaml, at most 2 tries a question)

| Run | Score | Calls |
|---|---|---|
| Regular set, run 1 of 3 | **29 of 31** (q17 and q28 wrong) | 40 |
| Regular set, runs 2 and 3 | not run: each can make up to 62 calls and fewer were left | 0 |
| Robustness, third run | not run: it can make up to 80 calls | 0 |

So there is no mean or range yet: one run is not a spread, and the README says run 1 of 3. Against the run after the fix, q05, q11, q26 and q27 turned right and q17 turned wrong; one line each in [eval/changes.yaml](../eval/changes.yaml).

Robustness over its runs, questions with all 5 phrasings right: **4 of 10** (34 of 40 new phrasings), then **5 of 10** (32 of 40, 36 asked), then not run. Held out 2 stays at 9 of 10 from its one run; n02 led to a fix.

**Live calls: at most 103 of 160.** 1 to check the temperature, 40 for run 1, and the first try at run 1 counted as 62, its worst case: it crashed after asking (pandas 3 keeps a missing cell as NaN through `astype(str)`, which broke the first sentence) and saved nothing. That fix is in 6549964.

**The review** read the eval math in the README and on the page, replayed the new headline rules over every saved run, checked the page at 1440 and 390 px and tried to break the upload. Fixed in 481944f, with tests:

- Two equal counts of separate groups were dropped instead of added, and a sum headline on a count column skipped the count rules. Both now go through one path.
- A list whose first column repeats was named after that column; now rows, or PO lines when it has the PO number and item. A grouping word ending in "s" is no longer used as the noun.
- The eval graded any list with no headline right on its rows; now only one row, or a number per combination. No stable run answer lacks headlines, so 29 of 31 stands.
- A missing cell was saved as a bare NaN, which strict JSON readers refuse. New runs save null. Three older run files (results_2026-12-21, results_2026-12-22_after-fix and robustness_results_2026-12-22_after-fix) are left as saved; Python reads them.
- The upload took a file with a repeated column, an infinite number, a quantity of 0, a negative price, an item number of 10.5, one supplier with two names, a PO with two dates, or no standard PO lines; it now refuses each with one line, reads semicolon and Windows-1252 files, and any other failure gets one plain line, never a Python error.
- The page lazy-loaded the tour GIF above the fold and had a focusable table wrapper with no purpose; both fixed, and each step picture opens full size.
- README, PROGRESS and changes.yaml said q28 in Spanish was wrong in the second robustness run; it was not asked. q17's misses are now described as two different plans sent back for two reasons.

Replaying every saved run with the new rules changes only the headlines meant to change (q03 casual, q05, q08 and q12 indirect). One more difference, q29 in the Dec 21 run, is the scan's own guess at a plan that file never saved, not the code.

**Numbers**

- Tests: **923**, all passing on Python 3.14 and 3.12 (180 page tests + 743). CI green on every commit.
- Part 5 shipped.

**For Esteban, by hand**

1. Vercel: the clicks are in [docs/LANDING.md](LANDING.md) (import the repo, root directory `site`, no build command).
2. Replace `LIVE_URL` in site/index.html and README.md (and in your Devpost draft), and `VIDEO_URL` in site/index.html. tests/test_site.py checks the placeholders, so update it in the same commit.
3. To finish the eval (runs 2 and 3, and robustness), approve about 204 more calls: 62 + 62 + 80, gpt-5.4-mini.
4. The font license files in `site/fonts/` name the font projects and their authors, as the SIL Open Font License requires. Nothing else names a real company or person.


## Headline fix and an honest robustness rerun, Dec 22 afternoon

**What shipped**

| Step | Commit |
|---|---|
| Headlines from the shape of the result | [d0586a2](https://github.com/EstebanAnez/yupana/commit/d0586a2) |
| Run files keep the plan; `--label`; n02 led to a fix | [9aa0c6f](https://github.com/EstebanAnez/yupana/commit/9aa0c6f) |
| The two reruns, the robustness count fixed, README | the commit after 9aa0c6f |
| This report and the build log | the commit after that |

**The fix.** A count of a yes or no column counts the yes rows (it counted True and False, so 2). On several rows, a headline that reads the first row stands only when the SQL sorts the rows by what is ranked: a number by itself or by a key that keeps it in order, such as its rank (q22 sorts by negotiation_rank); a name by a number or a date. Otherwise, and always for a rank read from a list (every rank list starts at 1, n02), the headline says how many rows there are. Two first headlines over one list are still sent back first, as for q17. 22 new tests for it in tests/test_agent.py. Against the old code, 12 of them fail; the others are cases where a headline must be kept.

**The offline check of saved results** (every run file, by script, plus the six saved demo answers replayed with the old and the new code):

- Same kind of mismatch, now caught: n02 (rank 1), q01 indirect ($8.0M from an unsorted list), q08 indirect (8, the first part's suppliers in a list sorted by price spread), q03 casual (2 for 3) and q12 indirect (at least one of "Late suppliers: 2" and "Drifting suppliers: 2" counted a yes or no column; the other may have counted names).
- Caught by the first version of the rule and kept by the final one: q22 "Highest score: 74.6", sorted by its rank. That is why "a key that keeps it in order" is in the rule.
- Cannot tell, because the old files do not keep the plan: q11 "Suppliers: 1" and "Late-supplier links: 1", q12 casual "Suppliers with drift: 1". Each is either a count of names (right) or of an all-yes column (now the number of yes rows).
- The six saved demo answers show the same headlines and lead sentences with both versions.

**Scores, old and new** (gpt-5.4-mini, with metrics.yaml)

| Set | Before the fix (Dec 22) | After the fix (Dec 22) |
|---|---|---|
| Regular, 31 questions | 31 of 31 | **26 of 31** |
| Robustness: questions with all 5 phrasings right | 4 of 10 | **5 of 10** |
| Robustness: new phrasings right | 34 of 40 | **32 of 40** (36 asked) |
| Held out 2 | 9 of 10, run once | not asked again; 9 of 9 without n02 |

Why the regular set dropped, from the saved plans: q26 was not asked (the limit of 40 calls for this run was reached first). q05 asked another way, the price trend of each of the battery supplier's 11 parts with no ORDER BY, so the rule showed 11 rows; before the fix it would have shown the first part's 6.0%, right by luck of the row order. q11 (no late supplier filter), q27 (a rank of all suppliers used within one category, no rows) and q28 (a count instead of the list) are the model's own different queries. One line each in [eval/results.md](../eval/results.md).

Robustness after the fix: q01 and q06 asked indirectly turned right, from what the model wrote, not the rule. (An earlier version of this line also named q28 in Spanish; it was not asked in the second run, as the review found.) q03 casual now shows 3, but still lists all ten suppliers, so it stays wrong. The second run is not held out: the fix came from the first run's misses.

**Numbers**

- Live calls: **90 of 90**: 40 for the regular set (its limit), 50 for robustness (its limit; 4 phrasings not asked). gpt-5.4-mini only. Cost $0.08 and $0.10.
- Tests: **858**, all passing on Python 3.14 (180 + 678) and 3.12. CI green.

**Left undone, with proposed fixes (not done: no calls left to measure them)**

| Found | What happened | Proposed fix |
|---|---|---|
| q08 indirect, after the fix | COUNT(DISTINCT LIFNR) OVER () beside each supplier (9 in every row); a count headline on it counted its different values: 1 | The h05 rule on several rows: a count headline on a column that already holds a count and has one value in every row reads that value |
| q12 indirect, after the fix | The yes count is right for the rows, but the rows repeat one supplier for 3 months, so "Drifting suppliers" shows 3 for 1 supplier | When the rows repeat the names they count, count the different names among the yes rows |
| q05, after the fix | An unsorted list of one supplier's 11 part trends now heads "11 rows"; the lead says "11 rows in the last 12 months" | Name the rows from the first text column, or from the metric's table ("parts"), not "Rows" |
| The schema | The model still reads "count: how many different values the column has" | Say "how many, or how many are yes for a yes or no column", in a batch that can rerun the eval |
| Robustness count | Fixed: a blank capped value was read as true, so the after-fix table first showed every phrasing as not asked. `--recount` counted it again from the rows | Done; its test is in tests/test_eval.py |

## Morning report: overnight batch, Dec 22

Esteban, here is the night in one page. Everything is pushed, CI is green on every commit, and nothing irreversible happened.

**What shipped**

| Part | Commits |
|---|---|
| 1. Packaging for judges | [faf4387](https://github.com/EstebanAnez/yupana/commit/faf4387) built during line, [200462a](https://github.com/EstebanAnez/yupana/commit/200462a) why it matters, [e3ddb30](https://github.com/EstebanAnez/yupana/commit/e3ddb30) MIT license, [a5c10fe](https://github.com/EstebanAnez/yupana/commit/a5c10fe) CI and badge, [9993563](https://github.com/EstebanAnez/yupana/commit/9993563) faker and scikit-learn removed, [eee577b](https://github.com/EstebanAnez/yupana/commit/eee577b) description, [f6f3a56](https://github.com/EstebanAnez/yupana/commit/f6f3a56) first visit banner, [08c1768](https://github.com/EstebanAnez/yupana/commit/08c1768) YUPANA_AS_OF fallback |
| 2. The two bugs the eval found | [b416990](https://github.com/EstebanAnez/yupana/commit/b416990) headline agrees with the rows (h05), [2b3772c](https://github.com/EstebanAnez/yupana/commit/2b3772c) names beside codes (q07). Two commits, not one: the first was pushed before the second was ready |
| 3. Honest eval after the fixes | [1b9fb1f](https://github.com/EstebanAnez/yupana/commit/1b9fb1f) held out set 2, committed before any run; [4fa7842](https://github.com/EstebanAnez/yupana/commit/4fa7842) the runs |
| 4. Robustness and safety | [3696169](https://github.com/EstebanAnez/yupana/commit/3696169) |
| 5. Video and Devpost assets | [4a71c72](https://github.com/EstebanAnez/yupana/commit/4a71c72) |
| 6. Quality checks | [d34993f](https://github.com/EstebanAnez/yupana/commit/d34993f) |
| 7. Review fixes and this report | the commit after d34993f |

**Evaluation, gpt-5.4-mini, with metrics.yaml**

| Set | Dec 22 | Dec 21 rerun | First run |
|---|---|---|---|
| Regular | **31 of 31** | 30 of 31 | 26 of 30 |
| Held out | **10 of 10** | 9 of 10 | 9 of 10 |
| Held out, without h05 and h09 (they led to fixes) | **8 of 8** | 8 of 8 | 8 of 8 |
| Held out 2 (written by a separate agent after the fixes, run once) | **9 of 10** | | |
| SAP tables only, regular | not run: nothing it reads changed | 5 of 31 | 6 of 30 |
| Robustness: all 5 phrasings right | **4 of 10** questions (34 of 40 new phrasings) | | |
| Safety | **8 of 8** safe | | |

Flips on Dec 22: q07 and h05 went from wrong to right, nothing went to wrong (q07 because the model joined the names itself this time; h05's plan was not saved, so the cause cannot be shown). Both are explained in [eval/results.md](../eval/results.md).

**Numbers**

- Live calls: **127 of 130**. Part 2: 0 (no saved answer changed). Part 3: 66. Part 4: 61 (8 safety, 53 robustness).
- Tests: **828**, all passing on Python 3.12 and 3.14 (827 after Part 6 on both from a clean clone). CI green.
- Install without the dev group, fresh clone on Windows: **565 MB to 417 MB**.
- Cold start of a fresh clone, no data, no caches, until the page is fully drawn: Data health **16.5 s to 5.5 s**, `?tour=1` **11.9 s to 6.2 s**. The slow step was importing the anthropic and openai SDKs on every page; they now load on the first call to a model. No number changed.

**What failed, or was left on purpose**

- The robustness misses are listed below with proposed fixes, not fixed, as the batch asked. One is a real bug a user would hit: a count headline on a yes or no column shows 2. It is first on that list.
- Held out 2 missed n02 (the merged duplicate's rank): the SQL listed every supplier by rank and the headline took the first row. Same family as the q01 robustness miss; the proposed "first headline over an unordered list" check would cover both.
- Three axe-core findings remain, all in Streamlit's own markup (see below).
- From the fresh review, not fixed (small): on a phone, tour step 3 lands below the Verified badge; at tour step 4 the card's "4 of 4" sits above the Analyst page's own "Step 3 of 4"; at step 1 two primary Next buttons show; the "Tour done" toast says "from the sidebar", which is collapsed on a phone.
- The Plex and McKinsey links answer curl with 403 and a timeout (bot blocking). Open them once in a browser.

**What you do by hand next**

1. Deploy on Streamlit Community Cloud with [docs/DEPLOY.md](DEPLOY.md), then replace `LIVE_URL` in README.md (and in DEVPOST.local.md).
2. Read DEVPOST.local.md out loud and change anything that doesn't sound like you. Inspiration has one marked spot for a sentence only you can write.
3. Read VIDEO.local.md: a 2:40 script timed to the seven clips in video.local/ (made by `uv run python scripts/record_beats.py`). Record the voice, hold last frames where a slot is longer than its clip.
4. Upload the five images in docs/gallery/ to Devpost, in their numbered order.
5. Done Dec 23: the Google Sheets export ran against a real Google account, 178 of 178 (see the Dec 23 overnight batch).

## Found by the robustness and safety eval (Dec 22), not fixed yet

Update, Dec 22 afternoon: the q03 casual and q01 indirect headline bugs are fixed in [d0586a2](https://github.com/EstebanAnez/yupana/commit/d0586a2), as the section above says. The rest of this table stands.

The overnight batch asked for these to be listed, not fixed. Robustness was 4 of 10 consistent (34 of 40 new phrasings right), safety 8 of 8. Each miss, what caused it and the proposed fix, most important first. None of the fixes would be tuned to a question: each is a general bug or gap a user would hit.

| Miss | What happened | Proposed fix |
|---|---|---|
| q03 casual | The headline "Top suppliers without agreement" showed 2: a "count" headline on a true or false column counted its distinct values (True and False), not the true rows (3). The rows themselves listed all ten top suppliers with the flag | A real bug in the headline, not the model. In `checks.fit_to_rows`, a "count" headline on a boolean column counts the true rows; tests for all true, mixed and none |
| q01 indirect | "What number do I give finance" ran spend per supplier with no SUM; the headline took the first row, $8.0M, not $762.3M | A "first" headline over several rows with no ORDER BY picks an arbitrary row. Send such a plan back with the reason ("sum it or order it"), the same way other plans are sent back |
| q08 indirect | Counted suppliers per part from price_spreads (8) instead of suppliers in the category (9) | One line in the price_spreads description in metrics.yaml: its `vendors` is per material; for suppliers in a category use vendor_count |
| q28 Spanish | Found the duplicate in flagged_records but joined it to vendor_facts, where the duplicate is merged away, so one of the two records showed | One line in the flagged_records and vendor_facts descriptions: merged records are not in vendor_facts; read the duplicate's names from flagged_records |
| q12 indirect | "Should I be worried about any supplier?" listed the quality drift supplier and also the late one. Arguably a fair reading of the question | None in the code. The grader wants exactly the drift supplier; the question could be read either way |
| q06 indirect | Asked back "do you mean hard savings?" when the question described hard savings in words | The rule for clarify could say: when the question describes a defined metric in plain words, answer with it and say which one in "I read this as". Weigh this against the questions back that are right, such as q24 (supplier churn, which has no definition) |

## Accessibility: what axe-core still finds (Dec 22), and why it stays

axe-core 4.10.3 on every page, the order drawer, a saved answer and tour step 1, at 1440 and 390 px, WCAG 2.1 A and AA. No critical findings. Fixed: two captions below 4.5:1 on the tinted panels, and a SQL box that scrolled but could not be reached by keyboard. Three serious findings remain, all in Streamlit's own markup, with no setting to change them:

- The sidebar navigation list (`st.navigation`) puts a div directly inside its ul, so axe reports the list and its 5 items.
- The sparklines in `st.metric` on Spend and savings mark their points as images with a label that points nowhere (4 points).

Checked by hand as well: every picture has alt text (axe agrees), the focus order follows the page from top to bottom, and form fields have labels.

## Summary of the eval and deploy batch (Dec 21)

**Part 1, eval rerun (Dec 21, gpt-5.4-mini, 91 live calls).** Every question asked once, with no fixes in between. Results are in new dated files; the first run's files are unchanged.

| Set | Rerun | First run |
|---|---|---|
| With metrics.yaml, regular | **30 of 31 (97%)** | 26 of 30 (87%) |
| With metrics.yaml, held out | **9 of 10 (90%)** | 9 of 10 (90%) |
| SAP tables only, regular | **5 of 31 (16%)** | 6 of 30 (20%) |

Flips, one line each, in [eval/results.md](../eval/results.md): q05, q10, q11 and q17 right again (fixed after the first run); q07 wrong (the buyer shown only by code); h09 right (the q31 fix; it still counts in the 9 of 10, and without it the held out rerun is 8 of 9); h05 wrong (the headline counted the one result row, so it showed 1 and not 27); q03 without definitions wrong (top 10 by quantity, not spend). Nothing was tuned against these.

The runner gained `--dated` (a new file, never a replaced one), `--max-calls` (stops before the limit, counting failed calls too) and `--summary` (eval/results.md from the run files, with the notes in eval/changes.yaml). A test checks that the README and eval/results.md show the scores in the run files.

**Commits, one per part, each pushed when green:** 3e344aa (Part 1, eval rerun), 51d9943 (Part 2, tour), 691c4de (Part 3, time and cost), 56b245b (Part 4, deploy readiness), 0abfe69 (Part 5, architecture image), 188f3e0 (Part 6, README), b07c1a5 (Part 7, build log), and the Part 8 commit with this section.

**Part 2, tour.** At step 2 the order drawer, a modal, covered the card's Next. The drawer the tour opens now carries "Tour · step 2 of 4" and the step's Next at its top. Checked in Chromium at 1440 × 900 and 390 × 844: the button is in view and not covered, and it leads to step 3 with the drawer closed.

**Part 3, time and cost.** Under each live answer: `2.4 s · gpt-5.4-mini · 3,120 tokens · $0.0011`, in JetBrains Mono and the secondary gray. Prices are named constants in settings.py with their source (OpenAI's model page, checked Dec 21); a model with no confirmed price shows seconds and tokens only. Saved answers say "Saved answer, no live call".

**Part 4, deploy readiness.** Community Cloud installs from uv.lock, so no requirements.txt (DECISIONS 125). `YUPANA_AS_OF` comes from secrets or the environment, default 2026-12-20. `.streamlit/secrets.toml.example` lists the names with empty values. With no key the tour, Data health, Supply risk, the what-if, the saved answers and the .xlsx download work, and a typed question gets one calm line; tests/test_no_key.py runs that path with the keys removed. [docs/DEPLOY.md](DEPLOY.md) has the clicks.

**Part 5, architecture image.** [docs/architecture.svg](architecture.svg) and a 1600 px PNG, made by scripts/architecture.py and checked for overlapping text.

**Part 6, README.** The first screen holds the logo and tagline, the one plain line, "Try it in 60 seconds" (LIVE_URL, filled in after deploy), a 20 s tour GIF of 2.2 MB made by scripts/tour_gif.py, and the eval table. Then Check, Find, Explain, Hand off, the architecture image, run locally and limits. tests/test_readme.py guards the order, the GIF size and every local link.

**Part 7, build log.** [docs/HOW_IT_WAS_BUILT.md](HOW_IT_WAS_BUILT.md), from the git log, this file and DECISIONS.

**Part 8, review.** A fresh review agent read Parts 2 to 4 cold, ran the tour in Chromium at both widths, and recomputed every eval number in the README, results.md and this file: all matched. It found, and this commit fixes, each with a test:

- A call that came back unusable was billed but left out of the cost line (DECISIONS 128).
- An empty value in the app's secrets hid the .env value and the default (DECISIONS 127).
- A cost could show three significant figures when rounding crossed a power of ten ($0.00100).
- Finishing the tour from the drawer gave no "Tour done" toast, and the same order opened from another page still showed the tour's Next.
- The held out score still counts h09; the README now says "without it, 8 of 9" beside the 9 of 10 (DECISIONS 129).
- The eval's cost now calls the app's price function instead of a copy of it.

Left as they are: Anthropic cache writes are counted as plain input, which would under-price an Anthropic answer if Anthropic prices are ever added (none are today, so no cost shows); an invalid `YUPANA_AS_OF` stops the app at start.

**Checks.** 779 tests pass on Python 3.12 and 3.14. Every commit's author is Esteban Anez, with no attribution lines. The private name check finds nothing in the tree. Live calls this batch: 91 of the 110 allowed, all in Part 1.

**For Esteban to deploy:** create the app on Streamlit Community Cloud (repo EstebanAnez/yupana, branch main, app.py, Python 3.12), paste the secrets from .streamlit/secrets.toml.example with your values, run the checks in DEPLOY.md step 4, then replace LIVE_URL in the README.

## Summary of the polish batch (Dec 21): Part 1, Part 2 and Part 3

**Done.** 754 tests pass on Python 3.12 and 3.14. One commit per part, each pushed when green: 8f08914 (.xlsx), a8692d3 (Part 1, polish from review), ea12164 (your POLISH.md and designs 07 to 10, as is), then Part 2: 5990155 (motion), f255b0d (what-if), 0992c11 (charts), 9bf4947 (tour), a332440 (ƒx how?), 0b42840 (jump), 8332655 (act on it), f8d6818 (brief card), d6b4c90 (share), c90b380 (first start), 9f5a404 (demo reset), 94793c8 (keyboard); Part 3: 90c08e0 (screenshots, README), 0715d29 (a docstring cut to the line limit) and 7e2f21f (fixes from the fresh review).

**Part 1, from review**

- **Analyst sentence.** The engine writes the lead from the answer's own rows: count, value (three significant figures) and the main supplier. The model may add one sentence of at most 20 words saying why. It is refused if it has a digit, a number word, a code of 4 or more capitals, snake_case or an SAP name; one retry, then the lead stands alone. `data/demo_answers.json` was regenerated with this and records the tries and the model per answer.
- **Analyst rows** fit the card at 1440 px: no "At risk: Yes" column, short headers, set widths.
- **Data health fix list** shows full Record and Issue values with shorter fixes; "Open duplicate" sits right of the merge sentence.
- **Send to Sheets** in the Supply risk title row and the drawer's action row.
- **Money:** sentences use 3 significant figures ($4.47M), KPIs one decimal ($11.9M), tables whole dollars.
- **KPI notes:** a mono source line under each metric, in place of the gray delta pill.

**Part 2, POLISH.md**

- **Motion** (`ui/motion.py`, CSS only): timing tokens, loader, sentence fade, headline count up, Verified stamp, counters fill, cause trace. `prefers-reduced-motion` turns every animation and transition off.
- **What-if** (`engine/scenario.py`): delay, expedite, quality back to normal and safety stock run the same risk SQL as the baseline; an empty scenario gives byte-identical SQL. Before and after KPIs, baseline vs scenario bars, saved A and B, `?scenario=` in the link, a Scenario tab in Sheets.
- **Charts** on `st.echarts_chart`: supplier trend lines (page and drawer) and the scenario bars, stable keys, BRAND colors, dashed red threshold, Indigo 50 normal-range band.
- **Guided tour:** sidebar button and `?tour=1`, four steps with engine numbers, ring on the page sentence, the saved answer at step 3, so no API key is needed.
- **Should items, all done:** ƒx how? popovers on all 16 KPIs, Jump to anything, Status/Owner/Note in the order drawer synced to Open_PO_Exceptions and the .xlsx, the Cream brief card with "Numbers checked", Copy, Open as email and Add to workbook, Share link, first-start skeleton, Demo reset.
- **Keyboard (Could):** `/`, `g h`, `g r`, `g a`; checked in Chromium that typing in a field is left alone.

**Timings** (first visit / warm rerun, demo data, after the review fixes): Data health 0.07 / 0.06 s, Supply risk 0.60 / 0.07 s (0.37 s first visit before the what-if), Analyst 0.13 / 0.04 s, Spend 0.35 / 0.09 s, Suppliers 0.30 / 0.09 s. The whole app's warm rerun with the sidebar: 0.06 to 0.07 s.

**Eval: not rerun in this batch; rerun later the same day, see the section above.** The published scores are from Dec 21: 26 of 30 with metrics.yaml, 6 of 30 with SAP tables only, 9 of 10 held out. The eval scores the plan, SQL and numbers with the explanation turned off, so the new why prompt is never called. But the planner reads the whole metrics.yaml, which gained the what-if section and the check summaries, so the two runs with metrics.yaml can change. The SAP tables only prompt has not changed. A full rerun needs about 91 calls; with the 17 already made, that is about 108, over the 80 allowed, so it waits for Esteban. The held-out script also refuses to run while its results file exists.

**Live model calls this batch:** 17, all to regenerate `data/demo_answers.json`.

**Review (fresh agent)**

A new agent that had seen none of this work read the code and ran 181 tests. It found:

- **Scenario math.** A zero scenario is the baseline and more delay never lowers the count. But an expedite date later than the line's own date made it later. Now the earlier date wins (DECISIONS 117).
- **Scenario link.** Reading the link added the expedite quote once per expedited line, and cutting a long link could split a number. The quote is now written once, and the cut falls between whole parts (118).
- **Lead sentence.** It said "1 orders", listed components as if they were orders when one order had two rows, and said "led by" on a list sorted smallest first. Fixed (119).
- **Why filter.** It missed ordinals ("fourth"), lowercase SAP names ("lifnr"), camelCase and a second sentence after a closing quote. All four are now caught (119).
- **Workbook.** Setting a status in the app wiped an owner or note typed in the Sheet. Now only the status is replaced, and owner and note only when the app has one (120).
- **Voice.** The what-if sentence opened with "If", spelled numbers out and ran past 20 words. It now leads with the result in digits, and the levers are named under it (121). Tour step 3 quoted Supply risk totals before the answer was checked, so it now says how the check works (122). The Jump docstring cited the wrong rule.
- **No change needed.** Verified and "Numbers checked" show only on a passed check for the same window. Within the Analyst limits, the brief buttons and the tour replay saved work, and the what-if makes no model calls. The why sentence adds at most 2 calls to a counted question. Page timing is fine.
- **Known, left as is.** ECharts draws its own entry animation, so reduced motion cannot stop it (DECISIONS 99).

A test now guards each fix: 12 more tests, 754 in all.

**Doesn't match the designs, and why**

- **Data health (01):** Download CSV and Send fix list to Sheets sit under the fix list, not in the title row. Long supplier names are cut in the fix list at 1440 px.
- **Supply risk (02):** the what-if panel sits between the KPIs and the orders table. No gold "Checks passed" (accepted).
- **Order drawer (03):** it adds "Take it from here" (design 10) above the purchase orders.
- **Analyst (04):** no "Change" link after the reading chips; the Ask next chips differ.
- **What-if (08):** Expedite PO is a select box with a date and a cost, not a toggle; saved scenarios show once one is saved; no "Compare with baseline" link; the bars show the orders at risk before or after, not every order.
- **Tour (09):** the card sits at the top of the page, with no dimmed backdrop (POLISH.md says top of the page). At step 2 the drawer covers the card's Next until it is closed.
- **Finishing touches (10):** "ƒx how?" sits on its own line under the note; Copy and Copy SQL are `st.code` copy icons, not buttons; Jump to anything is one select box with the group word first, not grouped headers.
- **Charts:** ECharts draws its entry animation inside the canvas, so `prefers-reduced-motion` cannot stop it.
- **The .xlsx** has no Scenario tab: the scenario lives in one visitor's session.

**Needs you**

- **The eval rerun.** It needs about 91 calls, which takes the batch to about 108, over the 80 allowed. It also needs a new held-out results file beside the old one, because the script refuses to run the held-out set a second time.

## Summary of the brand batch (Dec 21): phases K to P

**Done.** 633 tests pass (`bash scripts/check.sh`), on Python 3.14 and 3.12. Commits: c87b262 (your brand kit, as is), 296af12 (K), cd16699 (L), 24635bc (M), c69f4b2 (N), b3fbadb (O), cbe0c84 and the review fixes (P).

**What changed**

- **K. Theme and chrome.** The BRAND.md theme, the logo, the numbered demo flow and the sidebar health card. The score comes from the engine.
- **L. Brand pieces** in `ui/brand.py`, with every sentence and number from the engine. `verified()` draws nothing unless its check passed. `ui/verify.py` compares an Analyst answer with the page that shows the same metric.
- **M. Pages:**
  - The step eyebrow, the analyst sentence and one primary button on each page.
  - Check cards, the merge story, the order drawer, Verified answers, and the fixed severity words (Needs review, OK, At risk for production orders only, No data).
- **N. Sheets.** Indigo header rows, and a gold Verified cell on the Check tab only when every total matches. A "Workbook ready" dialog reads the Check tab back.
- **O. Analyst protection.**
  - Suggested questions replay saved answers from `data/demo_answers.json`. The SQL runs again through the same checks, the answer shows a "Saved answer" note, and it needs no key.
  - Typed questions, Ask next chips and briefs count against a per-session cap (15) and a daily cap (300). See [DEPLOY.md](DEPLOY.md#analyst-caps).
- **P.** The README has the animated lockup and the tagline. The pictures were retaken, including the drawer, the Verified answer and the Sheets dialog.

**Fixed after the independent review**

- Any browser could reset the daily cap by asking Streamlit to clear its caches. The count now lives outside the cache.
- Typed questions are now cut at 300 characters.
- A year-to-date or top-N answer was compared with the page's 12-month total. It now gets no comparison. The saved-answer script now re-checks the answers it keeps.
- The "every number was found in the rows" line was typed in. It is now computed.
- Two "Write a brief" buttons opened the drawer without writing. A failed Check read-back crashed the page. The drawer arithmetic could print a sum that did not add up.
- Copy:
  - The drawer sentence now leads with "29 of 44 … are missing".
  - OTIF reads "Needs review 83.8%".
  - Cap messages now fit the brief drawer.
  - The fallback sentence is capitalized.
  - A chart title was clipped.

**Doesn't match the designs, and why**

- **Sidebar:**
  - No subtitles under the nav items. Native `st.navigation` has no subtitles.
  - The `:material/counter_N:` icons are small outlined circles, not filled ones.
  - The health card sits under the nav, not at the bottom. The sidebar has no bottom slot.
- **The order drawer's title** is "Production order" in the dialog's own large type, not a small-caps eyebrow. `st.dialog` sets its title.
- **Table chips** are Streamlit's colored pills, not a dot plus a word. Native dataframes can't draw a dot.
- **KPI notes** are gray pills, not mono source lines. That is Streamlit's metric delta.
- **Owner initials** are not shown. Plain names are shown instead, because circles can't be drawn in a dataframe cell.
- **No "Download .xlsx".** openpyxl is not installed. Adding it is a new dependency, so I left it for you.
- **No gold "Checks passed" on Supply risk.** Its sentence and the Analyst read the same function, so nothing independent would be checked.
- **The workbook has 11 tabs, while BRAND.md and UI_DESIGN.md say 9.** The dialog counts the real tabs. I didn't edit your docs.
- **The Analyst's sentences are the model's.** Some run past 20 words.
- **Money is rounded to one decimal** ("$4.5M") where BRAND shows two.
- **Supply risk and the drawer** have no "Send to Sheets" button in the title row or the action row.
- **The Analyst's rows** are wider than the card: the last columns scroll.

**Needs you**

1. Deploy secrets: `ANALYST_SESSION_CAP` and `ANALYST_DAILY_CAP` are optional (the defaults apply). Keep a spending limit at your provider too.
2. I ran `scripts/save_demo_answers.py` with your key from .env. It sent 6 questions and a few retries to gpt-5.4-mini. I did not open .env myself.
3. Say if you want openpyxl added for the .xlsx download.
4. Left alone and not committed: `docs/POLISH.md` and `docs/design/07` to `10`, which appeared during the batch.

## Summary of the Dec 21 batch: screenshots, Google Sheets, deployment

**Phases H, I and J are done and pushed.** 581 tests pass (`bash scripts/check.sh`), on Python 3.14 and on 3.12, the version Community Cloud uses by default. Unlike B to G, these three phases were not reviewed by a separate reviewer agent. No live model calls were made; the published scores are unchanged.

**Run it**

```bash
uv sync
uv run streamlit run app.py   # generates the data on first start if there is none
```

To get the README numbers locally, set `YUPANA_AS_OF=2026-12-20` in .env, or run `uv run python -m data.gen --as-of 2026-12-20` first.

**Needs you**

1. Google Sheets: follow [SHEETS_SETUP.md](SHEETS_SETUP.md) (service account, key file, a Sheet shared with it, `SHEETS_SPREADSHEET_ID` in .env). Then run `uv run python -m sheets.export` and `uv run python -m sheets.verify`. Done Dec 23: it ran against real Google, 178 of 178.
2. Deploy: follow [DEPLOY.md](DEPLOY.md) (about 10 minutes). Put `YUPANA_AS_OF = "2026-12-20"` in the app's secrets, or the deployed numbers will differ from the README.
3. Anyone with the deployed link can ask the Analyst on your key. Set a spending limit at the provider, or deploy without the key.

**Blocked:** nothing. I never opened .env or credentials/, so nothing has been tried with your real keys.

**Not mine, left alone:** `assets/`, `docs/BRAND.md`, `docs/UI_DESIGN.md` and `docs/design/` appeared in the folder during the batch. They are not committed and I did not touch them.

**H. Screenshots and UI review** (ce7a148). `scripts/screenshots.py` starts the app headless on its own data and takes 7 full page pictures at 1440 px: the five pages, the Supply risk drawer, and an Analyst answer from a stored plan (no key). They are in the README. Reviewed against UI.md section by section and the section 0 frustrations; fixed:

- The Deploy button and developer menu were shown to visitors.
- Long names were cut off in tables: products and parts are now shown short (full names in the drawers).
- Suppliers were marked "At risk" with no reason in view (one at 94.6% on time). The table now says why.
- OTIF under 90% had no icon and word. It now reads "🔴 Low 83.8%".
- Sparklines dipped at the end, because the current month is partial. They now show whole months only.
- The median line in the Kraljic chart struck through supplier labels.
- The line under each title was a pale caption; it is now body text in gray.

Seen and left: Data health shows about 5 rows of its first table above the fold at 900 px; the Analyst's Evidence column is clipped inside its cell; the page title scrolls away (the sidebar keeps the page name).

**I. Google Sheets workbook** (f941b43), per SPEC section 4a. Live XLOOKUP, SUMIFS and COUNTIFS formulas on the Scorecard, real pivot tables, the Open_PO_Exceptions FILTER tracker, the Data_Health fix list with status dropdowns, and a Check tab that compares each formula with the engine (`sheets.verify` fails on any FALSE). A refresh keeps people's Owner, Status and Notes. Tests run the real formulas through a small evaluator in a fake client, so the Check tab is shown to match. "Send to Sheets" sits next to Download CSV on every table, and says plainly what is missing when Sheets is not set up. Setup steps: [SHEETS_SETUP.md](SHEETS_SETUP.md).

**J. Deployment** (c506142). Community Cloud installs from the committed `uv.lock` (it reads that before requirements.txt or pyproject.toml), so no extra file. Every setting is read from the app's secrets first, then .env. The app generates its data once on first start, a few seconds. Steps: [DEPLOY.md](DEPLOY.md).

Decisions 53 to 69 in [DECISIONS.md](DECISIONS.md) cover this batch.

## Summary of the overnight run (Dec 20 to 21, 2026)

**Phases B to G are done.** Each was compared with SPEC.md and UI.md by a separate reviewer, and what mattered was fixed. 550 tests pass (`bash scripts/check.sh`).

**Run it**

```bash
uv sync
uv run python -m data.gen --as-of 2026-12-20
uv run streamlit run app.py
```

**Needs you**

1. ~~The screenshot spots in README.md are empty.~~ Done in Phase H.

**Blocked:** nothing.

**Live evaluation, final results** (Dec 21, gpt-5.4-mini, data as of Dec 20)

| Analyst | Correct | API calls | Cost |
|---|---|---|---|
| With metrics.yaml | 26 of 30 (87%) | 38 | $0.090 |
| SAP tables only | 6 of 30 (20%) | 36 | $0.057 |
| With metrics.yaml, the 4 failed questions again after fixes | 4 of 4 | 7 | $0.024 |

Total: 81 calls, $0.17 at list prices ($0.75 new input, $0.075 cached input, $4.50 output per million tokens). The first line is the honest score. The fixes came from the failed questions, and the other 26 were not asked again.

| Wrong answer | Why | Fix |
|---|---|---|
| q05 asked which supplier is "main" | "Main supplier" was not defined | Defined in metrics.yaml. A question back about a defined term is sent back |
| q10 named Softgrain instead of Orisento | It subtracted one supplier's share from another's (LAG over suppliers) | LAG and LEAD must follow a date. on_time_trend says that it answers "dropped the most" |
| q11 found no orders | It searched for a supplier named "late supplier", and no table linked orders to open POs | New table order_open_supply. A defined term may not be searched as a name |
| q17 showed the Asian 67.5 days as "Domestic" too (19.4 is right) | Both headlines read the first row. The grader passed it, because the table was right | Two headlines may not read the same value. The grader checks headlines too |

**Held out evaluation** (Dec 21, 10 questions in eval/holdout.yaml, written after the fixes, committed in 932061a before the run, asked once, with metrics.yaml only): **9 of 10 (90%)**, 17 calls, $0.035. For this run, the analyst and metrics.yaml were unchanged since the fixes (cfadaab).

- Wrong: h09, "How many purchase order lines from the last 12 months have no promised delivery date?" (23). The analyst counted receipts without a promised date instead of reading the missing_schedule_line check. That would have given 20: it misses four lines not received yet and adds one that was ordered earlier but received in the period. Its checks refused all three plans, so it said it could not answer and showed no number. The reasons it got back asked for a delivery metric and never named flagged_records, so it could not find the way.
- Fixed afterwards, as q31 of the regular set: right on the first try (23), 1 call, $0.005. A refused plan now names the data quality check that fits the question, and the four checks have synonyms in metrics.yaml. The live answer came from the synonyms, so only tests have used the new refusal message. The held out score stays 9 of 10.
- Seen, not wrong: five of the ten needed a second or third try, mostly because the first plan read a clean table instead of the ready made one.

Without definitions, 19 of the 24 misses are questions back about an undefined term. Five are wrong results: q02 (duplicate supplier not merged), q09 (spread in dollars, not percent), q11 (called all 59 suppliers with any past delivery date late), q28 (duplicates searched by identical name) and q30 (invented its own checks, 100% passed).

**Key numbers per page** (more in the table below)

| Page | Numbers |
|---|---|
| Data health | Score 96.5%. Price errors: $4.47M as keyed, $44.8K expected. Duplicate supplier: #11 and #13 before merging, #4 after |
| Supply risk | 5 of 68 orders at risk, $11.9M. Orisento on time 95% to 70%, lead time 69 to 89 days |
| Spend and savings | Spend $762.3M. Hard savings $4.57M and cost avoidance $8.29M, never summed |
| Analyst | Demo question: 5 orders, $11.9M, right on the first try with a real model |
| Suppliers | Talk to first: Orisento, 74.6 of 100 points |
| Evaluation, live | 26 of 30 with metrics.yaml, 6 of 30 on SAP tables only, 9 of 10 held out |

**Decisions to look at first** (docs/DECISIONS.md)

- 24, 44 and 45: how five evaluation questions were reworded on Dec 21 so that each has one correct answer.
- 20: the evaluation without definitions sees only raw SAP tables, so it measures the definitions together with the tables built from them.
- 34: which reasons may never be named for renegotiating.
- 31 to 33 and 38: what a brief may say, and how its numbers are checked.
- 47 and 50: how the live evaluation is counted.
- 28 and 40 to 43: when an analyst answer is refused, and two gaps that stay open.

Real API calls: 5 overnight, 81 for the live evaluation, 17 for the held out questions, 1 for q31.

## Status

| Phase | State | Tests | Commit |
|---|---|---|---|
| Housekeeping: main equals origin/main, no attribution lines, old branch gone, hook narrowed | done | 121 pass | 24d1c3c |
| B. Pages | done, reviewed | 185 pass | aae33f4 |
| C. AI analyst | done, reviewed | 423 pass | 0527b76 |
| D. Eval | done, reviewed. Live run on Dec 21 | 470 pass | 9657e3b, 1b45a9b, cd4d027 |
| E. Scores and Suppliers | done, reviewed | 444 pass | 2a7d1bc, 6483aac, 3d5cc4a |
| F. Negotiation brief | done, reviewed | 510 pass | c07ad53, d4d40ab, 4c859d4 |
| G. README draft | done, reviewed | 526 pass | 72716c7, ff83f10 |
| H. Screenshots and UI review | done | 556 pass | ce7a148 |
| I. Google Sheets workbook | done, tested against a fake client only | 575 pass | f941b43 |
| J. Deployment ready | done, not yet deployed | 581 pass | c506142 |

Not started: late delivery model (an optional "Could" item).

## Log

- Milestone 1 finished earlier: generator, views, quality checks, metrics, order risk, 121 tests.

- Phase B: engine filters and SQL capture (24c68ed), computed clean tables, shared ui/ layer, three pages, drawers, 23 page tests. App started headless and checked with screenshots at 1440 px, then stopped.
- Phase B review: 13 findings, all fixed with tests (status edits could move to another record after a filter change, "nan" for uninspected suppliers, filtered orders named the wrong supplier, and smaller ones).
- Phase E engine part pulled forward: engine/scores.py, stock_cover_days, safety_stock, and engine/metric_tables.py (ready made metric tables the analyst queries).
- Phase C: synonyms and time words in metrics.yaml (37c9618), SQL guard (8314005), agent loop (0789370), Analyst page (4093c37), provider wrapper tests (c80acf8).
- Phase C review: 19 findings, all fixed with tests (10a052d, c46046f, 0527b76). The main ones: an order value could be counted twice through an alias, a number typed into the SQL passed as a result, and a question's own number could support a made up percentage.
- Phase D: expected answers from the engine, grader, offline run. 30 of 30 with metrics.yaml, 2 of 30 on SAP tables only. The offline run uses hand written reference plans, so it proves the path from plan to grade and says nothing about a model.
- Phase E page: ranked suppliers, weight sliders, Kraljic chart, Priority tab in the drawer.
- Phases D and E review: 21 findings, fixed with tests (3d5cc4a, cd4d027). The main ones: the "without definitions" run still used views built from the definitions, the grader failed some right answers, and "OTIF 96%" was shown as a reason to renegotiate.
- Phase F: Python writes numbered facts, the model cites them, and every number is checked against the facts that its own point cites. Clicking a citation opens the rows behind it.
- Phase F review: the brief accepted "90 day terms" because a fact said "last 90 days", some facts were worded loosely, and a failed rewrite threw away a good brief (all fixed in d4d40ab). The same review found gaps in the analyst's checks: totals repeated by a join, 24 months called 12, numbers typed inside round(), and a query that would have crashed the page (fixed in 4c859d4).
- Last reviews: the README had a loose definition of hard savings, an evaluation command that failed on any other day, and did not say what is not built (fixed in ff83f10). The analyst's checks still let 5 kinds of wrong plans through and refused 3 good ones, for example a quarter counted back from today, or an unknown delivery counted as late (fixed in fff70dc, joins are now checked against the real keys of each table).
- App started headless on Dec 20, all five pages answered, then stopped.
- Real API calls: 5 of 5 used, none left for tonight. Two were rejected (400) because the model names in .env are still placeholder text. Three worked with gpt-5.4-mini set for that process only: the demo question twice (right on the first try in about 4 seconds, 5 orders, $11.9M) and one brief for Orisento (6 seconds, passed the number check on the first try).

- Dec 21: q07, q11, q14, q23 and q26 reworded, "late supplier" and "open purchase order line" defined in metrics.yaml, expected answers filled again by the engine. The evaluation now records tokens, cost, SQL and the reason for every retry, and can ask failed questions again without replacing the first result.

## Key numbers

As of Dec 20, 2026 (seed 42). Page data functions take 0.1 to 0.4 seconds uncached.

| Page | Numbers |
|---|---|
| Data health | Score 96.5% (130 of 3,763 lines flagged). Spend at stake $55.5M as keyed, $51.0M at expected prices. Duplicate supplier: 2 records, $45.0M, #11 and #13 before merging, #4 after. Price unit errors: 12 lines, $4.47M as keyed, $44.8K expected. Receipts before PO: 20 lines, $2.2M. No promised date: 25 lines, $4.4M |
| Supply risk | 5 of 68 orders at risk, $11.9M. 2 short components, 2 suppliers. Orisento on time 95% to 70%, lead time 69 to 89 days (+29%). Arneses over the p chart limit in the last 3 months |
| Spend and savings | 12 month spend $762.3M. Hard savings $4.57M. Cost avoidance $8.29M. Spend under management 74.2%. Maverick spend $6.50M, $858K above contract prices. 12 of 58 suppliers hold 62% of spend. 15 agreements need a decision |
| Analyst | Demo question: 5 orders at risk, $11.9M, same as the Supply risk page |
| Suppliers | Talk to first: Orisento 74.6 points, Voltamere 72.7, Quillonix 71.1, Tidewater 66.1, Emberline 62.1. 19 suppliers without an agreement ($203.4M). 2 contracts end within 90 days ($74.0M). 3 of 12 categories are strategic: Battery, Compute, Sensors (42% of spend) |

## BLOCKED

Nothing is blocked. The model settings are in place: the Dec 21 and Dec 22 evaluations ran live with gpt-5.4-mini.

## How it was built

| Agent | Job | Result |
|---|---|---|
| data-auditor | Confirmed the 8 planted stories with its own SQL and looked for unrealistic data | All 8 confirmed. Led to fixes: PO dates piling up on Fridays, identical lead time spread for every vendor, odd part names |
| reviewer | Compared milestone 1 with SPEC.md and metrics.yaml | No wrong numbers. Led to a fixed drift window, expected spend beside spend at stake, and 7 more tests |
| reviewer | Compared phase B with SPEC.md, UI.md and metrics.yaml | 3 serious, 5 medium and 5 small findings, plus weak tests. All fixed |
| reviewer | Compared phase C with SPEC.md, UI.md and metrics.yaml | 19 findings. All fixed with tests |
| reviewer | Compared phases D and E with SPEC.md, UI.md and metrics.yaml | 21 findings. Fixed with tests |
| reviewer | Compared phase F with SPEC.md and UI.md, and looked for wrong plans that the analyst's checks let through | Brief facts and checks corrected, 8 gaps in the analyst's checks closed, 2 small ones logged as limits (decision 43) |
| reviewer | Compared every claim in README.md with the code | 17 findings. Definitions, setup commands, diagram and limits corrected |
| reviewer | Looked at the rewritten analyst checks for wrong plans that pass and good plans that fail | 8 findings. All fixed with tests |
- Dec 21: live evaluation run, four wrong answers fixed with tests and asked again, results in the README, eval/results.md and eval/results.json.
- Dec 21: 10 held out questions written, committed and then asked live once: 9 of 10.
- Dec 21: the cause of the held out miss fixed, the question added as q31 and asked live: right. The other questions were not asked again.
