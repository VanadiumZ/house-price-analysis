# CODEX_TASKS.md — incremental execution backlog

The four registered listings snapshots passed E0 and were analyzed. See the Chinese execution record and release audit for the observed evidence. The four-city cache replay verified 149 artifact hashes. The user-authorized AI-assisted E6 path completed P5-03–06 and passed a separate audit. A human reference set remains a separate validation option. P0-07 still awaits a GitHub remote.

## Phase 0 — project bootstrap, high priority

- [x] P0-01 Create package, minimal CLI, manifest, strict `AGENTS.md`, research protocol and task backlog.
- [x] P0-02 Implement host-scale and local-currency price parsing with synthetic tests.
- [x] P0-03 Implement opt-in downloader that skips existing files, computes SHA, records provenance.
- [x] P0-04 Implement local-file E0 basic audit + quality CSV / summary JSON, no fake rows.
- [x] P0-05 Install deps with `uv sync --extra dev`, generate authentic `uv.lock`, run tests and `ruff` locally; repair dependency issues.
- [x] P0-06 Add smoke fixtures with two cities and intentional malformed rows, including an integration test for audit CLI.
- [ ] P0-07 Confirm CI passes on GitHub (CI uses synthetic data only).

## Phase 1 — E0 data acquisition and audit [BLOCKS ALL LATER PHASES]

- [x] P1-01 Acquire London detailed listings once from manifest (user authorized network); record hash and decoded column inventory.
- [x] P1-02 Repeat listings audit for Sydney, Bangkok, Tokyo. Do not download all four reviews corpora until needed.
- [x] P1-03 Extend `audit.py` to export city × field existence/missing/error matrix and cohort flow at every main filter.
- [x] P1-04 Compute group-specific price/rating availability and unique host counts under main sample; comparison overlap by neighbourhood and product type.
- [x] P1-05 Optionally obtain `reviews.csv.gz` of selected cities and audit 365-day valid comments by language and group.
- [x] P1-06 Create `docs/city_selection.md` including accept/reject rule, backup city, real N, snapshots and file hashes. Freeze primary/secondary city selection; no hidden changes.

## Phase 2 — clean tables, host labels and E1/E2

- [x] P2-01 Implement `silver_listings` and `silver_reviews` in DuckDB/Parquet; preserve raw columns and missingness.
- [x] P2-02 Implement explicit `sample.py`: full, entire-home/3-night, price valid, each rating valid, text recent; log filters.
- [x] P2-03 Aggregate recent reviews per listing and `merge(validate='one_to_one')` to listings; tests must catch fanout.
- [x] P2-04 Build host-level unique counts and listing-level share plots; verify three shares sum to known-group total.
- [x] P2-05 Create E2 balance table: continuous SMD and categorical imbalance; pre-match plots.
- [x] P2-06 Document E0→E2 decisions and data dictionary in `docs/codebook.md`.

## Phase 3 — main econometrics E3–E5

- [x] P3-01 Implement reusable regression spec generator (U/L/X/O) with host-cluster SE and confidence intervals.
- [x] P3-02 E3: `log(price_local)` regression, city-by-city, exp(β)-1, raw/adjusted vs cut/winsorized price.
- [x] P3-03 E4: overall and detailed rating models with complete N/coverage, FDR adjustment on pre-declared core family.
- [x] P3-04 E5: 4.5/4.7/4.8 low-score models, marginal probability effects, diagnostic if separation occurs.
- [x] P3-05 Produce real machine-readable coefficient tables plus A/B report tables; block with errors if no data.

## Phase 4 — matching E8 [needed for MVP]

- [x] P4-01 S/P-only exact strata (city × neighbourhood × room_type); only stable physical covariates in propensity.
- [x] P4-02 Overlap weighting and optional within-stratum nearest-neighbour; output propensity histograms, weights, ESS.
- [x] P4-03 Compute pre/post SMD, observe attrition, run cluster-aware uncertainty as feasible.
- [x] P4-04 Re-estimate E3/E4/E5, clearly label change to overlap population; archive failed matching attempts.

## Phase 5 — NLP E6 [recommended]

Execution used independent blinded AI coding and adjudication under D013. Results are exploratory and preserve the original human-reference option.

- [x] P5-01 Language detection plus recent-review cleaning, privacy-preserving review identifiers.
- [x] P5-02 Write `docs/nlp_label_guide.md` with positive/negative multi-label themes, denial/negation examples.
- [x] P5-03 Sample S/P-balanced annotated items; double-code subset, reconcile, report label distribution and agreement.
- [x] P5-04 Establish English rule/VADER and TF-IDF + classifier baseline; strict host-disjoint validation.
- [x] P5-05 Report per-label precision/recall/F1; only deploy validated classifiers; aggregate topics to listing level.
- [x] P5-06 Estimate adjusted complaint-topic differences and illustrate without disclosing identifiable raw quotations.

## Phase 6 — cross city E10, ML E9 and conditional choice E7

- [x] P6-01 Cross-city fixed-spec coefficient table/forest plot, minimum two approved markets.
- [x] P6-02 M0/M1/M2 prediction, GroupKFold by host, same folds and label availability, leakage tests.
- [x] P6-03 Analyze city transfer; distinguish descriptive M2 (contemporaneous feedback) from true forecast.
- [x] P6-04 Optional local Pareto choices + sensitivity across declared traveller weights.

## Phase 7 — final reports / release

- [x] P7-01 Member A: price/value/communication/personalization; rebuttal and limitations.
- [x] P7-02 Member B: cleanliness/check-in/accuracy/risk/standardization; rebuttal and limitations.
- [x] P7-03 Shared findings: E0 E1 E2 E8 E10, market comparisons, table/figure provenance.
- [x] P7-04 QA: run end-to-end from existing cached raw files; compare artifact counts; privacy/licensing scan.
- [x] P7-05 Version all final sample identifiers and tables, real dependency lockfile, scientific decision log, reproducibility commands.

## REQUIRED task completion response from Codex

> Task ID; change summary; files changed; CLI executed and exit statuses; pytest/ruff status; actual data sources and hashes; real output paths and sample N (if data exists); assumptions/bugs/blockers; the next unlocked task. Do not mark a task complete because code exists if it has not been tested.

## Phase 8 — rigorous workflow review (2026-11-24)

- [x] P8-01 Reverify raw hashes, replay the baseline, and independently rebuild listing cleaning.
- [x] P8-02 Run declared host-weight, dominant-host and joint-observation sensitivity models with full denominators.
- [x] P8-03 Audit group-specific text validation uncertainty and explicitly downgrade reused AI-reference holdout evidence.
- [x] P8-04 Produce a reproducible consolidated Chinese report and symmetric A/B evidence briefs with remaining blockers.

## Phase 9 — fill gaps and regional case studies (2026-11-25)

- [x] P9-01 Acquire and audit missing official reviews; inventory available temporal snapshots.
- [x] P9-02 Refit propensity within host-cluster bootstrap; evaluate omitted-confounder sensitivity.
- [x] P9-03 Cross-city text coverage and exploratory measurement; prepare genuinely new host-disjoint human-validation packets.
- [x] P9-04 Verify local policy and academic sources; compute regional case comparisons under a frozen rule; execute E11 availability sensitivity.
- [x] P9-05 Final end-to-end replay, reports, reproducibility and explicit external blockers.

P9 completion means the declared computations and documentation are executed. Independent human annotation, future-snapshot labels and remote CI remain external conditions, explicitly uncompleted in the final report.
