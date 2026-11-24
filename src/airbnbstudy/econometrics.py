"""City-specific S-reference regressions with host-cluster uncertainty."""

import hashlib
import warnings

import numpy as np
import pandas as pd
import statsmodels
import statsmodels.api as sm
from scipy.linalg import qr
from scipy.special import expit
from scipy.stats import t
from statsmodels.stats.multitest import multipletests
from statsmodels.tools.sm_exceptions import PerfectSeparationError, PerfectSeparationWarning

from .descriptive import COVARIATES, balance
from .sample import KEY, RATINGS, common_strata

LOCATION = ["neighbourhood_cleansed", "property_group"]


def physical_matrix(frame: pd.DataFrame) -> pd.DataFrame:
    values = frame[COVARIATES].astype(float)
    filled = values.fillna(values.median()).fillna(0.)
    spread = filled.std(ddof=0).replace(0, 1)
    scaled = (filled - filled.mean()) / spread
    missing = values.isna().astype(float).add_suffix("_missing")
    return pd.concat([scaled, missing], axis=1)


def _independent_controls(matrix: pd.DataFrame) -> pd.DataFrame:
    # Center first so the intercept is retained even with redundant fixed effects.
    if matrix.empty:
        return matrix
    coefficients = matrix.to_numpy() - matrix.to_numpy().mean(axis=0)
    _, diagonals, order = qr(coefficients, mode="economic", pivoting=True)
    pivots = np.abs(np.diag(diagonals))
    rank = np.count_nonzero(pivots > max(coefficients.shape) * np.finfo(float).eps * pivots.max())
    return matrix.iloc[:, sorted(order[:rank])]


def design(frame: pd.DataFrame, spec: str) -> pd.DataFrame:
    controls = pd.DataFrame(index=frame.index)
    if spec in ("L", "X"):
        controls = pd.get_dummies(frame[LOCATION], drop_first=True, dtype=float)
    if spec == "X":
        text_controls = frame.filter(items=["mean_length", "mean_age_days"])
        controls = pd.concat([controls, physical_matrix(frame), text_controls], axis=1)
    controls = _independent_controls(controls)
    treatment = pd.DataFrame({"P": frame.host_scale.eq("P").astype(float)}, index=frame.index)
    if frame.host_scale.eq("M").any():
        treatment["M"] = frame.host_scale.eq("M").astype(float)
    x = pd.concat([pd.Series(1., index=frame.index, name="intercept"), treatment, controls], axis=1)
    if len(frame) <= x.shape[1] or np.linalg.matrix_rank(x) != x.shape[1]:
        raise ValueError("Group contrasts or residual variance are unidentified in this specification")
    return x


def _contrast(model, x: pd.DataFrame, group: str, logistic: bool,
              weights: np.ndarray, ci_level: float, clusters: int) -> dict:
    if logistic:
        treated, reference = x.copy(), x.copy()
        for name in ("P", "M"):
            if name in x:
                treated[name] = float(name == group)
                reference[name] = 0.
        treated_probability = expit(treated @ model.params)
        reference_probability = expit(reference @ model.params)
        estimate = np.average(treated_probability - reference_probability, weights=weights)
        derivative = treated.mul(treated_probability * (1 - treated_probability), axis=0)
        derivative -= reference.mul(reference_probability * (1 - reference_probability), axis=0)
        gradient = np.average(derivative, axis=0, weights=weights)
    else:
        estimate = model.params[group]
        gradient = x.columns.to_numpy() == group
    variance = gradient @ model.cov_params().to_numpy() @ gradient
    if not np.isfinite(estimate) or not np.isfinite(variance) or variance <= 0:
        raise ValueError("Cluster covariance is non-finite or degenerate")
    se = np.sqrt(variance)
    critical = t.ppf((1 + ci_level) / 2, clusters - 1)
    return {"coef": estimate, "se": se, "ci_low": estimate - critical * se,
            "ci_high": estimate + critical * se,
            "p_value": 2 * t.sf(abs(estimate / se), clusters - 1)}


def fit(frame: pd.DataFrame, spec: str, config: dict, binary: bool = False,
        weights: pd.Series | None = None) -> dict:
    gates = config["quality_gates"]
    for group in ("S", "P"):
        arm = frame.loc[frame.host_scale.eq(group)]
        if len(arm) < gates["min_listings_per_arm"] or arm.host_id.nunique() < gates["min_hosts_per_arm"]:
            raise ValueError(f"{group} arm misses listing or host threshold after model filters")
    x = design(frame, spec)
    if frame.y.nunique() < 2:
        raise ValueError("Outcome has no variation")
    clusters = frame.host_id.nunique()
    covariance = {"cov_type": "cluster", "cov_kwds": {"groups": frame.host_id.to_numpy()}}
    w = np.ones(len(frame)) if weights is None else weights.loc[frame.index].to_numpy()
    method = "OLS" if weights is None else "WLS (estimated weights treated as fixed)"
    diagnostic = ""
    if binary and weights is None:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", PerfectSeparationWarning)
                model = sm.GLM(frame.y, x, family=sm.families.Binomial()).fit(**covariance)
            if not model.converged or np.max(np.abs(model.params)) > 25:
                raise ValueError("Nonconvergence or separation in binomial GLM")
            contrasts = {
                group: _contrast(model, x, group, True, w, config["statistics"]["ci_level"], clusters)
                for group in ("P", "M") if group in x
            }
            method = "Binomial GLM, standardized probability difference"
        except (PerfectSeparationError, PerfectSeparationWarning, ValueError,
                np.linalg.LinAlgError, FloatingPointError) as error:
            diagnostic = f"GLM fallback: {error}"
    if "GLM" not in method:
        model = sm.WLS(frame.y, x, weights=w).fit(**covariance)
        if binary:
            method = f"{method} linear probability"
        contrasts = {
            group: _contrast(model, x, group, False, w, config["statistics"]["ci_level"], clusters)
            for group in ("P", "M") if group in x
        }
    result = {**contrasts["P"], "method": method, "diagnostic": diagnostic}
    result["coef_P"], result["se_P"] = result.pop("coef"), result.pop("se")
    if "M" in contrasts:
        result.update({f"{key}_M": value for key, value in contrasts["M"].items()})
    return result


def scenarios(config: dict):
    yield "E3", "price_local", "raw", None, 0
    for variant in ("trim_01_99", "winsor_01_99"):
        yield "E3", "price_local", variant, None, 0
    for outcome in RATINGS:
        for minimum_reviews in (0, 5, 10):
            yield "E4", outcome, "raw", None, minimum_reviews
    for threshold in config["ratings"]["low_score_thresholds"]:
        for minimum_reviews in (0, 5, 10):
            yield "E5", "review_scores_rating", "raw", threshold, minimum_reviews


def adjusted_sample(main: pd.DataFrame, outcome: str, variant: str, threshold: float | None,
                    minimum_reviews: int, spec: str) -> pd.DataFrame:
    selected = main.loc[main.host_scale.isin(["S", "M", "P"])].dropna(subset=["host_id", outcome])
    if spec in ("L", "X"):
        selected = selected.dropna(subset=LOCATION)
    if spec == "X":
        selected = selected.dropna(subset=["accommodates"])
    if minimum_reviews:
        selected = selected.loc[selected.number_of_reviews.ge(minimum_reviews)]
    if outcome == "price_local":
        selected = selected.loc[selected.price_local.gt(0)]
        price = selected.price_local
        if variant != "raw" and not selected.empty:
            lower, upper = price.quantile([.01, .99])
            if variant == "trim_01_99":
                selected = selected.loc[price.between(lower, upper)]
            else:
                price = price.clip(lower, upper)
        y = np.log(price)
    elif threshold is not None:
        y = selected[outcome].lt(threshold).astype(float)
    else:
        y = selected[outcome]
    return selected.assign(y=y)


def result_row(frame: pd.DataFrame, experiment: str, outcome: str, variant: str,
               threshold: float | None, min_reviews: int, spec: str, main_n: int) -> dict:
    identity = frame[KEY].sort_values(KEY).to_csv(index=False)
    return {
        "experiment_id": experiment, "outcome": outcome, "price_policy": variant,
        "low_score_threshold": threshold, "minimum_reviews": min_reviews, "covariate_spec": spec,
        "sample_rule_id": "entire-home_three-night_v1",
        "host_group_rule_id": "observed-count_1_2-4_5plus_v1",
        "N_listings": len(frame), "N_hosts": frame.host_id.nunique(), "N_main": main_n,
        "model_retention": len(frame) / main_n if main_n else 0.,
        **{f"N_{group}": int(frame.host_scale.eq(group).sum()) for group in ("S", "M", "P")},
        **{f"N_hosts_{group}": frame.loc[frame.host_scale.eq(group), "host_id"].nunique()
           for group in ("S", "M", "P")},
        "sample_sha256": hashlib.sha256(identity.encode()).hexdigest(),
        "software_version": f"statsmodels {statsmodels.__version__}",
    }


def estimates(main: pd.DataFrame, approved: set[str], config: dict, weights: pd.Series | None = None):
    rows, samples = [], []
    for experiment, outcome, variant, threshold, minimum_reviews in scenarios(config):
        for spec in (("U", "L", "X") if weights is None else ("O",)):
            frame = adjusted_sample(main, outcome, variant, threshold, minimum_reviews, spec)
            if spec == "O":
                frame = common_strata(frame.loc[frame.index.intersection(weights.index)])
            row = result_row(frame, experiment, outcome, variant, threshold, minimum_reviews, spec, len(main))
            try:
                if outcome not in approved:
                    raise ValueError("Outcome did not meet E0 support and availability gates")
                if spec == "O":
                    target = config["quality_gates"]["target_effective_sample_size_per_arm"]
                    for group in ("S", "P"):
                        arm_weights = weights.loc[frame.loc[frame.host_scale.eq(group)].index]
                        ess = arm_weights.sum() ** 2 / arm_weights.pow(2).sum() if len(arm_weights) else 0
                        row[f"ESS_{group}"] = ess
                    if min(row["ESS_S"], row["ESS_P"]) < target:
                        raise ValueError("Insufficient outcome-specific overlap ESS")
                    imbalance = balance(frame, weights.loc[frame.index]).smd.abs().max()
                    row["outcome_overlap_max_abs_SMD"] = imbalance
                    if imbalance > config["quality_gates"]["target_smd_abs_max"]:
                        raise ValueError("Outcome-specific overlap balance failed")
                row.update(fit(frame, spec, config, threshold is not None, weights), status="ok")
                if outcome == "price_local":
                    for name in ("coef_P", "ci_low", "ci_high"):
                        row[f"display_{name}"] = 100 * np.expm1(row[name])
                    row["display_unit"] = "percent log-price contrast"
                elif threshold is not None:
                    for name in ("coef_P", "ci_low", "ci_high"):
                        row[f"display_{name}"] = 100 * row[name]
                    row["display_unit"] = "percentage points"
                else:
                    for name in ("coef_P", "ci_low", "ci_high"):
                        row[f"display_{name}"] = row[name]
                    row["display_unit"] = "rating points"
                samples.append(frame[KEY].assign(sample_sha256=row["sample_sha256"]))
            except (ValueError, np.linalg.LinAlgError, FloatingPointError) as error:
                row.update(status="failed", error=str(error))
            rows.append(row)
    return pd.DataFrame(rows), pd.concat(samples).drop_duplicates() if samples else pd.DataFrame()


def adjust_core_family(results: pd.DataFrame, config: dict) -> None:
    results["fdr_q_value"] = np.nan
    if "p_value" not in results:
        return
    core = [*config["ratings"]["core_a"], *config["ratings"]["core_b"]]
    family = results.covariate_spec.eq("X") & results.outcome.isin(core) & results.minimum_reviews.eq(0)
    for _, tests in results[family].groupby("city"):
        q_values = multipletests(tests.p_value.fillna(1.), method="fdr_bh")[1]
        results.loc[tests.index, "fdr_q_value"] = np.where(tests.status.eq("ok"), q_values, np.nan)


def quantile_sensitivity(main: pd.DataFrame, config: dict) -> pd.DataFrame:
    """Conditional log-price quantiles for descriptive sensitivity; report point estimates."""
    from statsmodels.tools.sm_exceptions import IterationLimitWarning

    selected = adjusted_sample(main, "price_local", "raw", None, 0, "X")
    gates = config["quality_gates"]
    counts = selected.groupby("host_scale").host_id.agg(["size", "nunique"])
    rows = []
    for quantile in (.25, .5, .75):
        row = result_row(selected, "E3", "price_local", "raw", None, 0, "X", len(main))
        row.update(quantile=quantile, method="Quantile regression, descriptive point estimate")
        try:
            for group in ("S", "P"):
                if (group not in counts.index or counts.loc[group, "size"] < gates["min_listings_per_arm"]
                        or counts.loc[group, "nunique"] < gates["min_hosts_per_arm"]):
                    raise ValueError("Insufficient arm size for quantile sensitivity")
            x = design(selected, "X")
            with warnings.catch_warnings():
                warnings.simplefilter("error", IterationLimitWarning)
                model = sm.QuantReg(selected.y, x).fit(q=quantile, max_iter=2000)
            coefficient = model.params["P"]
            if not np.isfinite(coefficient):
                raise ValueError("Quantile estimate is non-finite")
            row.update(status="ok", coef_P=coefficient, display_coef_P=100 * np.expm1(coefficient))
        except (ValueError, IterationLimitWarning, np.linalg.LinAlgError) as error:
            row.update(status="failed", error=str(error))
        rows.append(row)
    return pd.DataFrame(rows)
