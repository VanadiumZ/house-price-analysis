"""Verify literature-based aggregates against the published project runs."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from audit_deep_dive import check_multiple_testing
from literature_reviews import BASE as E6_BASE
from literature_reviews import ROOT, RUN, validate_vocabulary
from literature_structure import BANDS, BASE, BASE_ID, ENDPOINTS, PRICE
from scipy.stats import t

from airbnbstudy.artifacts import write_json
from airbnbstudy.config import load_analysis
from airbnbstudy.ingest import file_sha256
from airbnbstudy.pipeline import _scan_privacy, verify_run

OUTPUT = ROOT / "reports/literature_extension"


def check_manifest(name, script):
    folder = OUTPUT / name
    manifest = json.loads((folder / "run_manifest.json").read_text())
    assert file_sha256(ROOT / "scripts" / script) == manifest["script_sha256"]
    paths = manifest.get("input_hashes", manifest.get("inputs", {}))
    for name, expected in paths.items():
        assert file_sha256(ROOT / name) == expected
    for name, expected in manifest["artifacts"].items():
        assert file_sha256(folder / name) == expected
    return paths


def check_intervals(data, confidence):
    rows = data.loc[data.status.eq("ok")]
    assert data.loc[~data.status.eq("ok"), "coef_P"].isna().all()
    assert rows.se_P.gt(0).all()
    margin = rows.se_P * t.ppf((1 + confidence)/2, rows.N_hosts-1)
    np.testing.assert_allclose(rows.ci_low, rows.coef_P-margin, atol=1e-12)
    np.testing.assert_allclose(rows.ci_high, rows.coef_P+margin, atol=1e-12)
    np.testing.assert_allclose(rows.p_value, 2*t.sf(abs(rows.coef_P/rows.se_P), rows.N_hosts-1), atol=1e-12)


def check_structured():
    folder = OUTPUT / "structured"
    scale = pd.read_csv(folder / "scale_effects.csv")
    decomp = pd.read_csv(folder / "decomposition.csv")
    visibility = pd.read_csv(folder / "rating_visibility.csv")
    bounds = pd.read_csv(folder / "rating_bounds.csv")
    assert len(scale) == 4 * len(ENDPOINTS) * (len(BANDS)-1)
    assert set(scale.band) == set(BANDS[1:]) and scale.groupby(["city", "metric"]).band.nunique().eq(4).all()
    assert scale.groupby(["city", "metric"]).sample_sha256.nunique().eq(1).all()
    for field in ("coef_P", "ci_low", "ci_high"):
        expected = np.where(scale.metric.eq(PRICE), 100*np.expm1(scale[field]),
                            np.where(scale.metric.eq("low_4.7"), 100*scale[field], scale[field]))
        np.testing.assert_allclose(scale[f"display_{field}"], expected, atol=1e-11)
    check_multiple_testing(scale, "metric")
    anchors = pd.read_csv(BASE / "coefficients.csv")
    same = decomp.loc[decomp.component.eq("X")].merge(anchors.loc[anchors.covariate_spec.eq("X")
        & anchors.price_policy.eq("raw") & anchors.minimum_reviews.eq(0) & anchors.low_score_threshold.isna()],
        on=["city", "outcome"], validate="one_to_one", suffixes=("_new", "_old"))
    assert len(same) == 8 and same.sample_sha256_new.eq(same.sample_sha256_old).all()
    for field in ("coef_P", "se_P", "ci_low", "ci_high", "N_listings", "N_hosts"):
        np.testing.assert_allclose(same[f"{field}_new"], same[f"{field}_old"], atol=1e-12)
    components = decomp.pivot(index=["city", "outcome"], columns="component", values="coef_P")
    np.testing.assert_allclose(components.U_same_sample-components.X, components.U_minus_X, atol=1e-12)
    np.testing.assert_allclose(components[["neighbourhood_and_product", "physical", "amenities"]].sum(axis=1),
                               components.U_minus_X, atol=1e-12)
    assert visibility.observed_N.add(visibility.missing_N).eq(visibility.N_main).all()
    np.testing.assert_allclose(visibility.observed_N / visibility.N_main, visibility.observed_share)
    arms = visibility.pivot(index="city", columns="group")
    bounds = bounds.set_index("city").loc[arms.index]
    np.testing.assert_allclose(bounds.lower, arms.mean_lower.P-arms.mean_upper.S, atol=1e-12)
    np.testing.assert_allclose(bounds.upper, arms.mean_upper.P-arms.mean_lower.S, atol=1e-12)
    share = arms.observed_share
    mean = arms.observed_mean
    np.testing.assert_allclose(share.S*mean.S+(1-share.S)*bounds.mean_missing_S_to_equal, mean.P)
    np.testing.assert_allclose(share.P*mean.P+(1-share.P)*bounds.mean_missing_P_to_equal, mean.S)
    return scale, decomp, len(same), len(bounds)


def check_text(paths):
    folder = OUTPUT / "text"
    text = pd.read_csv(folder / "vocabulary_effects.csv")
    coverage = pd.read_csv(folder / "vocabulary_coverage.csv")
    assert len(text) == 16 and text.groupby(["window", "min_english_reviews"]).outcome.nunique().eq(4).all()
    deep = pd.read_csv(ROOT / "reports/deep_dive/text/text_effects.csv")
    windows = ["window", "min_english_reviews"]
    old = deep[windows + ["N_listings", "N_hosts", "N_classified_reviews", "sample_sha256"]].drop_duplicates()
    same = text.merge(old, on=windows, validate="many_to_one", suffixes=("_new", "_old"))
    for col in ("sample_sha256", "N_listings", "N_hosts"):
        assert same[f"{col}_new"].eq(same[f"{col}_old"]).all()
    assert same.N_reviews.eq(same.N_classified_reviews).all()
    language = pd.read_csv(E6_BASE.parent / "review_languages.csv")
    overall = coverage.loc[coverage.group.eq("all") & coverage.window.eq(365)]
    assert overall.N_reviews.eq(language.loc[language.language.eq("en"), "N"].sum()).all()
    assert coverage.with_word_N.le(coverage.N_reviews).all()
    assert coverage.average_adoption_pct.between(0, 100).all()
    col = ["window", "category"]
    full = coverage.loc[coverage.group.eq("all")].set_index(col)
    for count in ("N_reviews", "with_word_N"):
        np.testing.assert_array_equal(coverage.loc[coverage.group.ne("all")].groupby(col)[count].sum(),
                                      full[count].sort_index())
    label, index, split = (
        next(ROOT / path for path in paths if Path(path).name.startswith(prefix))
        for prefix in ("reconciled.csv", "annotation_index_private.csv", "holdout_")
    )
    fresh = validate_vocabulary(label, index, split)
    saved = pd.read_csv(folder / "vocabulary_validation.csv")
    pd.testing.assert_frame_equal(fresh, saved, check_dtype=False, atol=1e-12)
    check_multiple_testing(text, "experiment_id")
    return text, len(saved)


def main():
    verify_run(ROOT, BASE_ID)
    verify_run(ROOT, RUN)
    check_manifest("structured", "literature_structure.py")
    paths = check_manifest("text", "literature_reviews.py")
    check_manifest("figures", "literature_figures.py")
    scales, decomp, anchors, bounds = check_structured()
    text, diagnostics = check_text(paths)
    for frame in (scales, decomp, text):
        check_intervals(frame, load_analysis(ROOT)["statistics"]["ci_level"])
    charts = list((OUTPUT / "figures").glob("*.png"))
    assert len(charts) == 4 and all(path.stat().st_size > 20000 for path in charts)
    _scan_privacy(OUTPUT)
    audit = dict(status="verified", scale_estimates=len(scales), scale_passed=scales.status.eq("ok").sum().item(),
                 decomposition_rows=len(decomp), previous_x_anchors_verified=anchors, city_rating_bounds=bounds,
                 vocabulary_estimates=len(text), proxy_validation_rows=diagnostics, figures=len(charts))
    write_json(OUTPUT / "audit.json", audit)
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
