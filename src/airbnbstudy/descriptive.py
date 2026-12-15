"""Listing and distinct-host denominators, distribution and balance."""

import numpy as np
import pandas as pd

from .sample import GROUPS, PHYSICAL, RATINGS, cohort, flow_row, outcome_masks
from .transform import PHYSICAL_AMENITIES

CATEGORIES = ["neighbourhood_cleansed", "room_type", "property_group"]
COVARIATES = [*PHYSICAL, *PHYSICAL_AMENITIES]
PROCESS = ["host_response_fraction", "host_is_superhost_flag", "instant_bookable_flag"]


def group_shares(frame: pd.DataFrame) -> pd.DataFrame:
    known_host = frame.dropna(subset=["host_id"]).groupby("host_id").host_scale
    host_labels = known_host.first().where(known_host.nunique().eq(1), "unknown")
    rows = []
    for unit, labels in (("listing", frame.host_scale), ("host", host_labels)):
        total_known = labels.isin(GROUPS[:3]).sum()
        counts = labels.value_counts()
        for group in GROUPS:
            n = counts.get(group, 0)
            rows.append({"unit": unit, "host_scale": group, "N": n, "N_total": len(labels),
                         "N_known": total_known, "share_all": n / len(labels) if len(labels) else None,
                         "share_known": n / total_known if total_known and group != "unknown" else None})
    result = pd.DataFrame(rows)
    for _, unit in result.groupby("unit"):
        assert unit.N.sum() == unit.N_total.iloc[0]
        if unit.N_known.iloc[0]:
            assert np.isclose(unit.share_known.sum(), 1)
    return result


def sample_flows(frame: pd.DataFrame, config: dict) -> pd.DataFrame:
    masks = cohort(frame, config)
    main = frame.loc[masks["main"]]
    flows = [flow_row(stage, frame.loc[mask]) for stage, mask in masks.items()]
    flows += [flow_row(outcome, main.loc[mask]) for outcome, mask in outcome_masks(main).items()]
    if main.text_recent.notna().any():
        flows.append(flow_row("recent_text", main.loc[main.text_recent.fillna(False)]))
    return pd.DataFrame(flows)


def distributions(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for group, arm in frame.groupby("host_scale"):
        for name in ("price_local", *RATINGS, "number_of_reviews", *PROCESS):
            values = arm[name].dropna()
            if name == "price_local":
                values = values[values.gt(0)]
            rows.append({
                "host_scale": group, "field": name, "N": len(arm), "observed_N": len(values),
                "mean": values.mean(), "sd": values.std(), "p01": values.quantile(.01),
                "median": values.median(), "p99": values.quantile(.99),
                "ceiling_N": values.eq(5).sum() if name in RATINGS else None,
            })
    return pd.DataFrame(rows)


def indicators(frame: pd.DataFrame) -> pd.DataFrame:
    continuous = frame[COVARIATES]
    missing = continuous.isna().astype(float).add_suffix("_missing")
    categories = pd.get_dummies(frame[CATEGORIES].fillna("Unavailable"), dtype=float)
    return pd.concat([continuous, missing, categories], axis=1)


def _moments(values: pd.Series, weights: pd.Series) -> tuple[float, float]:
    observed = values.notna()
    x, w = values[observed], weights[observed]
    if not len(x) or w.sum() <= 0:
        return np.nan, np.nan
    mean = np.average(x, weights=w)
    return float(mean), float(np.average((x - mean) ** 2, weights=w))


def balance(frame: pd.DataFrame, weights: pd.Series | None = None) -> pd.DataFrame:
    """Vectorized weighted moments with the same missing-value policy."""
    weights = pd.Series(1., index=frame.index) if weights is None else weights.reindex(frame.index)
    values = indicators(frame)
    array = values.to_numpy(dtype=float, na_value=np.nan)
    means, variances = {}, {}
    for group in ("S", "P"):
        mask = frame.host_scale.eq(group).to_numpy(dtype=bool)
        x = array[mask]
        w = weights.to_numpy(dtype=float)[mask, None]
        observed = np.isfinite(x)
        totals = np.sum(np.where(observed, w, 0.), axis=0)
        sums = np.sum(np.where(observed, x, 0.) * w, axis=0)
        mean = np.divide(sums, totals, out=np.full(len(values.columns), np.nan), where=totals > 0)
        squared = np.where(observed, x - mean, 0.) ** 2
        variance = np.divide(np.sum(squared * w, axis=0), totals,
                             out=np.full(len(values.columns), np.nan), where=totals > 0)
        means[group], variances[group] = mean, variance
    difference = means["P"] - means["S"]
    denominator = np.sqrt((variances["S"] + variances["P"]) / 2)
    with np.errstate(divide="ignore", invalid="ignore"):
        smd = difference / denominator
    smd[(denominator == 0) & (difference == 0)] = 0.
    return pd.DataFrame({"covariate": values.columns, "mean_S": means["S"],
                         "mean_P": means["P"], "difference_P_S": difference, "smd": smd})
