"""Validate statistical consistency against a completed local research run.

Run from the project root with the same locked Python environment as the study.
The audit reads private keys but writes aggregate verification counts only.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import t

KEY = ["city", "snapshot_date", "listing_id"]
GROUPS = ["S", "M", "P"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_model_math(estimates, confidence):
    ok = estimates.query("status == 'ok'")
    failed = estimates.query("status == 'failed'")
    require(not ok.empty and len(ok) + len(failed) == len(estimates), "Unexpected model status")
    require(failed.error.notna().all() and failed.coef_P.isna().all(), "Unlogged or populated failure")
    dof = ok.N_hosts - 1
    margins = t.ppf((1 + confidence) / 2, dof) * ok.se_P
    np.testing.assert_allclose(ok.ci_low, ok.coef_P - margins, atol=1e-12)
    np.testing.assert_allclose(ok.ci_high, ok.coef_P + margins, atol=1e-12)
    np.testing.assert_allclose(ok.p_value, 2 * t.sf(abs(ok.coef_P / ok.se_P), dof), atol=1e-12)
    for metric in ("coef_P", "ci_low", "ci_high"):
        price = ok.experiment_id.eq("E3")
        low_score = ok.experiment_id.eq("E5")
        display = ok[metric].copy()
        display.loc[price] = 100 * np.expm1(display.loc[price])
        display.loc[low_score] *= 100
        np.testing.assert_allclose(ok[f"display_{metric}"], display, atol=1e-12)


def verify_fdr(estimates, config):
    core = config["ratings"]["core_a"] + config["ratings"]["core_b"]
    family = estimates.loc[
        estimates.outcome.isin(core) & estimates.covariate_spec.eq("X") & estimates.minimum_reviews.eq(0)
    ]
    require(estimates.drop(family.index).fdr_q_value.isna().all(), "BH outside core family")
    for city, tests in family.groupby("city"):
        require(set(tests.outcome) == set(core) and len(tests) == len(core), f"{city} BH family mismatch")
        tests = tests.assign(p=tests.p_value.fillna(1.)).sort_values("p")
        ranked = tests.p.to_numpy() * len(tests) / np.arange(1, len(tests) + 1)
        expected = np.minimum.accumulate(ranked[::-1])[::-1].clip(0, 1)
        np.testing.assert_allclose(tests.fdr_q_value, np.where(tests.status.eq("ok"), expected, np.nan))


def listing_population(source, root, ratings):
    data = pd.read_csv(root / source["listings"]["file"], dtype="string",
                       usecols=["id", "host_id", "room_type", "minimum_nights", "price",
                                "calculated_host_listings_count", *ratings])
    require(data.id.notna().all() and data.id.is_unique, "Invalid official listing key")
    nights = pd.to_numeric(data.minimum_nights, errors="coerce")
    main = data.room_type.eq("Entire home/apt") & nights.between(1, 3) & nights.mod(1).eq(0)
    count = pd.to_numeric(data.calculated_host_listings_count, errors="coerce").astype(float)
    count = count.where(np.isfinite(count) & count.mod(1).eq(0))
    labels = np.select([count.eq(1), count.between(2, 4), count.ge(5)], GROUPS, default="unknown")
    price = data.price.str.strip().str.replace(
        r"^(?:[$€£¥₹฿]|USD|GBP|AUD|THB|JPY|EUR|TWD)", "", case=False, regex=True
    ).str.strip()
    parsed = pd.to_numeric(price.str.replace(",", ""), errors="coerce").astype(float)
    data["price_local"] = parsed.where(
        price.str.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?").fillna(False)
        & np.isfinite(parsed)
    )
    for name in ratings:
        score = pd.to_numeric(data[name], errors="coerce").astype(float)
        data[name] = score.where(score.between(1, 5))
    return data.assign(host_scale=labels, main=main.fillna(False)).set_index("id")


def verify_private(root, output, private, city, source, estimates, config):
    outcomes = sorted(estimates.outcome.unique())
    raw = listing_population(source, root, [name for name in outcomes if name != "price_local"])
    db = private / city
    gold = pd.read_parquet(db / "gold_listings_master.parquet",
                           columns=[*KEY, "host_id", "host_scale", "number_of_reviews", *outcomes])
    require(gold.listing_id.is_unique and set(gold.listing_id) == set(raw.index), f"{city} Gold join keys")
    gold = gold.set_index("listing_id")
    np.testing.assert_array_equal(gold.host_scale.astype(str).to_numpy(),
                                  raw.loc[gold.index, "host_scale"].astype(str).to_numpy())
    for outcome in outcomes:
        np.testing.assert_allclose(gold[outcome].to_numpy(dtype=float),
                                   raw.loc[gold.index, outcome].to_numpy(dtype=float))
    require((estimates.N_main == int(raw.main.sum())).all(), f"{city} model main Ns")
    samples = pd.read_parquet(db / "model_samples_private.parquet")
    gates = config["quality_gates"]
    effects = estimates.query("status == 'ok'")
    scores = pd.read_parquet(db / "propensity_private.parquet").set_index("listing_id")
    retained = scores.dropna(subset=["weight"])
    expected_weight = retained.propensity.where(retained.host_scale.eq("S"), 1 - retained.propensity)
    np.testing.assert_allclose(retained.weight, expected_weight)
    pre = pd.read_csv(output / city / "overlap_diagnostics.csv").set_index("host_scale")
    for arm in ("S", "P"):
        weight = retained.loc[retained.host_scale.eq(arm), "weight"]
        ess = weight.sum() ** 2 / weight.pow(2).sum() if len(weight) else 0
        np.testing.assert_allclose(pre.loc[arm, "ESS"], ess)
    for signature, records in effects.groupby("sample_sha256"):
        keys = samples.loc[samples.sample_sha256.eq(signature), KEY].sort_values(KEY)
        require(len(keys) and not keys.duplicated().any(), f"{city} sample keys or hash missing")
        require(hashlib.sha256(keys.to_csv(index=False).encode()).hexdigest() == signature,
                f"{city} model sample SHA mismatch")
        population = gold.loc[keys.listing_id]
        require(raw.loc[population.index, "main"].all(), f"{city} model includes non-main rows")
        require(records.N_listings.eq(len(population)).all()
                and records.N_hosts.eq(population.host_id.nunique()).all(), f"{city} model N mismatch")
        for outcome in records.outcome.unique():
            available = population[outcome]
            require(available.notna().all() and
                    (available.gt(0).all() if outcome == "price_local" else available.between(1, 5).all()),
                    f"{city} invalid observed outcome in model")
        reviews = records.minimum_reviews.max()
        if reviews:
            require(population.number_of_reviews.ge(reviews).all(), f"{city} minimum-review filter")
        for group in GROUPS:
            members = population.loc[population.host_scale.eq(group)]
            require(records[f"N_{group}"].eq(len(members)).all()
                    and records[f"N_hosts_{group}"].eq(members.host_id.nunique()).all(),
                    f"{city} {group} model count mismatch")
            if group in ("S", "P"):
                require(len(members) >= gates["min_listings_per_arm"]
                        and members.host_id.nunique() >= gates["min_hosts_per_arm"], f"{city} {group} model gate")
                overlap = records.query("covariate_spec == 'O'")
                if not overlap.empty:
                    weight = retained.loc[members.index, "weight"]
                    ess = weight.sum() ** 2 / weight.pow(2).sum()
                    np.testing.assert_allclose(overlap[f"ESS_{group}"], ess)
                    require(ess >= gates["target_effective_sample_size_per_arm"], f"{city} O sample ESS")
                    require(overlap.outcome_overlap_max_abs_SMD.le(gates["target_smd_abs_max"]).all(),
                            f"{city} O sample balance gate")
    return {"raw_rows": len(raw), "main_rows": int(raw.main.sum()),
            "model_samples_checked": effects.sample_sha256.nunique()}


def verify_cross_tables(output, estimates):
    cross = pd.read_csv(output / "cross_city.csv")
    index = ["city", "outcome", "low_score_threshold"]
    main = estimates.query("status == 'ok' and covariate_spec == 'X' and price_policy == 'raw' and minimum_reviews == 0")
    deliverable = main.loc[main.groupby(index[1:], dropna=False).city.transform("nunique").ge(2)]
    pd.testing.assert_frame_equal(cross.sort_values(index).reset_index(drop=True),
                                  deliverable.sort_values(index).reset_index(drop=True), check_dtype=False)
    config = yaml.safe_load((output.parents[2] / "config/analysis.yml").read_text())
    families = {"member_A": ["price_local", *config["ratings"]["core_a"]],
                "member_B": ["review_scores_rating", *config["ratings"]["core_b"]]}
    allowed = estimates.loc[
        estimates.covariate_spec.isin(["X", "O"]) & estimates.price_policy.eq("raw")
        & estimates.minimum_reviews.eq(0)
    ]
    for member, outcomes in families.items():
        reported = pd.read_csv(output / member / "model_table.csv")
        expected = allowed.loc[allowed.outcome.isin(outcomes)].reset_index(drop=True)
        pd.testing.assert_frame_equal(reported, expected, check_dtype=False)
    return len(cross)


def verify_prediction(output, private):
    folds = pd.read_parquet(private / "ml_folds_private.parquet")
    require(folds.groupby(["outcome", "host_id"]).fold.nunique().max() == 1, "ML leakage")
    require(not folds.duplicated([*KEY, "outcome"]).any(), "Duplicate ML validation memberships")
    metrics = pd.read_csv(output / "ml_metrics.csv")
    require(metrics.status.eq("ok").all() and metrics.RMSE.ge(metrics.MAE).all()
            and metrics.MAE.ge(0).all(), "Invalid ML results")
    for outcome, membership in folds.groupby("outcome"):
        results = metrics.loc[metrics.outcome.eq(outcome)]
        out_of_fold = results.query("evaluation == 'GroupKFold out-of-fold'")
        require(len(out_of_fold) == 6 and out_of_fold.N.eq(len(membership)).all()
                and out_of_fold.N_hosts.eq(membership.host_id.nunique()).all(),
                f"{outcome} M0/M1/M2 have different validation denominators")
        transfer = results.query("evaluation == 'city transfer'")
        for (source, target), scores in transfer.groupby(["train_city", "test_city"]):
            training = membership.loc[membership.city.eq(source)]
            heldout = membership.loc[membership.city.eq(target) & ~membership.host_id.isin(training.host_id)]
            require(source != target and len(scores) == 6 and scores.N_training.eq(len(training)).all()
                    and scores.N.eq(len(heldout)).all() and scores.N_hosts.eq(heldout.host_id.nunique()).all(),
                    f"{outcome} city-transfer denominator mismatch: {source} to {target}")
    return len(folds), len(metrics)

def verify_independent_ols(private, estimates, config):
    """Recompute main price and overall scores using the partialled-out cluster formula."""
    from airbnbstudy.descriptive import COVARIATES
    from airbnbstudy.econometrics import LOCATION, adjusted_sample, design
    from airbnbstudy.sample import main_sample

    selected = estimates.query(
        "covariate_spec == 'X' and price_policy == 'raw' and minimum_reviews == 0 "
        "and experiment_id in ['E3', 'E4'] and outcome in ['price_local', 'review_scores_rating']"
    )
    for city, effects in selected.groupby("city"):
        columns = ["room_type", "minimum_nights", "host_id", "host_scale",
                   "price_local", "review_scores_rating", *LOCATION, *COVARIATES]
        table = pd.read_parquet(private / city / "gold_listings_master.parquet",
                                columns=list(dict.fromkeys(columns)))
        population = main_sample(table, config)
        for row in effects.itertuples():
            sample = adjusted_sample(population, row.outcome, "raw", None, 0, "X")
            x = design(sample, "X")
            nuisance = x.drop(columns="P").to_numpy()
            professional = x.P.to_numpy()
            residualized = professional - nuisance @ np.linalg.lstsq(nuisance, professional, rcond=None)[0]
            ss = residualized @ residualized
            coefficient = residualized @ sample.y.to_numpy() / ss
            errors = sample.y.to_numpy() - x @ np.linalg.lstsq(x, sample.y.to_numpy(), rcond=None)[0]
            cluster_scores = (residualized * errors).groupby(sample.host_id).sum()
            observations, regressors = x.shape
            clusters = len(cluster_scores)
            finite_sample = clusters / (clusters - 1) * (observations - 1) / (observations - regressors)
            se = np.sqrt(cluster_scores.pow(2).sum() * finite_sample) / ss
            np.testing.assert_allclose([row.coef_P, row.se_P], [coefficient, se], rtol=1e-7, atol=1e-12)
    return len(selected)


def verify_manuscripts(root, estimates):
    outcomes_a = ["review_scores_value", "review_scores_communication"]
    outcomes_b = ["review_scores_cleanliness", "review_scores_checkin",
                  "review_scores_accuracy", "review_scores_rating"]
    model = estimates.query("covariate_spec == 'X' and price_policy == 'raw' and minimum_reviews == 0")
    names = {"悉尼": "sydney", "伦敦": "london", "曼谷": "bangkok", "东京": "tokyo"}
    paths = [root / "reports" / member / "分析报告.md" for member in ("member_A", "member_B")]
    paths += [root / "reports/shared" / name for name in ("研究报告.md", "实证审计.md")]
    for path in paths:
        for target in re.findall(r"\]\(([^)]+)\)", path.read_text()):
            if not target.startswith(("https://", "http://", "#")):
                require((path.parent / target).exists(), f"Broken report link: {path.name} {target}")

    def check(lines, heading, city, expected, value_columns, precision):
        start = lines.index(heading)
        row = next(line for line in lines[start:] if line.startswith(f"| {city}"))
        cells = row.split("|")
        for position, (_, numeric) in zip(value_columns, expected.iterrows(), strict=True):
            values = re.findall(r"[+-]?\d+(?:\.\d+)?", cells[position].replace("−", "-"))
            acceptance = 0.5 * 10 ** (-precision) + 1e-12
            np.testing.assert_allclose(np.array(values, dtype=float),
                                       numeric[["display_coef_P", "display_ci_low", "display_ci_high"]]
                                       .to_numpy(dtype=float), rtol=0, atol=acceptance)

    report_a, report_b = [p.read_text().splitlines() for p in paths[:2]]
    for city, slug in names.items():
        results = model.loc[model.city.eq(slug)]
        scores = results.loc[results.low_score_threshold.isna()].set_index("outcome")
        check(report_a, "## 当地挂牌价", city, scores.loc[["price_local"]], [4], 2)
        check(report_a, "## 价值评分和沟通评分", city, scores.loc[outcomes_a], [2, 3], 3)
        check(report_b, "## 服务评分和总体评分", city, scores.loc[outcomes_b], [2, 3, 4, 5], 3)
        thresholds = results.dropna(subset=["low_score_threshold"]).sort_values("low_score_threshold")
        check(report_b, "## 公开低分房源", city, thresholds, [2, 3, 4], 2)
    return 40


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    require(len(args.run_id) == 20 and all(ch in "0123456789abcdef" for ch in args.run_id), "Invalid run ID")
    output = root / "reports/runs" / args.run_id
    private = root / "data/processed" / args.run_id
    manifest = json.loads((output / "run_manifest.json").read_text())
    qa = json.loads((output / "qa.json").read_text())
    require(qa["recomputed"] is True and qa["status"] == "verified", "Full cache recomputation required")
    config = yaml.safe_load((root / "config/analysis.yml").read_text())
    estimates = pd.read_csv(output / "coefficients.csv")
    verify_model_math(estimates, config["statistics"]["ci_level"])
    verify_fdr(estimates, config)
    cities = {city: verify_private(root, output, private, city, source,
                                   estimates.loc[estimates.city.eq(city)], config)
              for city, source in manifest["sources"].items()}
    fold_rows, metric_rows = verify_prediction(output, private)
    cross_n = verify_cross_tables(output, estimates)
    manuscript_rows = verify_manuscripts(root, estimates)
    independent_ols = verify_independent_ols(private, estimates, config)
    print(json.dumps({"run_id": args.run_id, "status": "verified", "cities": cities,
                      "models": estimates.status.value_counts().to_dict(), "cross_city_rows": cross_n,
                      "ml_memberships_checked": fold_rows, "ml_metrics_checked": metric_rows,
                      "manuscript_estimates_checked": manuscript_rows, "independent_ols_checks": independent_ols}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
