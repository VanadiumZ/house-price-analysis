"""Fit mutually exclusive host-scale bands and decompose the U-to-X gap."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from deep_dive_structured import BASE_ID, CORE, PRICE, RATING, ROOT, adjust, gate
from scipy.stats import t

from airbnbstudy.artifacts import run_output, write_csv, write_json
from airbnbstudy.config import load_analysis
from airbnbstudy.descriptive import COVARIATES
from airbnbstudy.econometrics import LOCATION, adjusted_sample, design, result_row
from airbnbstudy.ingest import file_sha256
from airbnbstudy.pipeline import verify_run
from airbnbstudy.sample import KEY, PHYSICAL, main_sample

BASE = ROOT / "reports/runs" / BASE_ID
OUTPUT = ROOT / "reports/literature_extension/structured"
BANDS = ("1", "2-4", "5-9", "10-19", "20+")
ENDPOINTS = [(name, None) for name in (PRICE, RATING, *CORE)] + [(RATING, 4.7)]


def bands(listings):
    count = pd.to_numeric(listings.calculated_host_listings_count, errors="coerce")
    scale = pd.cut(count, bins=[0, 1, 4, 9, 19, np.inf], labels=BANDS)
    return scale.where(listings.host_scale.isin(["S", "M", "P"]))


def solve(y, x, clusters):
    if np.linalg.matrix_rank(x) != x.shape[1]:
        raise ValueError("Cluster model has a rank-deficient design")
    return sm.OLS(y, x).fit(cov_type="cluster", cov_kwds={"groups": clusters.to_numpy()})


def contrast(model, linear, dof, config):
    effect = float(linear @ model.params)
    se = float(np.sqrt(linear @ model.cov_params() @ linear))
    if not np.isfinite(se) or se <= 0:
        raise ValueError("Invalid cluster covariance for linear contrast")
    width = se * t.ppf((1 + config["statistics"]["ci_level"]) / 2, dof)
    return dict(coef_P=effect, se_P=se, ci_low=effect-width, ci_high=effect+width,
                p_value=2*t.sf(abs(effect/se), dof))


def scale_effects(frame, population, outcome, threshold, config):
    metric = "low_4.7" if threshold else outcome
    counts = frame.groupby("band", observed=True).size()
    powers = pd.get_dummies(frame.band, dtype=float).reindex(columns=BANDS, fill_value=0)
    populated = [level for level in BANDS[1:] if counts.get(level, 0)]
    try:
        controls = design(frame, "X").drop(columns=["P", "M"], errors="ignore")
        x = controls.join(powers[populated])
        model = solve(frame.y, x, frame.host_id)
        model_failure = None
    except (ValueError, FloatingPointError, np.linalg.LinAlgError) as failure:
        model_failure = failure
    rows = []
    baseline = result_row(frame, "E3L-E5L", outcome, "raw", threshold, 0, "X", len(population))
    for level in BANDS[1:]:
        source = population.loc[population.band.isin(["1", level])]
        source = source.assign(host_scale=np.where(source.band.eq("1"), "S", "P"))
        pair = frame.loc[frame.band.isin(["1", level])]
        pair = pair.assign(host_scale=np.where(pair.band.eq("1"), "S", "P"))
        row = baseline.copy()
        for arm in ("S", "P"):
            observed = pair.loc[pair.host_scale.eq(arm)]
            total = source.host_scale.eq(arm).sum()
            row.update({f"N_listings_{arm}": len(observed), f"band_N_hosts_{arm}": observed.host_id.nunique(),
                        f"band_main_N_{arm}": total, f"observed_share_{arm}": len(observed)/total if total else np.nan})
        row.update(metric=metric, band=level, comparator_band="1",
                   method="Cluster OLS linear probability" if threshold else "Cluster OLS",
                   host_group_rule_id="observed-count_1_2-4_5-9_10-19_20plus")
        try:
            gate(pair, source, config)
            if model_failure is not None:
                raise model_failure
            row.update(contrast(model, x.columns == level, frame.host_id.nunique()-1, config), status="ok")
            for key in ("coef_P", "ci_low", "ci_high"):
                value = row[key]
                row[f"display_{key}"] = 100*np.expm1(value) if outcome == PRICE else 100*value if threshold else value
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as error:
            row.update(status="failed", error=str(error))
        rows.append(row)
    return rows


def decompose(frame, population, outcome, config):
    x = design(frame, "X")
    model = solve(frame.y, x, frame.host_id)
    reference = frame.host_scale.eq("S")
    professional = frame.host_scale.eq("P")
    delta = x.loc[professional].mean() - x.loc[reference].mean()
    beta = x.columns == "P"
    blocks = {
        "neighbourhood_and_product": x.columns.str.startswith(tuple(f"{name}_" for name in LOCATION)),
        "physical": x.columns.str.replace(r"_missing$", "", regex=True).isin(PHYSICAL),
        "amenities": x.columns.str.replace(r"_missing$", "", regex=True).isin(set(COVARIATES)-set(PHYSICAL)),
    }
    classified = np.sum(list(blocks.values()), axis=0)
    assert np.array_equal(classified, (~x.columns.isin(["intercept", "P", "M"])).astype(int))
    weights = {name: delta * mask for name, mask in blocks.items()}
    weights["U_minus_X"] = sum(weights.values())
    weights["U_same_sample"] = weights["U_minus_X"] + beta
    weights["X"] = beta
    dof = frame.host_id.nunique()-1
    row = result_row(frame, "GELBACH", outcome, "raw", None, 0, "X", len(population))
    rows = [dict(row, component=key, **contrast(model, vector, dof, config), status="ok")
            for key, vector in weights.items()]
    raw = frame.loc[professional, "y"].mean() - frame.loc[reference, "y"].mean()
    assert np.isclose(raw, rows[-2]["coef_P"], atol=1e-12)
    return rows


def score_observation(population):
    rows = []
    for name, frame in population.loc[population.host_scale.isin(["S", "M", "P"])].groupby("host_scale"):
        score = frame[RATING]
        assert score.dropna().between(1, 5).all()
        n = int(score.notna().sum())
        missing = len(frame) - n
        rows.append(dict(group=name, N_main=len(frame), N_hosts=frame.host_id.nunique(), observed_N=n,
                         missing_N=missing, observed_share=n/len(frame), observed_mean=score.mean(),
                         ceiling_share=score.eq(5).sum()/n, mean_lower=(score.sum()+missing)/len(frame),
                         mean_upper=(score.sum()+5*missing)/len(frame)))
    arm = {row["group"]: row for row in rows}
    s, p = arm["S"], arm["P"]
    gap = p["observed_mean"]-s["observed_mean"]
    critical = dict(observed_gap=gap, lower=p["mean_lower"]-s["mean_upper"], upper=p["mean_upper"]-s["mean_lower"],
                    mean_missing_S_to_equal=s["observed_mean"]+gap/(1-s["observed_share"]),
                    mean_missing_P_to_equal=p["observed_mean"]-gap/(1-p["observed_share"]))
    return rows, critical


def main():
    verify_run(ROOT, BASE_ID)
    source = json.loads((BASE / "run_manifest.json").read_text())
    config = load_analysis(ROOT)
    outputs = {name: [] for name in ("scale_effects", "decomposition", "rating_visibility", "rating_bounds")}
    fields = [*KEY, *LOCATION, *COVARIATES, PRICE, RATING, *CORE, "minimum_nights", "host_id",
              "host_scale", "number_of_reviews", "room_type", "calculated_host_listings_count"]
    for city, data in source["sources"].items():
        path = ROOT / "data/processed" / BASE_ID / city / "gold_listings_master.parquet"
        listings = pd.read_parquet(path, columns=list(dict.fromkeys(fields)))
        assert not listings.duplicated(KEY).any() and listings.city.eq(city).all()
        population = main_sample(listings, config).assign(band=bands(listings))
        assert population.groupby("host_id").band.nunique().le(1).all()
        metadata = dict(city=city, snapshot_date=data["listings"]["snapshot_date"], currency=data["currency"])
        for outcome, threshold in ENDPOINTS:
            frame = adjusted_sample(population, outcome, "raw", threshold, 0, "X")
            assert frame.band.notna().all()
            outputs["scale_effects"].extend(dict(row, **metadata) for row in
                                             scale_effects(frame, population, outcome, threshold, config))
            if outcome in (PRICE, RATING) and threshold is None:
                outputs["decomposition"].extend(dict(row, **metadata) for row in
                                                  decompose(frame, population, outcome, config))
        coverage, bounds = score_observation(population)
        outputs["rating_visibility"].extend(dict(row, **metadata) for row in coverage)
        outputs["rating_bounds"].append(dict(bounds, **metadata))
        print(city, "literature models complete", flush=True)
    tables = {name: pd.DataFrame(rows) for name, rows in outputs.items()}
    adjust(tables["scale_effects"], ["metric"])
    with run_output(OUTPUT) as destination:
        for name, table in tables.items():
            write_csv(destination / f"{name}.csv", table)
        write_json(destination / "run_manifest.json", {
            "source_run": BASE_ID,
            "input_hashes": {str(path.relative_to(ROOT)): file_sha256(path) for path in
                             (BASE / "run_manifest.json", ROOT / "config/analysis.yml")},
            "script_sha256": file_sha256(Path(__file__)),
            "artifacts": {path.name: file_sha256(path) for path in sorted(destination.glob("*.csv"))},
        })
    print(OUTPUT)


if __name__ == "__main__":
    main()
