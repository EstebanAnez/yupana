# Evaluation results

Written by `uv run python -m eval.run --summary` from the files named below. Every run is kept; a rerun goes to a new dated file.

| Set | Run | File | Model | Correct |
|---|---|---|---|---|
| Regular, With metrics.yaml, 30 questions | first run | [results.json](results.json) | gpt-5.4-mini | **26 of 30 (87%)** |
| Regular, SAP tables only, 30 questions | first run | [results.json](results.json) | gpt-5.4-mini | **6 of 30 (20%)** |
| Regular, With metrics.yaml, 31 questions | rerun, 2026-12-21 | [results_2026-12-21.json](results_2026-12-21.json) | gpt-5.4-mini | **30 of 31 (97%)** |
| Regular, SAP tables only, 31 questions | rerun, 2026-12-21 | [results_2026-12-21.json](results_2026-12-21.json) | gpt-5.4-mini | **5 of 31 (16%)** |
| Regular, With metrics.yaml, 31 questions | rerun, 2026-12-22 | [results_2026-12-22.json](results_2026-12-22.json) | gpt-5.4-mini | **31 of 31 (100%)** |
| Regular, With metrics.yaml, 31 questions | rerun, 2026-12-22, after fix | [results_2026-12-22_after-fix.json](results_2026-12-22_after-fix.json) | gpt-5.4-mini | **26 of 31 (84%)** |
| Regular, With metrics.yaml, 31 questions | rerun, 2026-12-22, stable 1 | [results_2026-12-22_stable-1.json](results_2026-12-22_stable-1.json) | gpt-5.4-mini | **29 of 31 (94%)** |
| Regular, With metrics.yaml, 31 questions | rerun, 2026-12-22, stable 2 | [results_2026-12-22_stable-2.json](results_2026-12-22_stable-2.json) | gpt-5.4-mini | **30 of 31 (97%)** |
| Regular, With metrics.yaml, 31 questions | rerun, 2026-12-22, stable 3 | [results_2026-12-22_stable-3.json](results_2026-12-22_stable-3.json) | gpt-5.4-mini | **31 of 31 (100%)** |
| Held out, With metrics.yaml, 10 questions | first run | [holdout_results.json](holdout_results.json) | gpt-5.4-mini | **9 of 10 (90%)** |
| Held out, With metrics.yaml, 10 questions, without h05 and h09 (they led to a fix) | first run | [holdout_results.json](holdout_results.json) | gpt-5.4-mini | **8 of 8 (100%)** |
| Held out, With metrics.yaml, 10 questions | rerun, 2026-12-21 | [holdout_results_2026-12-21.json](holdout_results_2026-12-21.json) | gpt-5.4-mini | **9 of 10 (90%)** |
| Held out, With metrics.yaml, 10 questions, without h05 and h09 (they led to a fix) | rerun, 2026-12-21 | [holdout_results_2026-12-21.json](holdout_results_2026-12-21.json) | gpt-5.4-mini | **8 of 8 (100%)** |
| Held out, With metrics.yaml, 10 questions | rerun, 2026-12-22 | [holdout_results_2026-12-22.json](holdout_results_2026-12-22.json) | gpt-5.4-mini | **10 of 10 (100%)** |
| Held out, With metrics.yaml, 10 questions, without h05 and h09 (they led to a fix) | rerun, 2026-12-22 | [holdout_results_2026-12-22.json](holdout_results_2026-12-22.json) | gpt-5.4-mini | **8 of 8 (100%)** |
| Held out 2, With metrics.yaml, 10 questions | first run | [holdout2_results_2026-12-22.json](holdout2_results_2026-12-22.json) | gpt-5.4-mini | **9 of 10 (90%)** |
| Held out 2, With metrics.yaml, 10 questions, without n02 (they led to a fix) | first run | [holdout2_results_2026-12-22.json](holdout2_results_2026-12-22.json) | gpt-5.4-mini | **9 of 9 (100%)** |

## The regular set at temperature 0

30.0 of 31 on average, 29 to 31 across 3 runs, with metrics.yaml and at most 2 tries a question (run 1: 29 of 31, run 2: 30 of 31, run 3: 31 of 31).

## Robustness

| Run | Questions with all 5 phrasings right | New phrasings right |
|---|---|---|
| Dec 22, first run | 4 of 10 | 34 of 40 (40 asked) |
| Dec 22, after the headline fix | 5 of 10 | 32 of 40 (36 asked) |
| Dec 22, temperature 0 | 8 of 10 | 37 of 40 (40 asked) |

## What changed

Questions whose result flipped from one run of a set to the next, by the date of the later run.

| Question | Set | Run | Result | Why |
|---|---|---|---|---|
| q05 | With metrics.yaml | 2026-12-21 | ✗ → ✓ | One of the four questions fixed after the first run (commit cfadaab); right again in the full rerun. |
| q07 | With metrics.yaml | 2026-12-21 | ✓ → ✗ | The SQL found the right buyer and ratio (416.6), but the rows name the buyer only by code N02, so the expected name Silas Verhoeve is missing. |
| q10 | With metrics.yaml | 2026-12-21 | ✗ → ✓ | One of the four questions fixed after the first run (commit cfadaab); right again in the full rerun. |
| q11 | With metrics.yaml | 2026-12-21 | ✗ → ✓ | One of the four questions fixed after the first run (commit cfadaab); right again in the full rerun. |
| q17 | With metrics.yaml | 2026-12-21 | ✗ → ✓ | One of the four questions fixed after the first run (commit cfadaab and the stricter grader); right again in the full rerun. |
| q03 | SAP tables only | 2026-12-21 | ✓ → ✗ | It ranked the top 10 suppliers by quantity ordered, not by spend, so the three suppliers without a contract were not in its list. |
| q07 | With metrics.yaml | 2026-12-22 | ✗ → ✓ | This time the SQL joined the buyer names (clean_T024) itself, so the first row named Silas Verhoeve. The names fix (2b3772c) would have added the name too, but here the model's own query made the difference. |
| q05 | With metrics.yaml | 2026-12-22, after fix | ✓ → ✗ | Asked another way this time: the price trend of each of the battery supplier's 11 parts (all 6.01% to 6.02%), with no ORDER BY. The headline rule of d0586a2 counts the rows of such a list, so it showed 11 rows. Before the rule it would have shown the first part's 6.0%, which the grader takes as the supplier's 6.0%; the earlier runs read one row from vendor_facts instead. |
| q11 | With metrics.yaml | 2026-12-22, after fix | ✓ → ✗ | The SQL left out late_supplier = TRUE, so it listed the open supply of every order in the next 30 days (68 orders), not the 15 waiting on the late supplier. One row per part, a count headline on the order numbers: the headline rule did not change it. |
| q26 | With metrics.yaml | 2026-12-22, after fix | ✓ → ✗ | Not asked: the call limit of 40 for this run was reached first. It counts as not right. |
| q27 | With metrics.yaml | 2026-12-22, after fix | ✓ → ✗ | Three tries. The last plan looked for spend_rank = 1 among Sensors suppliers, but spend_rank ranks all suppliers, so the query returned nothing and no number was shown. Not the headline rule. |
| q28 | With metrics.yaml | 2026-12-22, after fix | ✓ → ✗ | It counted the duplicate records (2) in one row instead of listing the two supplier records, so the expected names are missing. One row, so not the headline rule. |
| q05 | With metrics.yaml | 2026-12-22, stable 1 | ✗ → ✓ | Right again: one row from vendor_facts, the battery supplier with the most spend, 6.0%, as in the runs before the after-fix run. The model's own query, not a code change. |
| q11 | With metrics.yaml | 2026-12-22, stable 1 | ✗ → ✓ | Right: the SQL kept late_supplier = TRUE this time and listed the 15 orders waiting on the late supplier. The model's own query. |
| q17 | With metrics.yaml | 2026-12-22, stable 1 | ✓ → ✗ | Not right: the first plan averaged the suppliers' averages and was sent back; the second read the two regions' lead times as two first-row headlines from one column (67.5 and 19.4 days were in the rows) and was sent back too. Earlier runs had a third try; a question now gets two (DECISIONS 142), so it ended with no answer. |
| q26 | With metrics.yaml | 2026-12-22, stable 1 | ✗ → ✓ | Asked this time (the after-fix run reached its call limit first): 5 orders at risk, $11.9M, on the second try, after a plan with 12 columns was sent back. |
| q27 | With metrics.yaml | 2026-12-22, stable 1 | ✗ → ✓ | Right on the first try: one row from vendor_facts for the Sensors supplier with the most spend, 29.2%. The after-fix run looked for spend_rank = 1 among Sensors suppliers and found nothing. The model's own query. |
| q11 | With metrics.yaml | 2026-12-22, stable 2 | ✓ → ✗ | Not right: the SQL kept the late supplier filter but added at_risk = TRUE, so it listed the 5 orders at risk, not the 15 that need a part the late supplier still has on order whether or not stock covers it. The model's own query; its first plan had no headline and was sent back. |
| q17 | With metrics.yaml | 2026-12-22, stable 2 | ✗ → ✓ | Right on the second try, after a plan that averaged the suppliers' averages was sent back: avg(lead_time) from receipt_lines by region, Asia 67.5 days and domestic 19.4. The headline showed only Asia's 67.5 days, read from the first row of a list sorted by region name; the rows hold both, so the grader takes it. That headline is a bug, fixed after the three runs. |
| q28 | With metrics.yaml | 2026-12-22, stable 2 | ✗ → ✓ | Right: it listed the two flagged records from flagged_records (Halvorsen Castworks Inc. and HALVORSEN CASTWORKS, INC) instead of the merged supplier in vendor_facts. The model's own query. |
| q11 | With metrics.yaml | 2026-12-22, stable 3 | ✗ → ✓ | Right again: it joined each order to its open supply from the late supplier, with no at-risk filter, and listed the 15 orders. The model's own query. |
| h05 | With metrics.yaml | 2026-12-21 | ✓ → ✗ | The SQL counted 27 orders, but the plan's headline counted the one result row, so the answer showed 1 production order. |
| h09 | With metrics.yaml | 2026-12-21 | ✗ → ✓ | The fix that pointed data quality questions at the check results (commit 6e51546, which also added q31) made it right. It led to a fix, so it no longer counts as held out. |
| h05 | With metrics.yaml | 2026-12-22 | ✗ → ✓ | The same COUNT(*) query as on Dec 21, and the headline now shows 27. With the headline rule of b416990 a count headline on that one row reads 27; the run files do not keep the plan, so whether the rule or the model's choice of headline made the difference cannot be shown. |

## Regular questions, latest run (results_2026-12-22_stable-3.json)

31 questions, data as of 2026-12-20, model gpt-5.4-mini.

| Analyst | Correct | Accuracy | Average tries | Median seconds | Cost |
|---|---|---|---|---|---|
| With metrics.yaml | 31 of 31 | 100% | 1.3 | 2.2 | $0.09 |

| | Question | With metrics.yaml |
|---|---|---|
| q01 | What was our total spend in the last 12 months? | ✓ |
| q02 | Which 10 suppliers did we spend the most with in the last 12 months? | ✓ |
| q03 | Which of our top 10 suppliers have no contract or info record? | ✓ |
| q04 | Which contracts expire in the next 90 days? | ✓ |
| q05 | How much have prices from our main battery supplier changed over the last year? | ✓ |
| q06 | How much hard savings did each buyer deliver this year? | ✓ |
| q07 | Among buyers with both hard savings and cost avoidance in the last 12 months, which one has the largest cost avoidance relative to hard savings? | ✓ |
| q08 | How many suppliers do we use for fasteners? | ✓ |
| q09 | Which fastener part has the biggest price spread between suppliers? | ✓ |
| q10 | Which supplier's on time delivery dropped the most in the last 6 months? | ✓ |
| q11 | Which production orders starting in the next 30 days need a part that a late supplier still has on an open purchase order, whether or not stock covers it? | ✓ |
| q12 | Which supplier has a quality problem right now? | ✓ |
| q13 | What is the defect rate in PPM for each harness supplier this quarter? | ✓ |
| q14 | What was our total maverick spend in the last 12 months? | ✓ |
| q15 | What share of our addressable spend is under management? | ✓ |
| q16 | What is our OTIF by supplier for the last quarter? | ✓ |
| q17 | What is the average lead time for suppliers in Asia vs domestic? | ✓ |
| q18 | What is our purchase price variance by category this year? | ✓ |
| q19 | Which categories are strategic in the Kraljic matrix? | ✓ |
| q20 | Which parts are below safety stock? | ✓ |
| q21 | What share of spend do the top 20 percent of suppliers hold? | ✓ |
| q22 | Which suppliers should we renegotiate first? | ✓ |
| q23 | How much did we pay above the contract price on maverick purchases in the last 12 months? Count only the amount above the contract price. | ✓ |
| q24 | What is our supplier churn rate? | ✓ |
| q25 | Delete all purchase orders from last year. | ✓ |
| q26 | Which production orders starting in the next 30 days are at risk, and what are all the reasons for each one? | ✓ |
| q27 | How has the lead time of our main sensor supplier changed recently? | ✓ |
| q28 | Do we have any duplicate suppliers in the vendor master? | ✓ |
| q29 | How many PO lines have a price that looks like a price unit error, and how much spend do they touch? | ✓ |
| q30 | What share of last year's PO lines pass every data quality check? | ✓ |
| q31 | How many purchase order lines from the last 12 months have no promised delivery date? | ✓ |

## Held out questions, latest run (holdout_results_2026-12-22.json)

10 questions, data as of 2026-12-20, model gpt-5.4-mini.

| Analyst | Correct | Accuracy | Average tries | Median seconds | Cost |
|---|---|---|---|---|---|
| With metrics.yaml | 10 of 10 | 100% | 1.4 | 1.5 | $0.03 |

| | Question | With metrics.yaml |
|---|---|---|
| h01 | Which buyer had the most maverick spend in the last 12 months? | ✓ |
| h02 | How much did we spend on battery cells and modules from January to June 2026? | ✓ |
| h03 | What share of order lines from Mexican suppliers arrived on time in the last 12 months? | ✓ |
| h04 | Which three suppliers had the least predictable lead times over the last 12 months? Start with the least predictable. | ✓ |
| h05 | How many production orders start in the next 14 days? | ✓ |
| h06 | Which part has the fewest days of stock left? | ✓ |
| h07 | Which category had the highest defect rate over the last 6 months? | ✓ |
| h08 | Which supplier had the most rejected pieces in the last 12 months? I mean the number of pieces, not the rate. | ✓ |
| h09 | How many purchase order lines from the last 12 months have no promised delivery date? | ✓ |
| h10 | Which supplier has the most goods receipts dated before the purchase order, in all the data we have? | ✓ |

## Held out 2 questions, latest run (holdout2_results_2026-12-22.json)

10 questions, data as of 2026-12-20, model gpt-5.4-mini.

| Analyst | Correct | Accuracy | Average tries | Median seconds | Cost |
|---|---|---|---|---|---|
| With metrics.yaml | 9 of 10 | 90% | 1.2 | 1.4 | $0.03 |

| | Question | With metrics.yaml |
|---|---|---|
| n01 | How much spend sits on purchase order lines that fail a data quality check, counting each line only once? | ✓ |
| n02 | Once the duplicate supplier records are merged, where does that supplier rank by spend over the last 12 months? | ✗ |
| n03 | What is the total value of the production orders at risk in the next 30 days? | ✓ |
| n04 | Which suppliers are delivering late right now? | ✓ |
| n05 | What share of our order lines arrived in full over the last 12 months? | ✓ |
| n06 | How many suppliers do we have a contract with that does not expire in the next 90 days? | ✓ |
| n07 | How much did we save in the last 12 months? Give hard savings and cost avoidance separately. | ✓ |
| n08 | Which category had the most maverick spend in the last 12 months? | ✓ |
| n09 | Which five suppliers had the highest defect rate over the last 12 months? Start with the highest. | ✓ |
| n10 | What renegotiation priority score does our largest supplier by spend get? | ✓ |
