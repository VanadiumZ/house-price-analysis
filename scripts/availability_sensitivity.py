"""Executed E11 sensitivity using existing listing-level availability, D024."""
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests

from airbnbstudy.artifacts import run_output, write_csv, write_json
from airbnbstudy.config import load_analysis
from airbnbstudy.econometrics import adjusted_sample, fit, result_row
from airbnbstudy.ingest import file_sha256
from airbnbstudy.pipeline import _inventory, _scan_privacy
from airbnbstudy.rigorous import OUTCOMES
from airbnbstudy.sample import main_sample
from airbnbstudy.supplement import BASE

root = Path(__file__).resolve().parents[1]
config = load_analysis(root)
rows, flow = [], []
for city in ['london', 'sydney', 'bangkok', 'tokyo']:
    full = pd.read_parquet(root / 'data/processed' / BASE / city / 'gold_listings_master.parquet')
    frame = main_sample(full, config)
    original = frame.availability_365
    numeric = pd.to_numeric(original, errors='coerce')
    valid = numeric.between(0, 365) & numeric.mod(1).eq(0)
    for arm, group in frame.groupby('host_scale', observed=True):
        ix = group.index
        flow.append(dict(city=city, host_scale=arm, N=len(group),
                         source_missing=int(original.loc[ix].isna().sum()),
                         invalid_nonmissing=int((original.loc[ix].notna() & ~valid.loc[ix]).sum()),
                         valid=int(valid.loc[ix].sum()),
                         positive=int((valid.loc[ix] & numeric.loc[ix].gt(0)).sum()),
                         at_least_90=int((valid.loc[ix] & numeric.loc[ix].ge(90)).sum())))
    for threshold in [1, 90]:
        sample = frame.loc[valid & numeric.ge(threshold)]
        for outcome in OUTCOMES:
            selected = adjusted_sample(sample, outcome, 'raw', None, 0, 'X')
            row = result_row(selected, 'E11-availability', outcome, 'raw', None, 0, 'X', len(sample))
            row.update(city=city, minimum_availability_days=threshold)
            try:
                row.update(fit(selected, 'X', config), status='ok')
                for name in ['coef_P', 'ci_low', 'ci_high']:
                    row['display_' + name] = 100 * np.expm1(row[name]) if outcome == 'price_local' else row[name]
            except (ValueError, np.linalg.LinAlgError) as error:
                row.update(status='failed', error=str(error))
            rows.append(row)
table = pd.DataFrame(rows)
assert len(table) == 56 and not table.duplicated(['city', 'outcome', 'minimum_availability_days']).any()
table['exploratory_q'] = multipletests(table.p_value.fillna(1), method='fdr_bh')[1]
output = root / 'reports/supplement/availability'
if output.exists():
    raise ValueError('Published output exists; archive separately before recomputation')
with run_output(output) as stage:
    write_csv(stage / 'models.csv', table)
    write_csv(stage / 'sample_flow.csv', pd.DataFrame(flow))
    _scan_privacy(stage)
    write_json(stage / 'run_manifest.json', dict(source_run=BASE,
        source_manifest_sha256=file_sha256(root / 'reports/runs' / BASE / 'run_manifest.json'),
        script_sha256=file_sha256(Path(__file__)),
        config_sha256=file_sha256(root / 'config/analysis.yml'), artifacts=_inventory(stage)))
print(table.groupby(['city', 'status']).size().to_string())
