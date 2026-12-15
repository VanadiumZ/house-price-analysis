"""Declared post-hoc sensitivity experiments and regional case estimates (D021)."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests

from .artifacts import run_output, write_csv, write_json
from .config import load_analysis
from .descriptive import COVARIATES, balance
from .econometrics import adjusted_sample, design, fit, result_row
from .ingest import file_sha256
from .matching import overlap_weights
from .pipeline import _inventory, verify_run
from .rigorous import OUTCOMES
from .sample import common_strata, main_sample

BASE = '3f3dcf8ba3904f9be12d'


def resample_hosts(frame, rng):
    frame = frame.reset_index(drop=True)
    indices, copies = [], []
    for group, arm in frame.loc[frame.host_scale.isin(['S', 'P'])].groupby('host_scale'):
        groups = arm.groupby('host_id', sort=True).groups
        hosts = list(groups)
        for occurrence, host in enumerate(rng.choice(hosts, size=len(hosts), replace=True)):
            index = groups[host].to_numpy()
            indices.append(index)
            copies.extend([f'{group}:{occurrence}'] * len(index))
    sampled = frame.iloc[np.concatenate(indices)].reset_index(drop=True).copy()
    sampled['host_id'] = copies
    sampled['listing_id'] = sampled.listing_id.astype(str) + ':' + sampled.host_id
    return sampled


def overlap_contrasts(frame, match, config):
    rows = []
    balance_cache = {}
    for outcome in OUTCOMES:
        selected = adjusted_sample(frame, outcome, 'raw', None, 0, 'O')
        selected = common_strata(selected.loc[selected.index.intersection(match['weights'].index)])
        weights = match['weights'].loc[selected.index]
        row = dict(outcome=outcome, N=len(selected), N_hosts=selected.host_id.nunique())
        try:
            if not match['passed']:
                raise ValueError('Main-sample balance or ESS failed')
            means = {}
            for arm in ['S', 'P']:
                mask = selected.host_scale.eq(arm)
                w = weights.loc[mask]
                row['ESS_' + arm] = w.sum() ** 2 / w.pow(2).sum() if len(w) else 0
                row['N_' + arm] = int(mask.sum())
                row['hosts_' + arm] = selected.loc[mask, 'host_id'].nunique()
                if (row['ESS_' + arm] < config['quality_gates']['target_effective_sample_size_per_arm']
                    or row['N_' + arm] < config['quality_gates']['min_listings_per_arm']
                    or row['hosts_' + arm] < config['quality_gates']['min_hosts_per_arm']):
                    raise ValueError('Outcome support threshold failed')
                means[arm] = np.average(selected.loc[mask, 'y'], weights=w)
            key = selected.index.to_numpy().tobytes()
            if key not in balance_cache:
                balance_cache[key] = balance(selected, weights).smd.abs().max()
            smd = balance_cache[key]
            row['max_abs_smd'] = smd
            if not np.isfinite(smd) or smd > config['quality_gates']['target_smd_abs_max']:
                raise ValueError('Outcome balance failed')
            row.update(coef=means['P'] - means['S'], status='ok')
        except ValueError as error:
            row.update(status='failed', error=str(error))
        rows.append(row)
    return rows


def bootstrap(frame, config, city, draws, output):
    if output.exists():
        raise ValueError('Choose a new output; bootstrap artifacts are immutable')
    rng = np.random.default_rng(config['random_seed'] + int(hashlib.sha256(city.encode()).hexdigest()[:6], 16))
    keep = list(dict.fromkeys(['host_id', 'host_scale', 'listing_id', 'room_type',
                              'property_group', 'neighbourhood_cleansed', 'number_of_reviews',
                              *OUTCOMES, *COVARIATES]))
    frame = frame[keep].copy()
    points = overlap_contrasts(frame, overlap_weights(frame, config), config)
    rows = []
    for draw in range(draws):
        sampled = resample_hosts(frame, rng)
        try:
            match = overlap_weights(sampled, config)
            current = overlap_contrasts(sampled, match, config)
        except (ValueError, np.linalg.LinAlgError) as error:
            current = [dict(outcome=o, status='failed', error=str(error)) for o in OUTCOMES]
        rows.extend([dict(city=city, draw=draw, **row) for row in current])
        if (draw + 1) % 10 == 0:
            write_csv(Path('data/interim') / f'bootstrap_progress_{city}.csv', pd.DataFrame(rows))
            print(f'{city}: bootstrap {draw + 1}/{draws}', flush=True)
    table = pd.DataFrame(rows)
    summaries = []
    for point in points:
        valid = table.loc[table.outcome.eq(point['outcome']) & table.status.eq('ok'), 'coef']
        passed = point['status'] == 'ok' and len(valid) >= .9 * draws and draws >= 199
        summary = dict(city=city, **point, draws_requested=draws, draws_success=len(valid),
                       interval_status='exploratory' if passed else 'withheld',
                       bootstrap_sd=valid.std(), ci_low=np.nan, ci_high=np.nan)
        if passed:
            summary.update(ci_low=valid.quantile(.025), ci_high=valid.quantile(.975))
        for key in ['coef', 'ci_low', 'ci_high']:
            value = summary.get(key, np.nan)
            summary['display_' + key] = 100 * np.expm1(value) if point['outcome'] == 'price_local' else value
        summaries.append(summary)
    with run_output(output) as stage:
        write_csv(stage / 'bootstrap_draws.csv', table)
        write_csv(stage / 'bootstrap_summary.csv', pd.DataFrame(summaries))
        provenance(stage, city=city, draws=draws)


def omitted_bias(y, x):
    """Exact OLS residual-norm bias scale; no iid SE used for cluster inference."""
    array = x.to_numpy(dtype=float)
    outcome = y.to_numpy(dtype=float)
    treatment = x.P.to_numpy(dtype=float)
    controls = x.drop(columns='P').to_numpy(dtype=float)
    residual_d = treatment - controls @ np.linalg.lstsq(controls, treatment, rcond=None)[0]
    beta = np.linalg.lstsq(array, outcome, rcond=None)[0]
    residual_y = outcome - array @ beta
    coefficient = beta[x.columns.get_loc('P')]
    scale = np.sqrt((residual_y @ residual_y) / (residual_d @ residual_d))
    a = (coefficient / scale) ** 2
    rv = (np.sqrt(a * a + 4 * a) - a) / 2
    return float(coefficient), float(scale), float(rv)


def structural(frame, config, city):
    sensitivity, cases = [], []
    for outcome in OUTCOMES:
        selected = adjusted_sample(frame, outcome, 'raw', None, 0, 'X')
        coef, scale, rv = omitted_bias(selected.y, design(selected, 'X'))
        for rd in [.01, .05, .10, .20]:
            for ry in [.01, .05, .10, .20]:
                bias = scale * np.sqrt(ry * rd / (1 - rd))
                sensitivity.append(dict(city=city, outcome=outcome, coef_P=coef,
                    N=len(selected), N_hosts=selected.host_id.nunique(),
                    r2_D_U_given_X=rd, r2_Y_U_given_DX=ry, bias_bound=bias,
                    coefficient_toward_zero=coef - np.sign(coef) * bias,
                    equal_strength_r2_to_zero=rv))
    counts = frame.groupby('neighbourhood_cleansed').size().sort_values(ascending=False)
    # Rank only on pre-outcome sample size, with deterministic tie-breaking.
    top = counts.rename('N').reset_index().sort_values(['N', 'neighbourhood_cleansed'], ascending=[False, True]).head(3)
    for place in top.neighbourhood_cleansed:
        sample = frame.loc[frame.neighbourhood_cleansed.eq(place)]
        for outcome in OUTCOMES:
            selected = adjusted_sample(sample, outcome, 'raw', None, 0, 'X')
            row = result_row(selected, 'P9-region', outcome, 'raw', None, 0, 'X', len(sample))
            row.update(city=city, neighbourhood=place)
            try:
                row.update(fit(selected, 'X', config), status='ok')
                for name in ['coef_P', 'ci_low', 'ci_high']:
                    row['display_' + name] = 100 * np.expm1(row[name]) if outcome == 'price_local' else row[name]
            except (ValueError, np.linalg.LinAlgError) as error:
                row.update(status='failed', error=str(error))
            cases.append(row)
    descriptives = frame.groupby(['neighbourhood_cleansed', 'host_scale']).agg(
        N=('listing_id', 'size'), N_hosts=('host_id', 'nunique'), price_observed=('price_local', 'count'),
        rating_observed=('review_scores_rating', 'count'), median_price=('price_local', 'median'),
        mean_rating=('review_scores_rating', 'mean')).reset_index().assign(city=city)
    return pd.DataFrame(sensitivity), pd.DataFrame(cases), descriptives


def provenance(output, **extra):
    root = Path.cwd()
    write_json(output / 'run_manifest.json', dict(source_run=BASE,
        module_sha256=file_sha256(Path(__file__)),
        source_manifest_sha256=file_sha256(root / 'reports/runs' / BASE / 'run_manifest.json'),
        config_sha256=file_sha256(root / 'config/analysis.yml'),
        artifacts=_inventory(output), **extra))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['bootstrap', 'structural'])
    parser.add_argument('--city', choices=['london', 'sydney', 'bangkok', 'tokyo'])
    parser.add_argument('--draws', type=int, default=499)
    args = parser.parse_args()
    root = Path.cwd()
    verify_run(root, BASE)
    config = load_analysis(root)
    tables = []
    for city in ([args.city] if args.city else ['bangkok', 'london', 'sydney', 'tokyo']):
        full = pd.read_parquet(root / 'data/processed' / BASE / city / 'gold_listings_master.parquet')
        frame = main_sample(full, config)
        if args.stage == 'bootstrap':
            bootstrap(frame, config, city, args.draws, root / 'reports/supplement/bootstrap' / city)
        else:
            tables.append(structural(frame, config, city))
    if args.stage == 'structural':
        output = root / 'reports/supplement/structural'
        if output.exists():
            raise ValueError('Output already exists')
        with run_output(output) as stage:
            for i, name in enumerate(['omitted_confounder_grid', 'regional_models', 'regional_descriptive']):
                table = pd.concat([t[i] for t in tables], ignore_index=True)
                if i == 1:
                    table['exploratory_q'] = multipletests(table.p_value.fillna(1), method='fdr_bh')[1]
                write_csv(stage / f'{name}.csv', table)
            provenance(stage)


if __name__ == '__main__':
    main()
