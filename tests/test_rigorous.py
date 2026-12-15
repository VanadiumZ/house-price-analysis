"""Synthetic checks for the post-hoc estimands and uncertainty diagnostics."""

import pandas as pd
import pytest

from airbnbstudy.rigorous import host_weights, validation_intervals, without_largest


def test_host_equal_weights_and_cluster_deletion():
    synthetic = pd.DataFrame({'host_id': ['s', 'a', 'a', 'a', 'b', 'b'],
                              'host_scale': ['S', 'P', 'P', 'P', 'P', 'P']})
    weights = host_weights(synthetic)
    assert weights.groupby(synthetic.host_id).sum().eq(1).all()
    kept, n = without_largest(synthetic)
    assert n == 1
    assert set(kept.host_id) == {'s', 'b'}
    assert len(kept) == 3


def test_perfect_precision_has_nontrivial_uncertainty():
    synthetic = pd.DataFrame([dict(topic='synthetic', host_scale='S', true_positive_N=2,
                                   false_positive_N=0, reference_positive_N=5)])
    table = validation_intervals(synthetic).set_index('metric')
    assert table.loc['precision', 'estimate'] == 1
    assert 0 < table.loc['precision', 'ci_low'] < .5
    assert table.loc['recall', 'estimate'] == pytest.approx(.4)
    assert table.loc['recall', 'ci_low'] < .4 < table.loc['recall', 'ci_high']
