Robustness, data as of 2026-12-20, model gpt-5.4-mini. Original phrasing graded in results_2026-12-22.json.

**Consistent: 4 of 10 questions** (all five phrasings right). Phrasings right: 34 of 40 variants.

| Question | Metric | Original | Casual | Typos | Spanish | Indirect | Consistent |
|---|---|---|---|---|---|---|---|
| q01 | spend | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ |
| q03 | contract_status | ✓ | ✗ | ✓ | ✓ | ✓ | ✗ |
| q06 | hard_savings | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ |
| q08 | vendor_count | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ |
| q10 | on_time | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| q12 | quality_drift | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ |
| q14 | maverick_spend | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| q20 | safety_stock | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| q26 | production_order_risk | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| q28 | duplicate_vendor | ✓ | ✓ | ✓ | ✗ | ✓ | ✗ |

Variants not right:

- q01-indirect (answer): If finance asks how much went out the door to suppliers over the last 12 months, what number do I give them?
- q03-casual (answer): are any of our 10 biggest suppliers running without a contract or info record?
- q06-indirect (clarify): For the buyers' year end reviews, I need the real price reductions each buyer got this year, not the increases they avoided.
- q08-indirect (answer): Is our fastener buying spread across too many suppliers? How many are there?
- q12-indirect (answer): Should I be worried about incoming parts from any supplier right now? Whose defects are out of control?
- q28-spanish (answer): ¿Tenemos proveedores duplicados en el maestro de proveedores?
