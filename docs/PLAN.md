# Build plan: phases B to G

Read with docs/SPEC.md (behavior), data/metrics.yaml (definitions) and docs/UI.md (looks and interaction). Progress lives in docs/PROGRESS.md, choices in docs/DECISIONS.md.

## Structure

| Path | Job |
|---|---|
| app.py | Page setup, data check, st.navigation |
| views/*.py | One file per page: layout only |
| ui/data.py | Shared connection, st.cache_data wrapper, version key so new data clears the cache |
| ui/queries.py | Page data functions: plain functions of (connection, filters), no Streamlit, so tests can call them |
| ui/filters.py | Filter bar, saved views, URL binding |
| ui/parts.py | Title row, KPI row, tables, chips, totals, CSV, "How this was calculated" |
| ui/charts.py | Plotly figures in one style |
| ui/drawers.py | The right side drawer: order, supplier, flagged record |
| engine/ | Every number. Results carry the SQL that produced them |
| ai/ | llm.py, guard.py, agent.py, brief.py |
| eval/ | questions.yaml, fill_expected.py, run.py |

## Phases

- B. Pages: engine support (filters, SQL on results, on time trend) -> shared UI -> Data health -> Supply risk -> Spend and savings -> smoke tests -> screenshots -> review
- C. Analyst: guard -> llm -> agent with a fake LLM -> page -> at most 5 real calls
- D. Eval: fill_expected -> run (fake by default, --live for real)
- E. Scores: negotiation_priority, kraljic_quadrant -> Suppliers page
- F. Brief: facts -> prompt -> grounding check -> button in the supplier drawer
- G. README draft

A step is done when `bash scripts/check.sh` passes. After each phase: record key numbers, reviewer subagent, fix what matters, push.
