Robustness, data as of 2026-12-20, model gpt-5.4-mini. Original phrasing graded in results_2026-12-22_after-fix.json.

**Consistent: 5 of 10 questions** (all five phrasings right). Phrasings right: 32 of 40 variants.

| Question | Metric | Original | Casual | Typos | Spanish | Indirect | Consistent |
|---|---|---|---|---|---|---|---|
| q01 | spend | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| q03 | contract_status | ✓ | ✗ | ✓ | ✓ | ✓ | ✗ |
| q06 | hard_savings | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| q08 | vendor_count | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ |
| q10 | on_time | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| q12 | quality_drift | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ |
| q14 | maverick_spend | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| q20 | safety_stock | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| q26 | production_order_risk | not asked | ✓ | not asked | ✓ | ✓ | ✗ |
| q28 | duplicate_vendor | ✗ | ✗ | not asked | not asked | not asked | ✗ |

Variants not right:

- q03-casual (answer): are any of our 10 biggest suppliers running without a contract or info record?
- q08-indirect (answer): Is our fastener buying spread across too many suppliers? How many are there?
- q12-indirect (answer): Should I be worried about incoming parts from any supplier right now? Whose defects are out of control?
- q26-typos (not asked): which producton orders starting in the next 30 days are at risk, and what are all the reasns for each one?
- q28-casual (answer): is any supplier in the vendor master twice?
- q28-typos (not asked): do we have any duplcate supliers in the vendor mastr?
- q28-spanish (not asked): ¿Tenemos proveedores duplicados en el maestro de proveedores?
- q28-indirect (not asked): Could our spend rankings be off because the same supplier was set up more than once in the vendor master?
