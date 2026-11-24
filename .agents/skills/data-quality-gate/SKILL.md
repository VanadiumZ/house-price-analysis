---
name: data-quality-gate
description: Use when changing data cleaning, joins, field definitions, city inclusion or analysis samples; enforce keys, field missingness, sample-flow reporting and reproducible data contracts.
---

# Data quality gate

1. Identify input source and snapshot hash. State table granularity and expected keys before implementation.
2. Validate `(city,snapshot_date,listing_id)` unique for listing tables; use `city:host_id` for host clusters.
3. Test parse/missing outcomes and ensure unknown portfolio sizes remain unknown; never map unknown to S.
4. Aggregate comments/calendar to listing before joins. Assert no merge fanout and unchanged listing row counts.
5. Emit schema presence, type, missingness, source and observed N by city × host_scale; track each filter of main sample.
6. Include synthetic tests for malformed prices, duplications, empty files, non-UTF8 and missing columns where relevant.
7. Fail closed on broken critical constraints; use `docs/decisions.md` for deliberate policy changes.
