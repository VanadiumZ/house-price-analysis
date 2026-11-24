"""Check plotted evidence against frozen sources and review-validation predictions."""

import json

import numpy as np
import pandas as pd
from deep_dive_structured import BASE_ID, ROOT
from deep_dive_text import BASE as E6_BASE
from deep_dive_text import E6, LEXICON, PRIVATE, estimator
from scipy.stats import t
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from statsmodels.stats.multitest import multipletests

from airbnbstudy.artifacts import write_csv, write_json
from airbnbstudy.config import load_analysis
from airbnbstudy.ingest import file_sha256
from airbnbstudy.pipeline import _scan_privacy, verify_run

OUTPUT = ROOT / "reports/deep_dive"


def check_manifest(name):
    path = OUTPUT / name
    manifest = json.loads((path / "run_manifest.json").read_text())
    for file, expected in manifest["artifacts"].items():
        assert file_sha256(path / file) == expected
    return manifest


def check_fits(table, confidence=.95):
    ok = table.loc[table.status.eq("ok")]
    assert table.loc[~table.status.eq("ok"), "coef_P"].isna().all()
    margin = ok.se_P * t.ppf((1 + confidence) / 2, ok.N_hosts - 1)
    np.testing.assert_allclose(ok.ci_low, ok.coef_P - margin, atol=1e-12)
    np.testing.assert_allclose(ok.ci_high, ok.coef_P + margin, atol=1e-12)
    factor = np.where(ok.display_unit.eq("percentage points"), 100, 1)
    for key in ("coef_P", "ci_low", "ci_high"):
        display = (ok[key] * factor).where(~ok.display_unit.eq("percent price contrast"), 100 * np.expm1(ok[key]))
        np.testing.assert_allclose(display, ok[f"display_{key}"], atol=1e-11)
    return len(ok)


def check_multiple_testing(table, categories):
    for _, family in table.groupby(categories):
        ok = family.status.eq("ok")
        expected = multipletests(family.p_value.fillna(1), method="fdr_bh")[1]
        np.testing.assert_allclose(family.exploratory_q[ok], expected[ok], atol=1e-12)
        assert family.exploratory_q[~ok].isna().all()


def check_text_models(table, config):
    labels = pd.read_csv(PRIVATE / "agent_annotation/reconciled.csv")
    index = pd.read_csv(PRIVATE / "annotation_index_private.csv", dtype=str)
    role = pd.read_csv(PRIVATE / f"holdout_{E6}_private.csv")
    tagged = index.merge(labels, on="review_key", validate="one_to_one").merge(
        role, on="review_key", validate="one_to_one"
    )
    training, testing = (tagged.loc[tagged.split.eq(split)] for split in ("train", "test"))
    assert len(tagged) == 350 and testing.host_id.nunique() == 79
    assert set(training.host_id).isdisjoint(testing.host_id)
    rows = []
    for result in table.loc[table.applied].itertuples():
        model = estimator(result.model).fit(training.text, training[result.label])
        detected = model.decision_function(testing.text) >= result.threshold
        precision, recall, f1, _ = precision_recall_fscore_support(
            testing[result.label], detected, average="binary", zero_division=0
        )
        np.testing.assert_allclose([precision, recall, f1], [result.precision, result.recall, result.F1])
        assert result.training_selected and result.passes
        assert min(result.validation_positives, result.validation_N - result.validation_positives) >= (
            config["reviews"]["minimum_validation_class"]
        )
        assert result.precision >= config["reviews"]["minimum_precision"]
        assert result.F1 >= config["reviews"]["minimum_f1"]
        assert result.agreement >= config["reviews"]["minimum_coder_agreement"]
        for group, sample in testing.assign(detected=detected).groupby("host_scale"):
            tn, fp, fn, tp = confusion_matrix(sample[result.label], sample.detected, labels=[0, 1]).ravel()
            rows.append(dict(topic=result.label, model=result.model, host_scale=group, validation_N=len(sample),
                             true_positive=int(tp), false_positive=int(fp), true_negative=int(tn),
                             false_negative=int(fn)))
    write_csv(OUTPUT / "validation_by_group.csv", pd.DataFrame(rows))
    return len(rows)


def main():
    base = verify_run(ROOT, BASE_ID)
    settings = load_analysis(ROOT)
    tables = {name: check_manifest(name) for name in ("structured", "text", "figures")}
    for name, manifest in tables.items():
        assert manifest["script_sha256"] == file_sha256(ROOT / f"scripts/deep_dive_{name}.py")
    assert tables["structured"]["base_run"] == BASE_ID
    assert tables["structured"]["source_manifest_sha256"] == file_sha256(base.parent / "run_manifest.json")
    assert tables["structured"]["analysis_sha256"] == file_sha256(ROOT / "config/analysis.yml")
    assert tables["text"]["lexicon_sha256"] == file_sha256(LEXICON)
    for path, expected in tables["figures"]["inputs"].items():
        assert file_sha256(ROOT / path) == expected
    e6_manifest = E6_BASE / "run_manifest.json"
    assert tables["text"]["e6_manifest_sha256"] == file_sha256(e6_manifest)
    verify_run(ROOT, tables["text"]["source_run"])
    e6_source = json.loads(e6_manifest.read_text())
    for name, expected in e6_source["artifacts"].items():
        assert file_sha256(E6_BASE / name) == expected
    label_files = [PRIVATE / "agent_annotation" / name for name in ("reconciled.csv", "coder_a.csv", "coder_b.csv")]
    assert [file_sha256(path) for path in label_files] == e6_source["annotations_sha256"]
    s = pd.read_csv(OUTPUT / "structured/sensitivity.csv")
    assert s.groupby(["family", "variant", "metric"]).city.nunique().eq(4).all()
    assert len(s) == 448
    joint = pd.read_csv(OUTPUT / "structured/same_sample_tradeoff.csv")
    assert joint.groupby("city").sample_sha256.nunique().eq(1).all()
    d = pd.read_csv(OUTPUT / "structured/score_dispersion_effects.csv")
    base_effects = pd.read_csv(base.parent / "coefficients.csv")
    key = ["city", "outcome", "experiment_id"]
    baseline = s.loc[s.family.eq("baseline")]
    matched = baseline.merge(
        base_effects.loc[base_effects.covariate_spec.eq("X") & base_effects.price_policy.eq("raw")
                         & base_effects.minimum_reviews.eq(0)
                         & (base_effects.low_score_threshold.isna() | base_effects.low_score_threshold.eq(4.7))],
        on=key, validate="one_to_one", suffixes=("_new", "_old"),
    )
    assert len(matched) == len(baseline) == 32
    for field in ("coef_P", "se_P", "ci_low", "ci_high", "N_listings", "N_hosts"):
        np.testing.assert_allclose(matched[f"{field}_new"], matched[f"{field}_old"], atol=1e-12)
    assert matched.sample_sha256_new.eq(matched.sample_sha256_old).all()
    text = pd.read_csv(OUTPUT / "text/text_effects.csv")
    assert text.groupby(["measurement", "outcome"]).size().eq(4).all()
    original_topics = pd.read_csv(E6_BASE / "topic_differences.csv").set_index("outcome")
    matched_topics = text.loc[text.window.eq(365) & text.min_english_reviews.eq(1) & text.measurement.eq("rule")]
    matched_topics = matched_topics.set_index("outcome").loc[original_topics.index]
    for column in ("coef_P", "se_P", "N_listings", "N_hosts", "N_classified_reviews"):
        np.testing.assert_allclose(matched_topics[column], original_topics[column], atol=1e-12)
    for table, categories in ((s, ["family", "metric"]), (d, "metric"), (text, "measurement")):
        check_multiple_testing(table, categories)
    combined = pd.read_csv(OUTPUT / "text/classifier_checks.csv")
    assert len(combined) == 39
    images = list((OUTPUT / "figures").glob("*.png"))
    assert len(images) == 15
    assert all(p.stat().st_size > 20000 for p in images)
    _scan_privacy(OUTPUT)
    audited = {name: check_fits(table) for name, table in (
        ("sensitivity", s), ("same_sample_tradeoff", joint), ("dispersion", d), ("text", text)
    )}
    result = {"status": "verified", "base_run": BASE_ID, "audited_estimates": audited,
              "old_structural_anchors_verified": len(matched), "old_text_anchors_verified": len(matched_topics),
              "new_classifier_attempts": len(combined),
              "model_group_diagnostics": check_text_models(combined, settings), "figures": len(images)}
    write_json(OUTPUT / "audit.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
