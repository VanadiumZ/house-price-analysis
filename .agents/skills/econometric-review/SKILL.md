---
name: econometric-review
description: Use before implementing or changing OLS, GLM, propensity weighting, matching, uncertainty, multiple testing or cross-city comparison in the Airbnb host-comparison project.
---

# Econometric review checklist

1. State estimand, unit, treatment/comparator, target population, outcome, confounders and sample filter explicitly.
2. Use S=1 as reference and P>=5 treatment; preserve M=2..4 in OLS but remove M in S/P-only matching.
3. Document physical-property pre-treatment proxies; never slip outcomes/possible mediators (`superhost`, response rate, score, review sentiment) into baseline controls.
4. Show raw, neighbourhood/product-adjusted, physical-feature-adjusted and overlap-population results.
5. Cluster SE by host; report listing N, host-cluster N, estimate, 95% CI, outlier and missingness policy.
6. For overlap weights, report propensity ranges, group ESS, strata attrition, postbalance SMD, bootstrap variance assumptions and population change.
7. Apply BH FDR to preregistered main score family; separate exploratory outcomes. For log-price convert percent as `100*(exp(beta)-1)`; no raw-currency cross-city pooling.
8. Review nulls and reverse signs without tuning thresholds to significance. Never call observational associations 'effects caused by host size'.
