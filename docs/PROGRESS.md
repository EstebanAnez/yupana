# Progress

Overnight run, started Sun Dec 20 2026.

## Status

| Phase | State | Tests | Commit |
|---|---|---|---|
| Housekeeping: main equals origin/main, no attribution lines, old branch gone, hook narrowed | done | 121 pass | 24d1c3c |
| B. Pages | done, reviewed | 185 pass | aae33f4 |
| C. AI analyst | done, reviewed | 423 pass | 0527b76 |
| D. Eval | done, in review. Offline only, --live never run | 423 pass | 9657e3b, 1b45a9b |
| E. Scores and Suppliers | done, in review | 423 pass | 2a7d1bc, 6483aac |
| F. Negotiation brief | not started | | |
| G. README draft | not started | | |

Next step: fix what the reviewer finds in phases D and E, then ai/brief.py.

## Log

- Milestone 1 finished earlier: generator, views, quality checks, metrics, order risk, 121 tests.

- Phase B: engine filters and SQL capture (24c68ed), computed clean tables, shared ui/ layer, three pages, drawers, 23 page tests. App started headless and checked with screenshots at 1440 px, then stopped.
- Phase B review: 13 findings, all fixed with tests (status edits could move to another record after a filter change, "nan" for uninspected suppliers, filtered orders named the wrong supplier, and smaller ones).
- Phase E engine part pulled forward: engine/scores.py, stock_cover_days, safety_stock, and engine/metric_tables.py (ready made metric tables the analyst queries).
- Phase C: synonyms and time words in metrics.yaml (37c9618), SQL guard (8314005), agent loop (0789370), Analyst page (4093c37), provider wrapper tests (c80acf8).
- Phase C review: 19 findings, all fixed with tests (10a052d, c46046f, 0527b76). The main ones: an order value could be counted twice through an alias, a number typed into the SQL passed as a result, and a question's own number could support a made up percentage.
- Phase D: expected answers from the engine, grader, offline run. 30 of 30 with metrics.yaml, 2 of 30 on SAP tables only. The offline run uses hand written reference plans, so it proves the path from plan to grade and says nothing about a model.
- Phase E page: ranked suppliers, weight sliders, Kraljic chart, Priority tab in the drawer.
- Real API calls: 4 of 5 used. Two were rejected (400) because the model names in .env are still placeholder text. Two worked with gpt-5.4-mini set for that process only: the demo question was right on the first try in about 4 seconds (5 orders, $11.9M).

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
