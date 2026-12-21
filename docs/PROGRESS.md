# Progress

Overnight run, started Sun Dec 20 2026.

## Status

| Phase | State | Tests | Commit |
|---|---|---|---|
| Housekeeping: main equals origin/main, no attribution lines, old branch gone, hook narrowed | done | 121 pass | 24d1c3c |
| B. Pages | done, reviewed | 185 pass | aae33f4 |
| C. AI analyst | not started | | |
| D. Eval | not started | | |
| E. Scores and Suppliers | engine part done early (the analyst needs it), page to do | 29 score tests | |
| F. Negotiation brief | not started | | |
| G. README draft | not started | | |

Next step: ai/guard.py, ai/llm.py, ai/agent.py, then the Analyst page.

## Log

- Milestone 1 finished earlier: generator, views, quality checks, metrics, order risk, 121 tests.

- Phase B: engine filters and SQL capture (24c68ed), computed clean tables, shared ui/ layer, three pages, drawers, 23 page tests. App started headless and checked with screenshots at 1440 px, then stopped.
- Phase B review: 13 findings, all fixed with tests (status edits could move to another record after a filter change, "nan" for uninspected suppliers, filtered orders named the wrong supplier, and smaller ones).
- Phase E engine part pulled forward: engine/scores.py, stock_cover_days, safety_stock, and engine/metric_tables.py (ready made metric tables the analyst queries).

## Key numbers

As of Dec 20, 2026 (seed 42). Page data functions take 0.1 to 0.4 seconds uncached.

| Page | Numbers |
|---|---|
| Data health | Score 96.5% (130 of 3,763 lines flagged). Spend at stake $55.5M as keyed, $51.0M at expected prices. Duplicate supplier: 2 records, $45.0M, #11 and #13 before merging, #4 after. Price unit errors: 12 lines, $4.47M as keyed, $44.8K expected. Receipts before PO: 20 lines, $2.2M. No promised date: 25 lines, $4.4M |
| Supply risk | 5 of 68 orders at risk, $11.9M. 2 short components, 2 suppliers. Orisento on time 95% to 70%, lead time 69 to 89 days (+29%). Arneses over the p chart limit in the last 3 months |
| Spend and savings | 12 month spend $762.3M. Hard savings $4.57M. Cost avoidance $8.29M. Spend under management 74.2%. Maverick spend $6.50M, $858K above contract prices. 12 of 58 suppliers hold 62% of spend. 15 agreements need a decision |

## BLOCKED

Nothing.

## How it was built

| Agent | Job | Result |
|---|---|---|
| data-auditor | Confirmed the 8 planted stories with its own SQL and looked for unrealistic data | All 8 confirmed. Led to fixes: PO dates piling up on Fridays, identical lead time spread for every vendor, odd part names |
| reviewer | Compared milestone 1 with SPEC.md and metrics.yaml | No wrong numbers. Led to a fixed drift window, expected spend beside spend at stake, and 7 more tests |
| reviewer | Compared phase B with SPEC.md, UI.md and metrics.yaml | 3 serious, 5 medium and 5 small findings, plus weak tests. All fixed |
