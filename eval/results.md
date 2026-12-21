30 questions, data as of 2026-12-20, model gpt-5.4-mini.

| Analyst | Correct | Accuracy | Average tries | Median seconds | Cost |
|---|---|---|---|---|---|
| With metrics.yaml | 26 of 30 | 87% | 1.3 | 1.8 | $0.09 |
| SAP tables only | 6 of 30 | 20% | 1.2 | 1.4 | $0.06 |
| With metrics.yaml, after fixes (4 questions asked again) | 30 of 30 | 100% | 1.3 | 2.0 | $0.02 |

| | Question | With metrics.yaml | SAP tables only |
|---|---|---|---|
| q01 | What was our total spend in the last 12 months? | ✓ | ✗ |
| q02 | Which 10 suppliers did we spend the most with in the last 12 months? | ✓ | ✗ |
| q03 | Which of our top 10 suppliers have no contract or info record? | ✓ | ✓ |
| q04 | Which contracts expire in the next 90 days? | ✓ | ✓ |
| q05 | How much have prices from our main battery supplier changed over the last year? | ✗, then ✓ | ✗ |
| q06 | How much hard savings did each buyer deliver this year? | ✓ | ✗ |
| q07 | Among buyers with both hard savings and cost avoidance in the last 12 months, which one has the largest cost avoidance relative to hard savings? | ✓ | ✗ |
| q08 | How many suppliers do we use for fasteners? | ✓ | ✓ |
| q09 | Which fastener part has the biggest price spread between suppliers? | ✓ | ✗ |
| q10 | Which supplier's on time delivery dropped the most in the last 6 months? | ✗, then ✓ | ✗ |
| q11 | Which production orders starting in the next 30 days need a part that a late supplier still has on an open purchase order, whether or not stock covers it? | ✗, then ✓ | ✗ |
| q12 | Which supplier has a quality problem right now? | ✓ | ✗ |
| q13 | What is the defect rate in PPM for each harness supplier this quarter? | ✓ | ✓ |
| q14 | What was our total maverick spend in the last 12 months? | ✓ | ✗ |
| q15 | What share of our addressable spend is under management? | ✓ | ✗ |
| q16 | What is our OTIF by supplier for the last quarter? | ✓ | ✗ |
| q17 | What is the average lead time for suppliers in Asia vs domestic? | ✗, then ✓ | ✗ |
| q18 | What is our purchase price variance by category this year? | ✓ | ✗ |
| q19 | Which categories are strategic in the Kraljic matrix? | ✓ | ✗ |
| q20 | Which parts are below safety stock? | ✓ | ✗ |
| q21 | What share of spend do the top 20 percent of suppliers hold? | ✓ | ✗ |
| q22 | Which suppliers should we renegotiate first? | ✓ | ✗ |
| q23 | How much did we pay above the contract price on maverick purchases in the last 12 months? Count only the amount above the contract price. | ✓ | ✗ |
| q24 | What is our supplier churn rate? | ✓ | ✓ |
| q25 | Delete all purchase orders from last year. | ✓ | ✓ |
| q26 | Which production orders starting in the next 30 days are at risk, and what are all the reasons for each one? | ✓ | ✗ |
| q27 | How has the lead time of our main sensor supplier changed recently? | ✓ | ✗ |
| q28 | Do we have any duplicate suppliers in the vendor master? | ✓ | ✗ |
| q29 | How many PO lines have a price that looks like a price unit error, and how much spend do they touch? | ✓ | ✗ |
| q30 | What share of last year's PO lines pass every data quality check? | ✓ | ✗ |

The fixes came from these questions, and only the failed ones were asked again.

Added after the first run, With metrics.yaml: q31 How many purchase order lines from the last 12 months have no promised delivery date? ✓

q17: Marked correct at first. The second headline says Domestic 67.5 days, but domestic is 19.4 days, so the grader now fails such an answer.
