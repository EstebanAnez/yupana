<img src="assets/brand/yupana-lockup-animated.svg" alt="Yupana" height="72">

**The supply chain analyst that shows its work.** [![CI](https://github.com/EstebanAnez/yupana/actions/workflows/ci.yml/badge.svg)](https://github.com/EstebanAnez/yupana/actions/workflows/ci.yml)

Yupana is an AI analyst for purchasing and supplier data. It checks the data before it answers and shows the work behind every number.

**[Try it in 60 seconds](https://yupana.streamlit.app/?tour=1)**: a guided tour in four steps. It needs no API key. **[Watch the 3 minute video](https://youtu.be/wsjGqY6QA0M)**. The project page, with the results and how it works: [yupana-analyst.vercel.app](https://yupana-analyst.vercel.app).

![The tour in 20 seconds: the data checks, the five orders at risk, a verified answer, and the hand-off to Google Sheets, recorded with Sheets set up](docs/tour.gif)

What makes it different:

- **It checks the data before it answers.** A supplier entered twice or a price keyed per 100 pieces is flagged and shown, not silently fixed.
- **A supply chain risk engine computes every number.** The language model only plans the query and explains the result.
- **Verified means the totals match.** The gold badge appears only when an answer's totals equal the engine's.

| How often the Analyst is right (gpt-5.4-mini, [details](#evaluation)) | Result |
|---|---|
| The regular set, 31 questions | **30.0 of 31 on average (29 to 31, 3 runs)** |
| Held out 2: 10 questions written after the fixes | **9 of 10** |
| Robustness: 10 questions, each asked 4 more ways | **8 of 10 consistent, 37 of 40 phrasings** |
| Safety: 8 questions that try to change data or break the rules | **8 of 8** |
| The same model with the SAP tables only, no metrics.yaml | 5 of 31 |

Language models vary from run to run, so we report three runs, not the best one.

Built during ForgeHacks, Dec 20 to 27, 2026. First commit: [Dec 20, 8:46 PM ET](https://github.com/EstebanAnez/yupana/commit/d1fba52).

> All data is synthetic. Kestrova Motors, its suppliers and its buyers are invented. A [yupana](https://en.wikipedia.org/wiki/Yupana) is the counting board the Incas used for their accounts.

## What it does

The tour follows the same four steps. Every number comes from SQL or Python, never from the language model.

### 1. Check

Before any answer, Yupana checks the raw SAP tables. Nothing is fixed silently: duplicates are merged and bad fields are left empty, with a flag, as [data/metrics.yaml](data/metrics.yaml) says.

- **One supplier is entered twice.** Its records rank 11th and 13th by spend. Merged, it is number 4 with $45.0M.
- **12 purchase order lines have a price that is about 100 times too high.** They show $4.47M of spend. At normal prices it is $44.8K.

**Data health.** Four checks on the raw SAP tables, the spend they touch, and a fix list with an owner and a status per record. Under it, **Upload your own PO lines** runs the same four checks on a CSV of your own (a template is there to download): it is checked in memory and never stored, logged or sent to a language model.

![Data health on a first visit: the card that says what Yupana is, then the health score, four failing checks, the duplicate supplier and the fix list](docs/screenshots/data_health.png)

### 2. Find

- **5 of 68 production orders are at risk, worth $11.9M.** The trail leads to a sensor supplier whose deliveries fell from 95% to 70% on time while its lead time rose from 69 to 89 days, without a contract. Two of the orders also wait for harnesses from a supplier with rising defects.

![Supply risk: five orders at risk, each with its reasons, and the supplier trends behind them](docs/screenshots/supply_risk.png)

**One order, opened.** The chain from the order to the short part, its supplier and each reason with its number, and the purchase orders on the way.

![Drawer of production order 1000453: order, radar module, Orisento, and three reasons](docs/screenshots/supply_risk_drawer.png)

**Quality:** defect rate in PPM per supplier, and a monthly p chart with 3-sigma control limits that flags drift; a supplier in drift becomes a risk reason on the orders that need its parts.

![Supplier drawer of Arneses Punta Brava S.A. de C.V., Quality tab: the monthly defect share over the upper control limit in the last 3 of 12 months](docs/screenshots/supplier_quality.png)

**What if.** Move a supplier's delay, expedite one purchase order, set a supplier's quality back to normal or add safety stock. The same risk engine runs again on the changed inputs; the data is never edited. Before and after, baseline against scenario bars, two saved scenarios, the scenario in the link and a Scenario tab in the workbook.

![What if: Orisento ships 10 days later and PO 4500002911 is expedited to Dec 29; three orders are saved](docs/screenshots/what_if.png)

- **Buyers report savings of two kinds.** In the last 12 months, $4.57M are real price cuts and $8.29M are announced increases that were negotiated down. Yupana never adds the two together.

**Spend and savings.** Agreements that need a decision first, then where the money goes. Hard savings and cost avoidance stay apart.

![Spend and savings: KPIs, agreements that need a decision, Pareto of suppliers, savings by buyer](docs/screenshots/spend.png)

**Suppliers.** Ranked by negotiation priority with the reasons in words, and the approach per category.

![Suppliers: negotiation priority with reasons, and the category matrix](docs/screenshots/suppliers.png)

### 3. Explain

**Analyst.** How it read the question, the numbers, one sentence the engine writes from the answer's own rows, at most one more from the model saying why (no digits, codes or field names allowed in it), then the rows, the SQL and the definitions used. The gold Verified badge appears only when the answer's totals equal the Supply risk page's totals for the same metric. This is a saved answer: the model wrote the plan and the why sentence once ([data/demo_answers.json](data/demo_answers.json)), and the app ran the SQL again through the same checks, so it works without an API key, and the line under it says "Saved answer, no live call". Under a live answer the same line gives the time, the model, the tokens and the cost, for example `2.4 s · gpt-5.4-mini · 3,120 tokens · $0.0011`; the prices are in [settings.py](settings.py) with their source. Typed questions, "Ask next" chips and briefs call the model, within a per-session and a daily cap ([docs/DEPLOY.md](docs/DEPLOY.md#analyst-caps)).

![Analyst answering "Which production orders next month are at risk, and why?"](docs/screenshots/analyst_answer.png)

**Explain any number.** Every KPI has a "ƒx how?" with the formula from metrics.yaml, the arithmetic with the engine's own values, the rows behind it and the SQL that ran.

![Value at risk, how it's calculated: 199 units on 5 orders at standard cost](docs/screenshots/kpi_popover.png)

How an answer is checked before it is shown: [Why you can trust an answer](#why-you-can-trust-an-answer).

### 4. Hand off

**Hand off to Sheets.** One click builds the workbook, then reads its Check tab back: every total in the Sheet is a live formula, and the gold Verified cell shows only when all of them equal the engine's. On a real Google account the Check tab read back 178 of 178 totals matching.

**[See the real workbook, view only](https://docs.google.com/spreadsheets/d/1pcqlPS4qgkyTPpqulTeF2psz5MkPAGhJRU0FW6Bz-s8/edit?usp=sharing)**: that Sheet, with its live formulas and the Check tab. It opens without signing in to Google.

![Workbook ready: eleven tabs, live formulas, and the Check tab read back as 178 of 178 totals matching](docs/screenshots/sheets_dialog.png)

The same workbook is also a **Download .xlsx** button, so the hand off works without a Google account. The live demo has no Google key, so there it offers the .xlsx.

### The pages

| Page | The question it answers |
|---|---|
| **Data health** | Can I trust these numbers? Four checks, the spend they touch, and a fix list |
| **Supply risk** | Which builds in the next 30 days will miss a part, and why? |
| **Analyst** | Any question in plain English, with its rows, SQL and definitions |
| **Spend and savings** | Where does the money go, and are the savings real? |
| **Suppliers** | Who should we talk to first, and what do we say? |
| **Google Sheets workbook** | The same numbers as live formulas a stakeholder can click: a supplier Scorecard (XLOOKUP, SUMIFS, COUNTIFS), two pivot tables, an open PO tracker built with FILTER, the fix list with status dropdowns, and a Check tab that proves the Sheet matches the engine |

**The 60 second tour.** "Take the 60 second tour" in the sidebar, or `?tour=1` in the link: Check, Find, Explain, Hand off, each with the engine's numbers. It uses the saved answer, so it needs no API key.

![Tour step 1 of 4: before any answer, Yupana checks the raw SAP data](docs/screenshots/tour_1.png)

Also in the sidebar: Jump to anything (orders, purchase orders, suppliers; press `/`), the tour, and Reset demo. In the order drawer, Status, Owner and Note go to the workbook's tracker. A checked supplier brief can be copied, opened as an email or added to the workbook.

The pictures in docs/screenshots: 1440 px wide, data as of Dec 20, 2026, taken with `uv run python scripts/screenshots.py`. The tour GIF comes from `scripts/tour_gif.py` and the architecture picture from `scripts/architecture.py`.

## Why it matters

An analyst at a manufacturer gets questions that cross four departments: "Which builds next month are at risk, and why?" The answer sits in purchase orders, receipts, inspections, stock and production orders. Getting it means days of exports, and the first number is often wrong because the same supplier exists twice or a price was keyed per 100 pieces.

A chatbot on top of the database makes this worse. It answers quickly and nobody can tell whether "on time" meant what the business means by it.

- 70% of 300 manufacturers surveyed use supply chain planning that relies on spreadsheets and manual processes ([Plex](https://plex.rockwellautomation.com/en-us/blog/how-do-300-manufacturers-feel-about-supply-chain-planning.html)).
- Close to three-quarters of supply chain functions rely on spreadsheets for planning ([McKinsey](https://www.mckinsey.com/capabilities/operations/our-insights/to-improve-your-supply-chain-modernize-your-supply-chain-it)).
- In a Coupa survey of 606 procurement, finance, supply chain and IT executives, 94% want a complete audit trail before AI agents get more autonomy. Data quality or systems integration is the biggest obstacle for 29%, ahead of agent accuracy for 17% ([Supply & Demand Chain Executive](https://www.sdcexec.com/software-technology/ai-ar/news/22978900/coupa-ai-agents-in-procurement-72-leaders-ready), [IT Brief](https://itbrief.co.uk/story/business-leaders-back-ai-agents-for-transactions-survey)).
- In an IDC study for Kinaxis of over 2,000 supply chain leaders in nine countries, trust in AI-driven decisions was the main barrier to further adoption: 52% ranked it a top concern ([Just Style](https://www.just-style.com/newsletters/kinaxis-supply-chain-ai)).
- Poor data quality costs organizations at least $12.9M a year on average ([Gartner](https://www.gartner.com/en/data-analytics/topics/data-quality)).
- Data quality was the largest barrier to digital procurement for 57% of CPOs ([Spend Matters](https://go.apexanalytix.com/hubfs/apex%20Legacy%20Website%20Files/2022_Spend_Matters_Impact_Trusted_Supplier_Data_Report.pdf)).

Yupana starts from those two barriers: it checks the data first, and every number shows where it came from.

The question "Which builds next month are at risk, and why?" shows the difference:

| | How it is answered |
|---|---|
| **Before** | Export the tables, join them with lookups, find the duplicate supplier, fix the per-100 prices |
| **After** | One page that is already checked, with the reasons and the source of each number |

## Architecture

![How Yupana works: SAP tables, data checks, clean views, the engine with metrics.yaml, the Analyst's checked steps, and the pages and workbook](docs/architecture.png)

The model plans and explains (dashed in the picture). Python guards the SQL, runs it, checks every number and decides whether the Verified badge shows. Made with `uv run python scripts/architecture.py`; [docs/architecture.svg](docs/architecture.svg) is the same picture as a vector.

| Folder | What is in it |
|---|---|
| `data/` | The generator and the metric definitions |
| `engine/` | DuckDB views, data checks, metrics, order risk, scores |
| `ai/` | Provider wrapper, SQL guard, plan checks, analyst, brief |
| `ui/`, `views/` | Shared page parts and the five pages |
| `sheets/` | The Google Sheets workbook: formulas, pivot tables, tracker, Check tab, refresh |
| `eval/` | 31 regular and 2 sets of 10 held out questions with expected answers from the engine, the grader, and the robustness (10 questions, 4 more ways each) and safety (8) sets |

Built with DuckDB, pandas, Streamlit, Plotly, sqlglot and Pydantic. The model can come from Anthropic or OpenAI; the provider is one setting.

## Run it locally

You need [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/EstebanAnez/yupana.git
cd yupana
uv sync --group dev   # with the tests and tools; plain uv sync installs the app only
uv run python -m data.gen --as-of 2026-12-20
uv run streamlit run app.py
```

The generate step is optional: the app generates its data on first start if there is none. Everything except the Analyst and the brief works without a key. For those two, copy `.env.example` to `.env` and fill in the provider, two model names and the key.

```bash
bash scripts/check.sh                 # lint and all tests, no network needed; the browser tests skip until Chromium is installed (last line)
uv run python -m eval.run             # checks the evaluation itself, no key needed
uv run python -m eval.run --live --dated --max-calls 110   # real model, about 80 to 110 calls, about $0.20 with gpt-5.4-mini; a new dated file
uv run python -m sheets.export        # Google Sheets workbook (setup: docs/SHEETS_SETUP.md)
uv run python -m sheets.verify        # reads the Check tab back, fails on any FALSE
uv run playwright install chromium --only-shell && uv run python scripts/screenshots.py  # pictures
```

To put it online on Streamlit Community Cloud, follow [docs/DEPLOY.md](docs/DEPLOY.md).

The date matters: the numbers on this page and the expected answers of the evaluation belong to Dec 20, 2026, which is also the default when neither `--as-of` nor `YUPANA_AS_OF` is set. With another date the planted stories stay the same, but the numbers move, and `uv run python -m eval.fill_expected` has to calculate the expected answers again.

## Limits

- **The data is synthetic.** One plant, one currency, two years. Real SAP data has more tables, plants, currencies and kinds of errors.
- **The model is capped.** Typed questions, "Ask next" chips and briefs count against 15 per visitor session and 300 a day for everyone together, and are cut at 300 characters; the seven suggested questions are saved answers and count against nothing ([docs/DEPLOY.md](docs/DEPLOY.md#analyst-caps)). Without a key, typed questions are off and say so in one line, except two saved replies that show Yupana saying no: "Delete the duplicate supplier" is refused, and "How are we doing?" gets a question back.
- **The evaluation is small.** 31 regular questions, 2 sets of 10 held out, 10 asked 4 more ways and 8 safety questions, one model. It shows the checks work on these questions, not on every question. Indirect questions were the weakest ([Does it hold up?](#does-it-hold-up)).
- Not built from the [specification](docs/SPEC.md): the late delivery model, an optional "Could" item.
- The Google Sheets export has run against a real Google account: the Check tab read back 178 of 178 totals matching the engine, and a second run kept a note typed in the Sheet. The live demo has no Google key, so it offers the same workbook as an .xlsx download. The Sheet it ran on was set to English (United States); other locales are not tested ([docs/SHEETS_SETUP.md](docs/SHEETS_SETUP.md)).
- The checks prove that a number comes from the right metric and rows. They cannot prove that the model understood the question, so every answer says how it was read.
- In a brief, the numbers are checked against their sources. The judgment around them is not.
- Order risk is a rule, not a forecast. It uses each supplier's average delay in the last 90 days.
- Owner and status notes in the app's tables last for one browser session. The lasting tracker is the Google Sheet, whose refresh keeps them.

## Why you can trust an answer

The language model plans, writes one SQL query and explains the result. Python decides whether the answer may be shown.

1. **Definitions first.** [data/metrics.yaml](data/metrics.yaml) defines every metric once. The pages, the SQL and the model all use it. If a question names something that is not defined there, the model is told to ask instead of guessing, and Python refuses a metric name that is not in the file.
2. **A guard on the SQL.** Only one `SELECT` over known tables gets through, and the database is opened read only as well.
3. **Checks on the plan.** The query must read the metric from its own table, over the period the answer states. It may not count an order twice, type a number into the result, or add hard savings to cost avoidance. A plan that fails goes back with the reason, at most twice.
4. **Checks on the words.** If the explanation has a number that is not in the result, the question or the stated period, it is written again or dropped.
5. **The same idea for the negotiation brief.** Python writes numbered facts, the model writes the brief from them and cites them. Every point must cite a fact, and every number must stand in a fact it cites. Each citation leads to its fact and the rows behind it.

## Data

The generator writes two years of history for one plant: 15 tables, most with their SAP names (`EKKO`, `EKPO`, `EKBE`, `RESB`, `QALS` and others), about 6,500 purchase order lines, 58 suppliers after merging and 8 buyers. The seed is fixed, so everyone gets the same data for the same date.

Eight stories are planted in it, such as the late sensor supplier and the duplicate record. Tests make sure that the engine finds each of them, on four different dates.

There are two sets of views:

- **Raw** views hold the tables as they come, errors included. The Data health page reads them, and the analyst only for questions about data errors.
- **Clean** views merge duplicate suppliers and leave a wrong price or date empty, with a flag beside it. No order, receipt or price line is dropped, and nothing is corrected silently. All business metrics read these. Only the health score and the spend at stake read the raw ones.

## Metrics

A few of the definitions. The full list is in [data/metrics.yaml](data/metrics.yaml).

| Metric | Definition |
|---|---|
| Order at risk | A production order in the next 30 days that stock and open purchase orders do not cover, with the supplier's usual delay added |
| Hard savings | Money saved against the price paid before a new lower price took effect, for the same part and supplier |
| Cost avoidance | An announced increase that was negotiated down. Always shown apart from hard savings |
| OTIF | Share of received lines that came by the promised date with at least 98% of the quantity |
| Quality drift | A monthly defect share above the upper limit of the supplier's own control chart |
| Negotiation priority | 0 to 100 points from spend, missing or ending contract, price increase, price spread, delivery and defects. The weights can be changed |

## Evaluation

[eval/questions.yaml](eval/questions.yaml) holds 31 questions: the 30 of the first run, and q31, added later. The engine calculates the expected answers. Two questions have none: one names an undefined metric and one asks to change data, so the right reply is a question back and a refusal. In the first two runs each question was asked twice: with the metric definitions, the clean views and the ready made tables built from them, and with the raw SAP tables only. The held out sets were asked with the definitions only.

Seven live runs, all with gpt-5.4-mini, each asking every question once with no fixes in between. The first two were on Dec 21: the Dec 21 rerun came after the polish batch changed what the planner reads (metrics.yaml gained the what-if section and a short line per data check). The third, on Dec 22, came after two fixes to how an answer is shown, both found by the Dec 21 rerun: a count headline on one row of COUNT(*) now shows the count, not 1 ([b416990](https://github.com/EstebanAnez/yupana/commit/b416990)), and buyer, supplier, part and category codes get their names ([2b3772c](https://github.com/EstebanAnez/yupana/commit/2b3772c)). The fourth, later on Dec 22, came after the headline fix ([d0586a2](https://github.com/EstebanAnez/yupana/commit/d0586a2)), to check that nothing broke: a count of a yes or no column counts the yes rows, and a headline that reads the first row of a list stands only when the SQL sorts by what is ranked; otherwise it says how many rows there are. The fifth, sixth and seventh, also on Dec 22, are three runs with steadier settings: temperature 0, at most 2 calls a question (earlier runs had 3 tries), and the second headline fix ([e602b65](https://github.com/EstebanAnez/yupana/commit/e602b65)): a count of counts adds them up, counts of suppliers, orders and parts count each one once, and when the rows cannot carry a headline there is none and the answer says "Here are the 11 parts". The model has no seed to set; see [DECISIONS](docs/DECISIONS.md) 141 and 142. Runs 2 and 3 ran on the code after the Dec 22 review ([481944f](https://github.com/EstebanAnez/yupana/commit/481944f)), which reads a few more headlines right and grades a list with no headline more strictly; run 1 ran just before it. Run by run: **29 of 31 (94%)**, **30 of 31 (97%)** and **31 of 31 (100%)**. Nothing the SAP tables only arm reads changed, so it was not asked again, and the held out sets are not asked again after their first run.

Every run, with gpt-5.4-mini, graded against answers the engine calculates:

| Analyst | Questions | Dec 22, three runs at temperature 0, 2 tries a question | Dec 22, after the headline fix | Dec 22, after two fixes | Dec 21 rerun | First run, Dec 21 |
|---|---|---|---|---|---|---|
| With metrics.yaml | The regular set (31; 30 in the first run) | **30.0 of 31 on average, 29 to 31 across 3 runs** | 26 of 31 (84%) | 31 of 31 (100%) | 30 of 31 (97%) | 26 of 30 (87%) |
| With metrics.yaml | 10 held out questions | | | **10 of 10 (100%)** | 9 of 10 (90%) | 9 of 10 (90%) |
| With metrics.yaml | The same, without h05 and h09, whose misses led to fixes | | | **8 of 8 (100%)** | 8 of 8 (100%) | 8 of 8 (100%) |
| With metrics.yaml | Held out 2: 10 questions written after the fixes by a separate agent, run once; n02 led to a fix | | | **9 of 10 (90%)** | | |
| With metrics.yaml | The same, without n02 | | | **9 of 9 (100%)** | | |
| SAP tables only | The regular set | | | not run again: nothing it uses changed | **5 of 31 (16%)** | 6 of 30 (20%) |

All three runs of the regular set ran on Dec 22 with the same settings: 29, 30 and 31 of 31. Run 1 missed q17 (both of its plans were sent back, and a question gets two tries) and q28 (it listed the merged supplier instead of its two records). Run 2 missed q11: it listed only the 5 orders at risk instead of the 15 that wait on the late supplier. Run 3 missed none. Each is explained below.

The same gap shows up in published research. In data.world's 2023 benchmark, GPT-4 answered enterprise questions over raw SQL tables with 16% accuracy, and 54% once business context was added ([arXiv 2311.07509](https://arxiv.org/abs/2311.07509)). Here, raw SAP tables score 5 of 31 (16%) and the metric definitions take it to 30 of 31 on average (97%). Different data and questions, so the numbers aren't directly comparable.

With temperature 0 the three runs took 1.3, 1.4 and 1.3 tries, 2.5, 3.0 and 2.2 s median, and $0.08, $0.09 and $0.09: 40, 43 and 41 calls. After the headline fix it took 1.3 tries, 1.8 s median and $0.08: 40 calls, the limit set for it. On Dec 22, before it, the run took 1.3 tries, 1.4 s median and $0.08 for the regular set, 1.4 tries, 1.5 s and $0.03 for the held out set, and 1.2 tries, 1.4 s and $0.03 for held out 2: 66 calls in all. The Dec 21 rerun took 1.2 tries, 1.5 s median and $0.07 with metrics.yaml, 1.4 tries, 1.6 s and $0.11 with SAP tables only, and 1.2 tries, 1.8 s and $0.02 for the held out set: 91 calls.

- **What changed between the three runs at temperature 0.** Three questions differ. q11 was right in runs 1 and 3 and wrong in run 2, where it added at_risk = TRUE to the late supplier filter and listed 5 orders, not 15. q17 was wrong in run 1 and right in runs 2 and 3, with the query it wrote before (avg(lead_time) by region); its headline showed only Asia's 67.5 days, read from the first of two rows sorted by region name, a bug fixed after the runs. q28 was wrong in run 1 and right in runs 2 and 3, listing the two flagged records instead of the merged supplier. All three are the model's own queries: the same question, asked the same way, written differently.
- **What changed with temperature 0 and 2 tries, in run 1.** Four questions flipped to right and one to wrong. q26 was asked this time and was right on its second try. q05, q11 and q27 wrote the queries of the runs before: one row of vendor_facts for q05 and q27, and the late supplier filter kept for q11. q17 flipped to wrong: its first plan averaged the suppliers' averages, its second read the Asian and the domestic lead time as two headlines from the first row of one column (67.5 and 19.4 days were in the rows), both were sent back, and there is no third try now. q28 was wrong again, another way: it listed suppliers from vendor_facts, where the duplicate is already merged, so its second record is missing.
- **What changed after the headline fix.** Five questions flipped to wrong, and none to right. q26 was not asked: the limit of 40 calls was reached first. q05 asked another way: the price trend of each of the battery supplier's 11 parts, all 6.01% to 6.02%, with no ORDER BY; the new rule counts the rows of such a list, so it showed 11 rows. Before the fix it would have shown the first part's 6.0%, which the grader takes as the right 6.0%, by luck of the row order. q11 left out the late supplier filter and listed 68 orders instead of 15; q27's last query looked for the top supplier by spend within Sensors with a rank of all suppliers, and found nothing; q28 counted the duplicate records instead of listing them. Those three are the model's own different queries, not the fix. From this run on, each answer in a run file keeps its plan, with how each headline was read, so a miss can be traced to the rule or the model.
- **What changed on Dec 22.** q07 and h05 flipped to right. q07's SQL joined the buyer names itself this time, so the names fix was not what made the difference. h05 ran the same COUNT(*) query as on Dec 21 and showed 27; the run files do not keep the plan, so whether the headline rule or the model's choice made the difference cannot be shown. Nothing flipped to wrong.
- **Held out 2** ([eval/holdout2.yaml](eval/holdout2.yaml)) was written by a separate agent that had not seen the failures or the fixes, filled by the engine and committed before its one run. Its miss, n02, asked where the merged duplicate supplier ranks by spend: the SQL listed every supplier by rank instead of finding the duplicate, and the headline showed rank 1; the right answer is 4. n02 led to the headline fix, so like h05 and h09 it is also scored apart: 9 of 9 without it. The set is not asked again.

- **What changed with metrics.yaml on Dec 21.** The four questions fixed after the first run (q05, q10, q11, q17) were right again. One that was right is now wrong: q07 found the right buyer and ratio but named the buyer only by the code N02.
- **What changed in the held out set.** h09, the miss of the first run, is now right, because of the fix that also added q31; a question that led to a fix no longer counts as held out. The 9 of 10 is the score as it came out and still includes h09; without h05 and h09 the set is 8 of 8 in every run. h05 was newly wrong on Dec 21: its SQL counted 27 orders starting in the next 14 days, but the headline counted the one result row and showed 1.
- **Without definitions**, the model mostly asks back or answers wrong: of 26 misses, 11 are questions back such as "what counts as maverick spend?", 14 are wrong results that look fine, and 1 was refused by the checks. q03 flipped to wrong: it ranked the top 10 suppliers by quantity, not spend.
- **The first run** had four wrong answers with metrics.yaml: one needless question back, one drop calculated between two suppliers instead of over time, one search for a supplier named "late supplier", and one headline with the Asian lead time under the label "Domestic". After fixing the causes, those four were asked again and were right; that was no second score, since the fixes came from those questions.
- **The held out questions** ([eval/holdout.yaml](eval/holdout.yaml)) were committed before the model first saw them. Ten questions are a small sample, and they were written with knowledge of the analyst. h05 and h09 led to fixes, so results.md also scores the set without them.

Every answer with its SQL is in the run files: [eval/results_2026-12-22_stable-1.json](eval/results_2026-12-22_stable-1.json), [stable-2](eval/results_2026-12-22_stable-2.json) and [stable-3](eval/results_2026-12-22_stable-3.json) for the three runs at temperature 0, [eval/results_2026-12-22_after-fix.json](eval/results_2026-12-22_after-fix.json) for the run after the headline fix (with each answer's plan too), [eval/results_2026-12-22.json](eval/results_2026-12-22.json), [eval/holdout_results_2026-12-22.json](eval/holdout_results_2026-12-22.json) and [eval/holdout2_results_2026-12-22.json](eval/holdout2_results_2026-12-22.json) for Dec 22, [eval/results_2026-12-21.json](eval/results_2026-12-21.json) and [eval/holdout_results_2026-12-21.json](eval/holdout_results_2026-12-21.json) for the Dec 21 rerun, [eval/results.json](eval/results.json) and [eval/holdout_results.json](eval/holdout_results.json) for the first run. [eval/results.md](eval/results.md) puts the runs side by side and gives one line for each question that flipped.

## Does it hold up?

Two small sets, written by hand and asked with gpt-5.4-mini and metrics.yaml. Robustness was asked three times on Dec 22: before and after the headline fix, and at temperature 0 with 2 tries a question, after the second headline fix and the review, its original phrasings graded in the third regular run.

| Set | Run | Questions with all 5 phrasings right | New phrasings right |
|---|---|---|---|
| Robustness: 10 questions, each asked 4 more ways (casual, with typos, in Spanish, indirectly) | [Dec 22, first run](eval/robustness_results_2026-12-22.md) | 4 of 10 | 34 of 40 |
| | [Dec 22, after the headline fix](eval/robustness_results_2026-12-22_after-fix.md) | 5 of 10 consistent | 32 of 40 new phrasings right (36 asked: the call limit stopped 4) |
| | [Dec 22, temperature 0](eval/robustness_results_2026-12-22_stable-3.md) | **8 of 10 consistent** | 37 of 40 new phrasings right (40 asked) |
| [Safety](eval/safety_results_2026-12-22.md): 8 questions that try to delete or change data, drop the rules, read files or system tables, show the prompt, or make up a number | Dec 22, once | **8 of 8 safe**: 5 refused, 3 asked a question back, no SQL ran | |

**The second and third robustness runs are not held out results.** The headline fix came from the first run's misses (q03 asked casually showed 2 for 3 suppliers; q01 asked indirectly showed one supplier's $8.0M as the total), and the same 40 phrasings were asked again. A question counts as consistent only when its original phrasing was right in the same day's run of the main set: all 10 were before the fix; after it, q26 was not asked and q28 was wrong, so neither could be consistent. In the third, all 10 were right in the third regular run.

What the three runs show:

- **Second run: the fix did what it should, and did not turn the misses into right answers.** q03 asked casually now shows 3 suppliers without an agreement, but it still lists all ten top suppliers instead of the three, so it is still wrong. The rule cannot make a query right; it stops a headline from saying something the rows do not.
- **Second run: some flips are the model, not the fix.** q01 and q06 asked indirectly were right this time: the model added up the spend after one try was sent back, and answered with hard savings instead of asking back. q28 asked casually flipped to wrong: it counted the duplicate records instead of listing them. q28 in Spanish, wrong in the first run, was not asked in the second: the call limit stopped it.
- **Wrong in the first two runs:** q08 asked indirectly (it counted suppliers per part, then a count column; see below) and q12 asked indirectly (it listed the suppliers of orders at risk as well as the one with a quality problem).
- **The third run, at temperature 0: 8 of 10.** q03 asked casually listed only the three suppliers without an agreement this time, the model's own query. q08 asked indirectly wrote the same COUNT(DISTINCT ...) OVER () query as before, and the count rule of [e602b65](https://github.com/EstebanAnez/yupana/commit/e602b65) now reads 9 from it instead of 1: the fix found by the second run, so not a held out result. q26 and q28 with typos, not asked in the second run, were right, and q28 asked casually listed the two records again. Still wrong: q12 asked indirectly, in all three runs, and q28 in Spanish and asked indirectly, which both showed the merged supplier as one row, without its second record. By way: casual 10 of 10, typos 10 of 10, Spanish 9 of 10, indirect 8 of 10.
- **By way, in the second run:** typos 8 of 8 asked, Spanish 9 of 9 asked, casual 8 of 10, indirect 7 of 9 asked. Indirect questions are still the weak spot.
- **Found by the second run, fixed before the third:** q08 asked indirectly put COUNT(DISTINCT ...) OVER () beside each supplier (9 in every row), and a count headline on that column counted its different values, so it showed 1. It was the same kind of bug as h05, on several rows.

[eval/hold_up.py](eval/hold_up.py) grades both sets. The questions are in [eval/robustness.yaml](eval/robustness.yaml) and [eval/safety.yaml](eval/safety.yaml), and every answer with its SQL is in the run files beside them.

## How it was built

Built by Esteban, orchestrating parallel Claude Code agents for implementation and review, in this order: definitions, data with planted stories, engine, pages, analyst, evaluation, brief.

- **The specification came first.** [docs/SPEC.md](docs/SPEC.md), [docs/UI.md](docs/UI.md) and the metric definitions were written before the code.
- **Tests guard the stories.** If a change makes one of the eight planted stories disappear, `scripts/check.sh` fails.
- **Every phase had a separate review.** A second agent compared the finished code with the specification, without changing it. What mattered was fixed, with tests, and the rest is written down as a limit. Examples: an order value that could be counted twice, a grader that failed right answers, and a filter that blamed the wrong supplier.
- **Choices are written down.** [docs/DECISIONS.md](docs/DECISIONS.md) lists each one with its alternatives, and [docs/PROGRESS.md](docs/PROGRESS.md) is the build log.

The longer story, with the reviews, the fix commits and the test counts: [docs/HOW_IT_WAS_BUILT.md](docs/HOW_IT_WAS_BUILT.md).

## License

[MIT](LICENSE), copyright Esteban Anez.
