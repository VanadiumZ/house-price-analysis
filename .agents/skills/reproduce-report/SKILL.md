---
name: reproduce-report
description: Use when regenerating research figures, coefficient tables, city comparisons, methods text and two debaters' reports from executed Airbnb analysis outputs.
---

# Reproducible report production

1. Read `RESEARCH_PLAN.md` §8 and `docs/limitations.md`; identify the precise audited data and estimator behind every claim.
2. Generate every figure/table programmatically from saved model outputs, not copied values. Never use illustrative fake significance or fabricated sample counts.
3. Label city, snapshot, S/M/P rule, price currency, N, host-cluster N, confidence interval and Inside Airbnb attribution.
4. Produce shared evidence before members A and B independently interpret it; both use same sample and controls.
5. Verify plots versus tables, counts versus quality report, links versus source manifest and `run_id` consistency.
6. Check privacy and licensing: no raw comments, host names or raw data in Git; publish aggregate results with appropriate dataset citation.
7. State remaining limitations and failed estimators without hiding them.
