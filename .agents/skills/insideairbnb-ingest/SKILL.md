---
name: insideairbnb-ingest
description: Use when adding, retrieving, inspecting or registering official Inside Airbnb snapshots; protects one-time downloads, immutable raw files, exact snapshot dates and source attribution.
---

# Official Inside Airbnb ingest workflow

1. Read `config/cities.yml`, `docs/source_register.md`, and `AGENTS.md`. Verify official download link and target date; never extrapolate URLs.
2. Run `airbnbstudy doctor` first; see if file already exists. Do not re-download a present raw file and do not scrape Airbnb pages.
3. Require explicit authorization and `airbnbstudy download --city ... --kind ... --confirm`. If download fails or source returns HTML/403, record error without trying a bypass.
4. Verify gzip signature, size, source URL and SHA256; write file into `data/raw/<city>/<snapshot_date>/`. Preserve original compressed bytes.
5. Run `airbnbstudy audit --city ...`; inspect observed schema, missing rates and join IDs. Do not substitute old-city or old-year stats.
6. Update `docs/source_register.md` with dates and hashes. Cite the Inside Airbnb source and CC BY 4.0.
