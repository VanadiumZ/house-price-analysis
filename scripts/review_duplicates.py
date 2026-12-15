"""Aggregate conflicting-ID diagnostics; never export raw review identifiers or text."""
import json
from pathlib import Path

import duckdb
import pandas as pd

from airbnbstudy.config import load_cities, source_path
from airbnbstudy.ingest import file_sha256

root = Path(__file__).resolve().parents[1]
cities = load_cities(root)
rows, sources = [], {}
for city in ['tokyo', 'london', 'sydney', 'bangkok']:
    path = source_path(root, city, 'reviews', cities)
    sources[city] = file_sha256(path)
    with duckdb.connect() as connection:
        connection.execute("SET memory_limit='1GB'")
        connection.execute('SET threads=1')
        connection.execute('SET preserve_insertion_order=false')
        result = connection.execute('''WITH fingerprints AS (
            SELECT id, listing_id, md5(to_json(struct_pack(listing_id:=listing_id, date:=date,
                reviewer_id:=reviewer_id, reviewer_name:=reviewer_name, comments:=comments))) payload
            FROM read_csv(?, all_varchar=true)),
          ids AS (SELECT id, count(*) n, min(listing_id) min_listing, max(listing_id) max_listing,
                         min(payload) min_payload, max(payload) max_payload
                  FROM fingerprints GROUP BY id HAVING count(*)>1)
          SELECT count(*) duplicate_ids, sum(n) duplicate_rows, max(n) max_multiplicity,
                 count(*) FILTER (WHERE min_payload=max_payload) identical_payload_ids,
                 sum(n) FILTER (WHERE min_payload=max_payload) identical_payload_rows,
                 count(*) FILTER (WHERE min_payload<>max_payload) conflicting_payload_ids,
                 count(*) FILTER (WHERE min_listing<>max_listing) cross_listing_ids
          FROM ids''', [str(path)]).df().fillna(0).assign(city=city)
        rows.append(result)
result = pd.concat(rows, ignore_index=True)
path = root / 'reports/supplement/review_duplicate_diagnostics.csv'
result.to_csv(path, index=False)
(root / 'reports/supplement/review_duplicate_manifest.json').write_text(json.dumps(dict(
    source_reviews_sha256=sources, script_sha256=file_sha256(Path(__file__)),
    output_sha256=file_sha256(path), identical_definition='same MD5 of all non-ID source fields'), indent=2) + '\n')
print(result.to_string(index=False))
