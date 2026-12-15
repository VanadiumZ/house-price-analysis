"""Two-stage sampled cross-city text audit and blinded human packets (D022)."""
import argparse
import json
import secrets
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests

from .artifacts import run_output, write_csv, write_json
from .config import load_analysis, load_cities, source_path
from .econometrics import fit, result_row
from .ingest import file_sha256
from .nlp import PATTERNS, review_batches, rule_label
from .nlp import language as detect_language
from .pipeline import _inventory, _scan_privacy
from .sample import main_sample
from .supplement import BASE
from .transform import silver_reviews


def execute(root, city):
    config, cities = load_analysis(root), load_cities(root)
    source = source_path(root, city, 'reviews', cities)
    if not source.is_file():
        raise FileNotFoundError(source)
    output = root / 'reports/supplement/text' / city
    private = root / 'data/processed/supplement_text' / city
    if output.exists():
        raise ValueError('Published text result exists; choose a new version')
    private.mkdir(parents=True, exist_ok=True)
    silver = private / 'silver_reviews.parquet'
    if not silver.exists():
        temp = silver.with_suffix('.part')
        silver_reviews(source, temp, city, cities[city]['snapshot_date'], 365)
        temp.rename(silver)
    listings = pd.read_parquet(root / 'data/processed' / BASE / city / 'gold_listings_master.parquet')
    main = main_sample(listings, config)
    main = main.loc[main.host_scale.isin(['S', 'P']) & main.host_id.notna()]
    with duckdb.connect() as connection:
        recent = connection.execute('SELECT listing_id, count(*) AS n_recent FROM read_parquet(?) WHERE recent AND comments IS NOT NULL GROUP BY listing_id', [str(silver)]).df()
    eligible = main.merge(recent, on='listing_id', validate='one_to_one')
    sampled = eligible.groupby('host_scale', group_keys=False).apply(
        lambda arm: arm.sort_values('listing_id').sample(n=min(600, len(arm)), random_state=config['random_seed']), include_groups=True)
    sampled = sampled.reset_index(drop=True)
    secret_path = private / 'hmac_secret'
    if not secret_path.exists():
        secret_path.write_bytes(secrets.token_bytes(32))
        secret_path.chmod(0o600)
    secret = secret_path.read_bytes()
    cache = private / 'sampled_reviews_private.parquet'
    if cache.exists():
        texts = pd.read_parquet(cache)
    else:
        batches = list(review_batches(silver, sampled, secret, config, detect_language=False))
        all_texts = pd.concat(batches, ignore_index=True)
        cleaned_counts = all_texts.groupby('listing_id').size()
        texts = all_texts.sort_values('review_key').groupby('listing_id', sort=False).head(20).copy()
        texts['cleaned_listing_N'] = texts.listing_id.map(cleaned_counts)
        texts['sampled_listing_N'] = texts.groupby('listing_id').review_key.transform('size')
        texts['language'] = [detect_language(text, config['random_seed']) for text in texts.text]
        texts.to_parquet(cache, index=False)
    for label in PATTERNS:
        texts[label] = [rule_label(text, label) for text in texts.text]
    population_counts = eligible.groupby('host_scale').size()
    sampled_counts = sampled.groupby('host_scale').size()
    texts['sampling_weight'] = (texts.host_scale.map(population_counts) / texts.host_scale.map(sampled_counts)
                               * texts.cleaned_listing_N / texts.sampled_listing_N)
    language_table = texts.groupby(['host_scale', 'language']).agg(
        sampled_reviews=('review_key', 'size'), estimated_reviews=('sampling_weight', 'sum')).reset_index()
    language_table['estimated_share'] = language_table.estimated_reviews / language_table.groupby('host_scale').estimated_reviews.transform('sum')
    english = texts.loc[texts.language.eq('en')]
    aggregates = english.groupby('listing_id').agg(
        N_english=('review_key', 'size'), mean_length=('length', 'mean'), mean_age_days=('age_days', 'mean'),
        **{label: (label, 'mean') for label in PATTERNS}).reset_index()
    joined = sampled.merge(aggregates, on='listing_id', how='left', validate='one_to_one')
    assert len(joined) == len(sampled)
    rows = []
    for minimum in [1, 5]:
        frame = joined.loc[joined.N_english.ge(minimum)].dropna(subset=['host_id', 'accommodates', 'neighbourhood_cleansed', 'property_group'])
        for label in PATTERNS:
            row = result_row(frame, 'P9-text', label, 'raw', None, 0, 'X', len(sampled))
            row.update(city=city, minimum_sampled_english=minimum, N_reviews=int(frame.N_english.sum()),
                       measurement_status='exploratory; no independent local human validation')
            try:
                row.update(fit(frame.assign(y=frame[label]), 'X', config), status='ok')
                for name in ['coef_P', 'ci_low', 'ci_high']:
                    row['display_' + name] = 100 * row[name]
            except (ValueError, np.linalg.LinAlgError) as error:
                row.update(status='failed', error=str(error))
            rows.append(row)
    # Human packet is private, blinded, host-disjoint from every previous annotation sheet.
    used = set()
    for index in (root / 'data/interim').rglob('annotation_index_private.csv'):
        used.update(pd.read_csv(index, dtype=str, usecols=['host_id']).host_id)
    candidates = texts.loc[~texts.host_id.astype(str).isin(used)].sort_values('review_key').drop_duplicates('host_id')
    candidates = candidates.assign(language_arm=np.where(candidates.language.eq('en'), 'English', 'other'))
    packet = candidates.groupby(['host_scale', 'language_arm'], group_keys=False).head(50)
    for coder in ['a', 'b']:
        blank = packet[['review_key', 'text', 'language']].copy()
        for label in PATTERNS:
            blank[label] = pd.NA
        blank.to_csv(private / f'human_coder_{coder}_private.csv', index=False)
    packet[['review_key', 'host_id', 'listing_id', 'host_scale', 'language_arm']].to_csv(private / 'human_packet_index_private.csv', index=False)
    design = dict(city=city, snapshot=cities[city]['snapshot_date'],
                  eligible_listings_by_arm=population_counts.to_dict(), sampled_listings_by_arm=sampled_counts.to_dict(),
                  sampled_comments=len(texts), sampled_english_comments=len(english),
                  human_packet_N=len(packet), human_packet_hosts=packet.host_id.nunique(),
                  previously_annotated_hosts_excluded=len(used), annotation_status='awaiting independent humans',
                  sampling='S/P-stratified SRS of <=600 listings; <=20 cleaned comments per listing',
                  language_estimand='HT-weighted eligible main-sample recent comments; estimated not census')
    with run_output(output) as stage:
        write_csv(stage / 'language_estimates.csv', language_table)
        write_csv(stage / 'topic_differences.csv', pd.DataFrame(rows))
        write_json(stage / 'sampling_design.json', design)
        _scan_privacy(stage)
        write_json(stage / 'run_manifest.json', dict(
            source_reviews_sha256=file_sha256(source), source_listings_sha256=file_sha256(source_path(root, city, 'listings', cities)),
            module_sha256=file_sha256(Path(__file__)), config_sha256=file_sha256(root / 'config/analysis.yml'),
            private_sample_sha256=file_sha256(cache), secret_sha256=file_sha256(secret_path),
            language_implementation='langdetect; fixed seed', artifacts=_inventory(stage)))
    print(json.dumps(design, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--city', choices=['london', 'sydney', 'bangkok', 'tokyo'])
    parser.add_argument('--combine', action='store_true')
    args = parser.parse_args()
    root = Path.cwd()
    if args.combine:
        frames = [pd.read_csv(root / 'reports/supplement/text' / c / 'topic_differences.csv') for c in ['london', 'sydney', 'bangkok', 'tokyo']]
        results = pd.concat(frames, ignore_index=True)
        results['exploratory_q'] = multipletests(results.p_value.fillna(1), method='fdr_bh')[1]
        write_csv(root / 'reports/supplement/text/all_topic_differences.csv', results)
    elif args.city:
        execute(root, args.city)
    else:
        parser.error('--city or --combine required')


if __name__ == '__main__':
    main()
