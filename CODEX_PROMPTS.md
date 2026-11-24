# Copy-ready Codex prompts / 分阶段执行命令

**Always run Codex from this repository root.** Read `AGENTS.md`, `RESEARCH_PLAN.md`, `CODEX_TASKS.md`, `config/analysis.yml` first. For each phase, require actual code + synthetic tests + concise execution report. Never claim completion on placeholder code.

## Task A — bootstrap and source audit

```text
Please read AGENTS.md, RESEARCH_PLAN.md, CODEX_TASKS.md, config/cities.yml and config/analysis.yml. Finish P0-05..P0-07 and P1-01..P1-06 in sequence, beginning with a dry-run of the provided CLI and current tests. Generate a real uv.lock. The project has no genuine data yet; only acquire from verified official Inside Airbnb URLs with explicit permission. First download 2026-09 London listings and audit it, then Sydney/Bangkok/Tokyo listings and determine which cities have acceptable S/P overlap and data coverage. Do not automatically download all reviews. Save real SHA256, source manifest, quality report, sample flow, field coverage and a documented city-selection decision. Stop if an access/quality gate fails; report the obstruction and safe fallback. No regressions or fake numbers during this stage.
```

## Task B — clean data and E1/E2

```text
Complete Phase 2 only, using the audited city snapshots selected in docs/city_selection.md. Write modular DuckDB/Parquet cleaning and sample code; define host_scale exactly S=1,M=2..4,P>=5; main sample Entire home/apt and minimum_nights<=3. Create listing-unique master table with stable source provenance; only join reviews after listing-level aggregation. Create reproducible E1 market-share and E2 balance tables/plots. Prove row counts do not inflate; report SMD and observable missingness. Add synthetic tests that intentionally introduce malformed IDs, prices and duplicate joins. Run tests and record results.
```

## Task C — price and ratings regressions

```text
Complete Phase 3 E3-E5 only after E0/E2 gates. Implement city-wise U/L/X regression specifications with host-level clustered standard errors, correct currency treatment, sample counts, subgroup missingness, score dimension families and BH FDR. Use log advertised local nightly price; show exp(beta)-1 and transformed 95% CI. Estimate low-score thresholds at 4.5/4.7/4.8 with meaningful marginal probability differences. Never imply causality or true booking risk. Produce machine-readable model outputs, figures and reproducibility manifest. If a model fails convergence or has too few clusters, write explicit failure status.
```

## Task D — matching and sensitivity

```text
Complete Phase 4: S versus P only; exact neighbourhood/property strata, stable physical-property covariates, overlap weights or nearest-neighbour matching. Report pre/post SMD, propensity overlap, effective sample sizes, rejected strata and population change. Rerun the core price/rating/tail estimands with cluster-aware uncertainty; distinguish matched-population results from full-sample regression. Write tests for no-overlap/positivity failures and do not tune matches for significance.
```

## Task E — human-evaluated NLP

```text
Complete Phase 5: start with London/Sydney English reviews in last 365 days relative to each city snapshot. Define negative aspects and positive personalization with negation-aware gold labels. Require stratified manual annotations and a double-labeled subset. Validate a low-cost baseline by host-disjoint folds, report all per-theme precision/recall/F1 and class counts; only deploy labels that meet defensible validation. Aggregate per-listing denominators, control selective review participation and avoid publishing original identifiable reviews. Do not claim individual review star ratings exist.
```

## Task F — cross-city, ML and final reports

```text
Complete remaining Phase 6 and Phase 7 using only approved cities and fully audited outputs. Benchmark M0/M1/M2 with host-disjoint folds, define M2 as same-time descriptive when it uses contemporary reviews. Plot cross-city fixed-spec effects without pooling nominal local currencies. Then produce independent Member A/Member B reports with a shared evidence appendix, reproducibility scripts, honest limitations and signed-off data decisions. Every figure and substantive sentence must trace to a real table/run_id/source hash.
```
