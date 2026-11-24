"""S/P exact strata followed by city-specific overlap weighting."""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from .descriptive import balance
from .econometrics import physical_matrix
from .sample import STRATA, common_strata, flow_row


def overlap_weights(main: pd.DataFrame, config: dict):
    eligible = main.dropna(subset=["host_id", "accommodates"])
    exact = common_strata(eligible)
    flow = [flow_row("main", main), flow_row("complete_host_capacity", eligible),
            flow_row("exact_strata", exact)]
    if exact.empty:
        raise ValueError("No exact S/P strata with observed host and capacity")
    stratum = exact.groupby(STRATA, sort=True).ngroup()
    product = pd.get_dummies(exact.property_group.fillna("Unavailable"), prefix="product", dtype=float)
    x = pd.concat([
        physical_matrix(exact),
        pd.get_dummies(stratum, prefix="stratum", dtype=float),
        product,
    ], axis=1)
    treated = exact.host_scale.eq("P")
    model = LogisticRegression(C=1., max_iter=2000).fit(x, treated)
    if any(model.n_iter_ >= model.max_iter):
        raise ValueError("Propensity logistic regression did not converge")
    propensity = pd.Series(model.predict_proba(x)[:, 1], index=exact.index, name="propensity")
    limits = pd.DataFrame({"p": propensity, "group": exact.host_scale, "stratum": stratum})
    minimum = limits.groupby(["stratum", "group"]).p.transform("min")
    maximum = limits.groupby(["stratum", "group"]).p.transform("max")
    lower = minimum.groupby(stratum).transform("max")
    upper = maximum.groupby(stratum).transform("min")
    supported = common_strata(exact.loc[propensity.between(lower - 1e-10, upper + 1e-10)])
    flow.append(flow_row("propensity_support", supported))
    weights = propensity.where(~treated, 1 - propensity).loc[supported.index].rename("weight")
    weighted = balance(supported, weights)
    pre = balance(exact)
    supported_pre = balance(supported)
    diagnostics = []
    for group in ("S", "P"):
        arm = weights.loc[supported.loc[supported.host_scale.eq(group)].index]
        scores = propensity.loc[exact.host_scale.eq(group)]
        diagnostics.append({
            "host_scale": group, "N": len(arm), "ESS": arm.sum() ** 2 / arm.pow(2).sum() if len(arm) else 0.,
            "propensity_min": scores.min(), "propensity_max": scores.max(),
            "extreme_N": int((scores.lt(.05) | scores.gt(.95)).sum()),
            "N_exact": len(scores),
        })
    limits["kept"] = limits.index.isin(supported.index)
    attrition = (limits.assign(**{name: exact[name] for name in STRATA})
                 .groupby([*STRATA, "group"]).kept.agg(N_exact="size", N_retained="sum").reset_index())
    essential = weighted.loc[weighted.covariate.eq("accommodates"), "smd"].iloc[0]
    comparable = weighted.dropna(subset=["smd"]).smd.abs()
    imbalance = comparable.max() if len(comparable) else np.inf
    passed = (
        all(row["ESS"] >= config["quality_gates"]["target_effective_sample_size_per_arm"]
            for row in diagnostics)
        and np.isfinite(essential)
        and imbalance <= config["quality_gates"]["target_smd_abs_max"]
    )
    return {
        "weights": weights, "propensity": propensity, "flow": pd.DataFrame(flow),
        "diagnostics": pd.DataFrame(diagnostics), "pre": pre, "post": weighted,
        "supported_pre": supported_pre, "attrition": attrition, "passed": bool(passed),
    }
