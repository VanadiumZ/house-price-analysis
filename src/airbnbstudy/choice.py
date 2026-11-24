"""Optional within-city observed-price and rating trade-offs."""

import numpy as np
import pandas as pd

DIMENSIONS = ["price_local", "review_scores_cleanliness", "review_scores_communication"]
SCENARIOS = {
    "budget": [.60, .20, .20],
    "cleanliness": [.20, .60, .20],
    "communication": [.20, .20, .60],
    "equal": [1 / 3] * 3,
}


def choice_summary(main: pd.DataFrame) -> pd.DataFrame:
    strata = ["neighbourhood_cleansed", "property_group", "accommodates"]
    selected = main.loc[main.price_local.gt(0) & main.host_scale.isin(["S", "P"])]
    selected = selected.dropna(subset=[*strata, *DIMENSIONS])
    rows = []
    for _, frame in selected.groupby(strata):
        if frame.host_scale.nunique() != 2:
            continue
        values = frame[DIMENSIONS].copy()
        values["price_local"] *= -1
        # Only points in the frontier can dominate future points after lexicographic sorting.
        ordered = values.sort_values(DIMENSIONS, ascending=False)
        frontier = []
        for index, vector in zip(ordered.index, ordered.to_numpy(), strict=True):
            if any(np.all(other >= vector) and np.any(other > vector) for _, other in frontier):
                continue
            frontier.append((index, vector))
        ratios = values.rank(pct=True)
        counts = frame.host_scale.value_counts()
        frontier_counts = frame.loc[[index for index, _ in frontier]].host_scale.value_counts()
        for name, weights in SCENARIOS.items():
            score = ratios.to_numpy() @ weights
            winners = frame.loc[np.isclose(score, score.max())].host_scale
            for group in ("S", "P"):
                rows.append({
                    "scenario": name, "group": group, "N_candidates": counts[group],
                    "N_frontier": frontier_counts.get(group, 0),
                    "winner_share_sum": winners.eq(group).mean(), "N_strata": 1,
                    **{f"weight_{dimension}": weight for dimension, weight in zip(DIMENSIONS, weights, strict=True)},
                })
    if not rows:
        return pd.DataFrame(columns=["scenario", "group", "N_candidates", "N_frontier",
                                     "winner_share_sum", "N_strata"])
    keys = ["scenario", "group", *[f"weight_{name}" for name in DIMENSIONS]]
    return pd.DataFrame(rows).groupby(keys, as_index=False).sum()
