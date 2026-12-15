"""Verify structural sensitivity outputs against the final optimized module."""
import tempfile
from pathlib import Path

import pandas as pd
from statsmodels.stats.multitest import multipletests

from airbnbstudy.artifacts import write_csv, write_json
from airbnbstudy.config import load_analysis
from airbnbstudy.ingest import file_sha256
from airbnbstudy.sample import main_sample
from airbnbstudy.supplement import BASE, structural

root = Path(__file__).resolve().parents[1]
config = load_analysis(root)
tables = []
for city in ['bangkok', 'london', 'sydney', 'tokyo']:
    frame = pd.read_parquet(root / 'data/processed' / BASE / city / 'gold_listings_master.parquet')
    tables.append(structural(main_sample(frame, config), config, city))
verified = {}
with tempfile.TemporaryDirectory(prefix='airbnb-structural-') as folder:
    for i, name in enumerate(['omitted_confounder_grid', 'regional_models', 'regional_descriptive']):
        table = pd.concat([t[i] for t in tables], ignore_index=True)
        if i == 1:
            table['exploratory_q'] = multipletests(table.p_value.fillna(1), method='fdr_bh')[1]
        path = Path(folder) / f'{name}.csv'
        write_csv(path, table)
        sha = file_sha256(path)
        assert sha == file_sha256(root / 'reports/supplement/structural' / path.name), path.name
        verified[path.name] = sha
write_json(root / 'reports/supplement/structural_replay.json', dict(status='verified', artifacts=verified,
    source_run=BASE, module_sha256=file_sha256(root / 'src/airbnbstudy/supplement.py'),
    script_sha256=file_sha256(Path(__file__))))
print('Final module reproduced all three structural aggregate files byte-for-byte')
