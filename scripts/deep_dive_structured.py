"""Structured evidence extensions from the audited four-city Gold tables."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import t
from sklearn.model_selection import GroupKFold
from statsmodels.stats.multitest import multipletests

from airbnbstudy.artifacts import run_output, write_csv, write_json
from airbnbstudy.config import load_analysis
from airbnbstudy.descriptive import COVARIATES
from airbnbstudy.econometrics import LOCATION, adjusted_sample, design, fit, result_row
from airbnbstudy.ingest import file_sha256
from airbnbstudy.pipeline import verify_run
from airbnbstudy.sample import KEY, common_strata, main_sample

ROOT = Path(__file__).resolve().parents[1]
BASE_ID = "2203eec3bd339868a5d1"
OUTPUT = ROOT / "reports/deep_dive/structured"
PRICE = "price_local"
RATING = "review_scores_rating"
CORE = [f"review_scores_{name}" for name in ("communication", "value", "cleanliness", "checkin", "accuracy")]


def variants(listings, main):
    yield "baseline", "P>=5, entire, <=3", main, False
    count = pd.to_numeric(main.calculated_host_listings_count, errors="coerce").astype(float)
    count = count.where(np.isfinite(count) & count.ge(1) & count.mod(1).eq(0))
    for threshold in (2, 3, 10):
        scale = pd.Series(np.select([count.eq(1), count.ge(threshold), count.gt(1)],
                                    ["S", "P", "M"], default="unknown"), index=main.index)
        yield "portfolio", f"P>={threshold}", main.assign(host_scale=scale), False
    yield "portfolio", "log1p(count): 1 to 5", main.assign(log_count=np.log1p(count)), True
    entire = listings.loc[listings.room_type.eq("Entire home/apt") & listings.minimum_nights.notna()]
    yield "population", "entire, <=7", entire.loc[entire.minimum_nights.le(7)], False
    yield "population", "entire, any recorded nights", entire, False
    private = listings.loc[listings.room_type.eq("Private room") & listings.minimum_nights.le(3)]
    yield "population", "private room, <=3", private, False
    keep = ~main.property_group.isin(["hotel", "serviced"])
    yield "population", "entire, exclude hotel and serviced", main.loc[keep], False
    for product in ("apartment", "house"):
        yield "product", product, main.loc[main.property_group.eq(product)], False
    for name, mask in (
        ("1-2 guests", main.accommodates.between(1, 2)),
        ("3-4 guests", main.accommodates.between(3, 4)),
        ("5+ guests", main.accommodates.ge(5)),
    ):
        yield "capacity", name, main.loc[mask], False


def gate(frame, population, config):
    support = common_strata(frame)
    limits = config["quality_gates"]
    for arm in ("S", "P"):
        arm_population = population.host_scale.eq(arm).sum()
        pct = frame.host_scale.eq(arm).sum() / arm_population if arm_population else 0
        matched = support.loc[support.host_scale.eq(arm)]
        if (pct < limits["min_outcome_observed_share_per_arm"]
                or len(matched) < limits["min_listings_per_arm"]
                or matched.host_id.nunique() < limits["min_hosts_per_arm"]):
            raise ValueError(f"{arm} misses observed coverage or common-stratum N/host gate")


def continuous_fit(frame, config):
    x = design(frame, "X").drop(columns=["P", "M"], errors="ignore").assign(log_count=frame.log_count)
    if np.linalg.matrix_rank(x) != x.shape[1]:
        raise ValueError("Continuous portfolio contrast is not identified")
    model = sm.OLS(frame.y, x).fit(cov_type="cluster", cov_kwds={"groups": frame.host_id})
    distance = np.log(6 / 2)
    beta, se = model.params.log_count * distance, model.bse.log_count * distance
    dof = frame.host_id.nunique() - 1
    width = t.ppf((1 + config["statistics"]["ci_level"]) / 2, dof) * se
    if not np.isfinite([beta, se]).all() or se <= 0:
        raise ValueError("Continuous portfolio contrast has invalid cluster covariance")
    return dict(coef_P=beta, se_P=se, ci_low=beta - width, ci_high=beta + width,
                p_value=2 * t.sf(abs(beta / se), dof), method="Cluster OLS, log-count 1 to 5")


def estimate(frame, population, outcome, config, threshold=None, continuous=False, method="X"):
    name = "E3" if outcome == PRICE else "E5" if threshold is not None else "E4"
    row = result_row(frame, name, outcome, "raw", threshold, 0, method, len(population))
    for arm in ("S", "P"):
        denominator = population.host_scale.eq(arm).sum()
        row[f"observed_share_{arm}"] = frame.host_scale.eq(arm).sum() / denominator if denominator else np.nan
    row["metric"] = "low_4.7" if threshold is not None else outcome
    row["display_unit"] = ("percent price contrast" if outcome == PRICE else
                           "percentage points" if threshold is not None else "score points")
    try:
        gate(frame, population, config)
        row.update(continuous_fit(frame, config) if continuous else fit(frame, "X", config, threshold is not None),
                   status="ok")
        for key in ("coef_P", "ci_low", "ci_high"):
            val = row[key]
            row[f"display_{key}"] = 100 * np.expm1(val) if outcome == PRICE else 100 * val if threshold else val
    except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
        row.update(status="failed", error=str(exc))
    return row


def sensitivity(listings, main, config):
    rows = []
    endpoints = [(name, None) for name in (PRICE, RATING, *CORE)] + [(RATING, 4.7)]
    for family, variant, sample, continuous in variants(listings, main):
        for outcome, threshold in endpoints:
            eligible = adjusted_sample(sample, outcome, "raw", threshold, 0, "X")
            if continuous:
                eligible = eligible.dropna(subset=["log_count"])
            row = estimate(eligible, sample, outcome, config, threshold, continuous)
            rows.append(dict(row, family=family, variant=variant,
                             sample_rule_id=variant if family in ("population", "product", "capacity")
                             else row["sample_rule_id"],
                             host_group_rule_id=variant if family == "portfolio" else row["host_group_rule_id"]))
    return rows


def joint_tradeoff(main, config):
    joint = main.loc[main.price_local.gt(0) & main[RATING].notna()]
    rows = []
    for outcome in (PRICE, RATING):
        eligible = adjusted_sample(joint, outcome, "raw", None, 0, "X")
        rows.append(dict(estimate(eligible, main, outcome, config), both_observed_N=len(joint)))
    assert rows[0]["sample_sha256"] == rows[1]["sample_sha256"]
    return rows


def consistency(main, config):
    frame = adjusted_sample(main, RATING, "raw", None, 0, "X")
    x = design(frame, "X").to_numpy()
    y = frame.y.to_numpy()
    predicted = np.empty(len(frame))
    for train, test in GroupKFold(n_splits=5).split(x, groups=frame.host_id):
        assert set(frame.host_id.iloc[train]).isdisjoint(frame.host_id.iloc[test])
        predicted[test] = x[test] @ np.linalg.lstsq(x[train], y[train], rcond=None)[0]
    score = frame.assign(y=np.abs(y - predicted))
    row = estimate(score, main, RATING, config)
    row.update(metric="absolute_score_prediction_error",
               scope="out-of-fold by host, cluster CI conditional on held-out predictions")
    details = []
    for arm, group in frame.assign(error=score.y).groupby("host_scale"):
        details.append(dict(host_scale=arm, N_listings=len(group), N_hosts=group.host_id.nunique(),
                            score_sd=group.y.std(), score_iqr=group.y.quantile(.75)-group.y.quantile(.25),
                            ceiling_share=group.y.eq(5).mean(), absolute_error_mean=group.error.mean(),
                            absolute_error_p90=group.error.quantile(.90)))
    return row, details


def adjust(table, families):
    table["exploratory_q"] = np.nan
    for _, indices in table.groupby(families, dropna=False).groups.items():
        test = table.loc[indices]
        q = multipletests(test.p_value.fillna(1), method="fdr_bh")[1]
        table.loc[indices, "exploratory_q"] = np.where(test.status.eq("ok"), q, np.nan)


def main():
    source = ROOT / "reports/runs" / BASE_ID
    verify_run(ROOT, BASE_ID)
    manifest = json.loads((source / "run_manifest.json").read_text())
    config = load_analysis(ROOT)
    sensitivity_rows, joint, dispersion, details = [], [], [], []
    fields = [*KEY, *LOCATION, *COVARIATES, PRICE, RATING, *CORE, "minimum_nights", "host_id",
              "host_scale", "number_of_reviews", "room_type", "calculated_host_listings_count"]
    for city, data in manifest["sources"].items():
        path = ROOT / "data/processed" / BASE_ID / city / "gold_listings_master.parquet"
        listings = pd.read_parquet(path, columns=list(dict.fromkeys(fields)))
        assert not listings.duplicated(KEY).any() and listings.city.eq(city).all()
        population = main_sample(listings, config)
        labels = dict(city=city, currency=data["currency"], snapshot_date=data["listings"]["snapshot_date"])
        sensitivity_rows.extend(dict(row, **labels) for row in sensitivity(listings, population, config))
        joint.extend(dict(row, **labels) for row in joint_tradeoff(population, config))
        estimate_row, groups = consistency(population, config)
        dispersion.append(dict(estimate_row, **labels))
        details.extend(dict(row, **labels) for row in groups)
        print(f"{city}: sensitivity, paired outcomes and dispersion complete", flush=True)
    table = pd.DataFrame(sensitivity_rows)
    adjust(table, ["family", "metric"])
    dispersions = pd.DataFrame(dispersion)
    adjust(dispersions, ["metric"])
    with run_output(OUTPUT) as dest:
        for name, frame in (
            ("sensitivity.csv", table),
            ("same_sample_tradeoff.csv", pd.DataFrame(joint)),
            ("score_dispersion_effects.csv", dispersions),
            ("score_dispersion_descriptive.csv", pd.DataFrame(details)),
        ):
            write_csv(dest / name, frame)
        write_json(dest / "run_manifest.json", {"base_run": BASE_ID, "source_manifest_sha256":
                   file_sha256(source / "run_manifest.json"), "analysis_sha256":
                   file_sha256(ROOT / "config/analysis.yml"), "script_sha256": file_sha256(Path(__file__)),
                   "artifacts": {f.name: file_sha256(f) for f in sorted(dest.glob("*.csv"))}})
    print(OUTPUT)


if __name__ == "__main__":
    main()
