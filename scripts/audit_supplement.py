"""Independent numerical and privacy checks on all completed P9 artifacts."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests

from airbnbstudy.artifacts import write_json
from airbnbstudy.ingest import file_sha256
from airbnbstudy.nlp import PATTERNS
from airbnbstudy.pipeline import _scan_privacy

root = Path(__file__).resolve().parents[1]
folder = root / 'reports/supplement'
base = pd.read_csv(root / 'reports/runs/3f3dcf8ba3904f9be12d/coefficients.csv')
artifacts = 0
for path in folder.rglob('run_manifest.json'):
    manifest = json.loads(path.read_text())
    for name, expected in manifest['artifacts'].items():
        assert file_sha256(path.parent / name) == expected, (path, name)
        artifacts += 1
bootstrap_records = 0
intervals = 0
for city in ['london', 'sydney', 'bangkok', 'tokyo']:
    draws = pd.read_csv(folder / 'bootstrap' / city / 'bootstrap_draws.csv')
    summary = pd.read_csv(folder / 'bootstrap' / city / 'bootstrap_summary.csv')
    assert len(draws) == 499 * 7 and not draws.duplicated(['city', 'draw', 'outcome']).any()
    assert set(draws.draw) == set(range(499))
    for row in summary.itertuples():
        valid = draws.loc[draws.outcome.eq(row.outcome) & draws.status.eq('ok'), 'coef']
        assert row.draws_success == len(valid)
        expected = base.loc[base.city.eq(city) & base.outcome.eq(row.outcome)
            & base.covariate_spec.eq('O') & base.price_policy.eq('raw') & base.minimum_reviews.eq(0)
            & base.experiment_id.isin(['E3', 'E4'])].iloc[0]
        assert expected.status == row.status
        if row.status == 'ok':
            np.testing.assert_allclose(row.coef, expected.coef_P, atol=1e-10)
        if row.interval_status == 'exploratory':
            assert row.status == 'ok' and len(valid) >= .9 * 499
            np.testing.assert_allclose([row.ci_low, row.ci_high], valid.quantile([.025, .975]), atol=1e-12)
            intervals += 1
        else:
            assert np.isnan(row.ci_low) and np.isnan(row.ci_high)
    bootstrap_records += len(draws)
for name, count in [('structural/regional_models.csv', 84), ('text/all_topic_differences.csv', 104),
                    ('availability/models.csv', 56)]:
    table = pd.read_csv(folder / name)
    assert len(table) == count
    np.testing.assert_allclose(table.exploratory_q, multipletests(table.p_value.fillna(1), method='fdr_bh')[1], atol=1e-12)
grid = pd.read_csv(folder / 'structural/omitted_confounder_grid.csv')
assert len(grid) == 448
scale = grid.bias_bound / np.sqrt(grid.r2_Y_U_given_DX * grid.r2_D_U_given_X / (1 - grid.r2_D_U_given_X))
rv = grid.equal_strength_r2_to_zero
np.testing.assert_allclose(scale * rv / np.sqrt(1-rv), grid.coef_P.abs(), atol=1e-12)
used = set()
for p in (root / 'data/interim').rglob('annotation_index_private.csv'):
    used.update(pd.read_csv(p, dtype=str, usecols=['host_id']).host_id)
packets = 0
for city in ['london', 'sydney', 'bangkok', 'tokyo']:
    private = root / 'data/processed/supplement_text' / city
    index = pd.read_csv(private / 'human_packet_index_private.csv', dtype=str)
    assert index.host_id.is_unique and set(index.host_id).isdisjoint(used)
    for coder in ['a', 'b']:
        sheet = pd.read_csv(private / f'human_coder_{coder}_private.csv')
        assert set(sheet.review_key) == set(index.review_key)
        assert sheet[list(PATTERNS)].isna().all().all(), 'Human labels arrived; review validation status'
    packets += len(index)
    source = json.loads((folder / 'text' / city / 'run_manifest.json').read_text())
    assert file_sha256(private / 'sampled_reviews_private.parquet') == source['private_sample_sha256']
replay = json.loads((folder / 'replay.json').read_text())
assert replay['status'] == 'verified' and replay['recomputed'] is True
structural_replay = json.loads((folder / 'structural_replay.json').read_text())
assert structural_replay['status'] == 'verified'
for name, expected in structural_replay['artifacts'].items():
    assert file_sha256(folder / 'structural' / name) == expected
duplicate_manifest = json.loads((folder / 'review_duplicate_manifest.json').read_text())
assert file_sha256(folder / 'review_duplicate_diagnostics.csv') == duplicate_manifest['output_sha256']
duplicates = pd.read_csv(folder / 'review_duplicate_diagnostics.csv').set_index('city')
quality = pd.read_csv(root / 'reports/shared/audit_summary.csv').set_index('city')
for city, row in duplicates.iterrows():
    assert row.duplicate_rows == quality.loc[city, 'reviews_quarantined_duplicate_rows']
    source = next((root / 'data/raw' / city).rglob('reviews.csv.gz'))
    assert file_sha256(source) == duplicate_manifest['source_reviews_sha256'][city]
availability = pd.read_csv(folder / 'availability/sample_flow.csv')
assert (availability.N == availability.source_missing + availability.invalid_nonmissing + availability.valid).all()
assert (availability.at_least_90 <= availability.positive).all()
assert (availability.positive <= availability.valid).all()
_scan_privacy(folder)
result = dict(status='verified', aggregate_artifacts=artifacts, bootstrap_records=bootstrap_records,
              bootstrap_intervals_published=intervals, regional_model_slots=84, text_model_slots=104,
              availability_model_slots=56, duplicate_id_audit='matches E0 and source SHA256',
              confounding_grid_rows=448, blank_host_disjoint_human_items=packets,
              structured_replay=replay, human_validation='pending; not represented as completed')
write_json(folder / 'audit.json', result)
print(json.dumps(result, ensure_ascii=False, indent=2))
