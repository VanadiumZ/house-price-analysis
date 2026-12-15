"""Synthetic host-resampling and algebraic sensitivity checks."""
import numpy as np
import pandas as pd
import pytest

from airbnbstudy.supplement import omitted_bias, resample_hosts


def test_resample_keeps_whole_hosts_with_distinct_copy_ids():
    frame = pd.DataFrame(dict(host_id=['s', 'p', 'p'], listing_id=['a', 'b', 'c'], host_scale=['S', 'P', 'P']))
    result = resample_hosts(frame, np.random.default_rng(1))
    assert result.groupby('host_id').size().sort_values().tolist() == [1, 2]
    assert result.listing_id.is_unique


def test_omitted_bias_matches_known_residual_geometry():
    # Orthogonal synthetic treatment and error, coefficient=2 and scale=1.
    d = np.array([-1., -1., 1., 1.])
    error = np.array([-1., 1., -1., 1.])
    x = pd.DataFrame({'intercept': 1., 'P': d})
    coef, scale, rv = omitted_bias(pd.Series(2 * d + error), x)
    assert coef == pytest.approx(2)
    assert scale == pytest.approx(1)
    assert scale * np.sqrt(rv * rv / (1 - rv)) == pytest.approx(abs(coef))


def test_vectorized_balance_matches_independent_scalar_moments():
    from airbnbstudy.descriptive import COVARIATES, _moments, balance, indicators
    frame = pd.DataFrame({name: [1., 2., np.nan, 3., 3., 4.] for name in COVARIATES})
    frame['host_scale'] = ['S', 'S', 'S', 'P', 'P', 'P']
    for name in ['neighbourhood_cleansed', 'room_type', 'property_group']:
        frame[name] = ['a', 'b', None, 'a', 'b', 'b']
    weights = pd.Series([1., 2., .5, 1., .2, 3.])
    result = balance(frame, weights).set_index('covariate')
    for name, values in indicators(frame).items():
        s = frame.host_scale.eq('S')
        p = frame.host_scale.eq('P')
        sm, sv = _moments(values[s], weights[s])
        pm, pv = _moments(values[p], weights[p])
        denominator = np.sqrt((sv + pv) / 2)
        expected = (pm - sm) / denominator if denominator else 0.
        assert result.loc[name, 'smd'] == pytest.approx(expected)
