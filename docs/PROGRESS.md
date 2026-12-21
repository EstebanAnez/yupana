# Progress

## Summary of the overnight run (Dec 20 to 21, 2026)

**Phases B to G are done.** Each was compared with SPEC.md and UI.md by a separate reviewer, and what mattered was fixed. 550 tests pass (`bash scripts/check.sh`).

**Run it**

```bash
uv sync
uv run python -m data.gen --as-of 2026-12-20
uv run streamlit run app.py
```

**Needs you**

1. The screenshot spots in README.md are empty.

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

Not started: Google Sheets export, deployment, late delivery model.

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

Nothing is blocked. One thing needs you: LLM_MODEL_FAST and LLM_MODEL_SMART in .env hold placeholder text, so the Analyst page says which setting to fill in and does not answer. Put real model names there.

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
