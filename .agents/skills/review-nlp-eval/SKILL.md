---
name: review-nlp-eval
description: Use for guest-review language detection, stratified annotation, sentiment/aspect models, topic measurement, evaluation and publication of Airbnb review summaries.
---

# Guest review NLP evaluation

1. Keep review `id` and text private/untracked; use date window `(snapshot - 365 days, snapshot]`; do not invent per-review stars.
2. Report language composition by city and host group before filtering. English-first analysis is conditional on English reviewers.
3. Create annotation guide for multi-label positive/negative service themes; include explicit negation examples (`not dirty`, `no problem with check-in`).
4. Select S/P balanced samples across host/listing groups and score ranges; double-code a portion, reconcile disagreements and store anonymized label summary.
5. Split model train/test by `city:host_id`, not by review row. Compare a simple explainable baseline before requiring Transformer inference.
6. Report per-label positive count, precision, recall, F1, validation split, model version and confidence threshold; downgrade findings for unreliable labels.
7. Aggregate reviews to listing-level fractions; never compare raw comment counts as guest incidence. Avoid public PII or raw identifiable example comments.
