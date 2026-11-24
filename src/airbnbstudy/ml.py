"""Host-disjoint prediction and city transfer with shared outcome samples."""

import warnings

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from .descriptive import COVARIATES, PROCESS
from .sample import KEY

CATEGORIES = ["city", "neighbourhood_cleansed", "room_type", "property_group"]
OUTCOMES = ("review_scores_rating", "review_scores_value")


def _estimator(spec: str, seed: int, nonlinear: bool, text: bool):
    categories = [*CATEGORIES, *([] if spec == "M0" else ["host_scale"])]
    numeric = COVARIATES.copy()
    if spec == "M2":
        numeric += PROCESS + (["n_recent_text"] if text else [])
    if nonlinear:
        # Histogram binning uses native categorical splits and avoids a wide
        # one-hot matrix for each city-transfer fit.
        columns = ColumnTransformer([
            ("category", OrdinalEncoder(handle_unknown="use_encoded_value",
                                        unknown_value=np.nan, encoded_missing_value=np.nan),
             categories),
            ("numeric", SimpleImputer(strategy="median", add_indicator=True,
                                      keep_empty_features=True), numeric),
        ])
        estimator = HistGradientBoostingRegressor(
            max_iter=75, max_leaf_nodes=15, min_samples_leaf=8, random_state=seed,
            categorical_features=np.arange(len(categories)),
        )
    else:
        columns = ColumnTransformer([
            ("category", OneHotEncoder(handle_unknown="ignore"), categories),
            ("numeric", Pipeline([
                ("impute", SimpleImputer(strategy="median", add_indicator=True,
                                         keep_empty_features=True)),
                ("scale", StandardScaler()),
            ]), numeric),
        ])
        estimator = Ridge(alpha=1., solver="lsqr")
    return Pipeline([("features", columns), ("regression", estimator)])


def _predict(model: Pipeline, test: pd.DataFrame) -> np.ndarray:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Found unknown categories")
        return model.predict(test)


def _scores(actual: pd.Series, predictions: np.ndarray) -> dict:
    return {"RMSE": root_mean_squared_error(actual, predictions),
            "MAE": mean_absolute_error(actual, predictions)}


def _paired_ci(actual: pd.Series, model: np.ndarray, baseline: np.ndarray, seed: int, level: float):
    y = actual.to_numpy()
    squared_error = pd.DataFrame({
        "model": (y - model) ** 2, "baseline": (y - baseline) ** 2,
        "host": actual.index,
    })
    clusters = squared_error.groupby("host").agg(
        model=("model", "sum"), baseline=("baseline", "sum"), N=("model", "size")
    ).to_numpy()
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(300):
        a, b, n = clusters[rng.integers(0, len(clusters), size=len(clusters))].sum(axis=0)
        draws.append(np.sqrt(a / n) - np.sqrt(b / n))
    alpha = (1 - level) / 2
    return np.quantile(draws, [alpha, 1 - alpha])


def predict_models(samples: dict[str, pd.DataFrame], config: dict):
    seed = config["random_seed"]
    features = list(dict.fromkeys([*KEY, *OUTCOMES, *CATEGORIES, *COVARIATES, *PROCESS,
                                   "host_id", "host_scale", "n_recent_text"]))
    population = pd.concat([sample[features] for sample in samples.values()], ignore_index=True)
    population[CATEGORIES] = population[CATEGORIES].astype(object).where(
        population[CATEGORIES].notna(), np.nan
    )
    population = population.dropna(subset=["host_id"]).copy()
    # Global host IDs also guard against the same visible account spanning cities.
    population["host_id"] = population.host_id.astype(str)
    evaluations, memberships = [], []
    for outcome in OUTCOMES:
        sample = population.dropna(subset=[outcome]).reset_index(drop=True)
        n_hosts = sample.host_id.nunique()
        if n_hosts < 2:
            evaluations.append({"outcome": outcome, "status": "failed", "reason": "Insufficient hosts"})
            continue
        text = sample.n_recent_text.notna().all()
        if text:
            sample["n_recent_text"] = sample.n_recent_text.astype(float)
        folds = list(GroupKFold(n_splits=min(5, n_hosts)).split(sample, groups=sample.host_id))
        for fold, (train, test) in enumerate(folds):
            assert set(sample.host_id.iloc[train]).isdisjoint(sample.host_id.iloc[test])
            memberships.append(sample.iloc[test][["city", "snapshot_date", "listing_id", "host_id"]]
                               .assign(outcome=outcome, fold=fold))
        for nonlinear in (False, True):
            oof = {}
            for spec in ("M0", "M1", "M2"):
                predicted = np.empty(len(sample))
                for train, test in folds:
                    training = sample.iloc[train]
                    model = _estimator(spec, seed, nonlinear, text).fit(training, training[outcome])
                    predicted[test] = _predict(model, sample.iloc[test])
                oof[spec] = predicted
                base = {
                    "outcome": outcome, "spec": spec, "model": "HistGradientBoosting" if nonlinear else "Ridge",
                    "M2_text_used": text if spec == "M2" else None,
                    "interpretation": "contemporaneous descriptive" if spec == "M2" else "same-snapshot validation",
                    "status": "ok",
                }
                low, high = _paired_ci(sample.set_index("host_id")[outcome], predicted, oof["M0"],
                                       seed, config["statistics"]["ci_level"])
                evaluations.append({**base, "evaluation": "GroupKFold out-of-fold",
                                    "folds": len(folds), "N": len(sample), "N_hosts": n_hosts,
                                    "RMSE_diff_vs_M0": _scores(sample[outcome], predicted)["RMSE"]
                                    - _scores(sample[outcome], oof["M0"])["RMSE"],
                                    "RMSE_diff_ci_low": low, "RMSE_diff_ci_high": high,
                                    **_scores(sample[outcome], predicted)})
                for source in sorted(sample.city.unique()):
                    train = sample.loc[sample.city.eq(source)]
                    model = _estimator(spec, seed, nonlinear, text).fit(train, train[outcome])
                    for target in sorted(set(sample.city) - {source}):
                        test = sample.loc[sample.city.eq(target) & ~sample.host_id.isin(train.host_id)]
                        if test.empty:
                            continue
                        predictions = _predict(model, test)
                        evaluations.append({
                            **base, "evaluation": "city transfer", "train_city": source,
                            "test_city": target, "N": len(test), "N_hosts": test.host_id.nunique(),
                            "N_training": len(train), **_scores(test[outcome], predictions),
                        })
    return pd.DataFrame(evaluations), pd.concat(memberships) if memberships else pd.DataFrame()
