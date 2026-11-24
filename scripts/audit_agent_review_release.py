"""Audit an AI-assisted E6 run and publish aggregate subgroup diagnostics."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t
from sklearn.metrics import confusion_matrix
from statsmodels.stats.multitest import multipletests

from airbnbstudy.artifacts import write_csv, write_json
from airbnbstudy.config import load_analysis
from airbnbstudy.econometrics import design
from airbnbstudy.ingest import file_sha256
from airbnbstudy.nlp import rule_label
from airbnbstudy.sample import common_strata, main_sample


def audit(output: Path, root: Path) -> dict:
    manifest = json.loads((output / "run_manifest.json").read_text())
    metadata = json.loads((output / "nlp_eval.json").read_text())
    assert manifest["annotation_source"] == metadata["annotation_source"] == "ai_assisted"
    for filename, digest in manifest["artifacts"].items():
        assert file_sha256(output / filename) == digest, f"Artifact checksum failed: {filename}"

    run, city, evaluation = (manifest[key] for key in ("run_id", "city", "evaluation_id"))
    private = root / "data/interim" / run / city
    work = private / "agent_annotation"
    labels_path, a_path, b_path = (work / name for name in ("reconciled.csv", "coder_a.csv", "coder_b.csv"))
    assert [file_sha256(path) for path in (labels_path, a_path, b_path)] == manifest["annotations_sha256"]
    design_record = json.loads((output.parent / "annotation_design.json").read_text())
    labels = pd.read_csv(labels_path).set_index("review_key")
    coder_a, coder_b = (pd.read_csv(path).set_index("review_key") for path in (a_path, b_path))
    assert coder_a.index.is_unique and coder_b.index.is_unique
    double = pd.read_csv(private / "annotation_double_code_private.csv", usecols=["review_key"])
    assert set(coder_a.index) == set(coder_b.index) == set(double.review_key)
    assert len(coder_a) == design_record["double_code_sample_N"] and len(labels) == design_record["N"]
    disagreement = coder_a.ne(coder_b.reindex(coder_a.index))

    indexed = pd.read_csv(private / "annotation_index_private.csv", dtype=str).set_index("review_key")
    split = pd.read_csv(private / f"holdout_{evaluation}_private.csv").set_index("review_key")
    assert indexed.index.is_unique and labels.index.is_unique and split.index.is_unique
    assert set(indexed.index) == set(labels.index) == set(split.index)
    data = indexed.join(labels, validate="one_to_one").join(split, validate="one_to_one")
    assert data.groupby("host_id").split.nunique().eq(1).all()
    assert data.host_scale.value_counts().to_dict() == design_record["counts_by_group"]
    for row in pd.read_csv(output / "adjudicated_sample.csv").itertuples():
        arm = data.loc[data.host_scale.eq(row.host_scale)]
        assert len(arm) == row.sample_N and arm[row.label].sum() == row.positive_N

    summary = {
        "run_id": run, "evaluation_id": evaluation, "annotation_source": "ai_assisted",
        "blinded_rows": len(labels), "double_coded_rows": len(coder_a),
        "rows_with_disputes": int(disagreement.any(axis=1).sum()),
        "binary_label_disputes": int(disagreement.sum().sum()),
        "validation_reviews": int(data.split.eq("test").sum()),
        "validation_hosts": int(data.loc[data.split.eq("test"), "host_id"].nunique()),
        "qualified_topics": sorted(metadata["deployed_models"]), "status": "verified",
    }
    results_path = output / "topic_differences.csv"
    results = pd.read_csv(results_path) if results_path.is_file() else pd.DataFrame()
    if not results.empty:
        assert results.annotation_source.eq("ai_assisted").all()
        assert set(results.outcome) == set(metadata["deployed_models"])
        metrics = pd.read_csv(output / "nlp_eval.csv")
        holdout = data.loc[data.split.eq("test")]
        diagnostics = []
        for label in summary["qualified_topics"]:
            model = metadata["deployed_models"][label]
            if model != "rules":
                continue
            baseline = metrics.loc[metrics.label.eq(label) & metrics.model.eq("negation-aware rules")].iloc[0]
            assert baseline.passes and baseline.validation_positives == holdout[label].sum()
            for group, rows in holdout.groupby("host_scale"):
                predicted = rows.text.map(lambda value, label=label: rule_label(value, label))
                tn, fp, fn, tp = confusion_matrix(rows[label], predicted, labels=[0, 1]).ravel()
                diagnostics.append({
                    "topic": label, "host_scale": group, "validation_N": len(rows),
                    "reference_positive_N": int(tp + fn), "true_positive_N": int(tp),
                    "false_positive_N": int(fp), "true_negative_N": int(tn), "false_negative_N": int(fn),
                    "precision": tp / (tp + fp) if tp + fp else None,
                    "recall": tp / (tp + fn) if tp + fn else None,
                })
        write_csv(root / "reports/shared/e6_validation_by_group.csv", pd.DataFrame(diagnostics))
        config = load_analysis(root)
        aggregated = pd.read_parquet(private / f"topics_{evaluation}_private.parquet").set_index("listing_id")
        language = pd.read_csv(output.parent / "review_languages.csv")
        english_n = language.loc[language.language.eq("en"), "N"].sum()
        assert aggregated.N_classified.sum() == english_n
        master = pd.read_parquet(root / "data/processed" / run / city / "gold_listings_master.parquet")
        population = main_sample(master, config).dropna(subset=["host_id", "accommodates", "property_group"])
        sample = common_strata(population.join(aggregated, on="listing_id").dropna(subset=["N_classified"]))
        fits = results.loc[results.status.eq("ok")].copy()
        for result in fits.itertuples():
            y = sample[f"fraction_{result.outcome}"].to_numpy()
            x = design(sample, "X")
            nuisance = x.drop(columns="P").to_numpy()
            treatment = x.P.to_numpy()
            residual = treatment - nuisance @ np.linalg.lstsq(nuisance, treatment, rcond=None)[0]
            errors = y - x.to_numpy() @ np.linalg.lstsq(x, y, rcond=None)[0]
            sq_norm = residual @ residual
            beta = residual @ y / sq_norm
            cluster_score = pd.Series(residual * errors, index=sample.index).groupby(sample.host_id).sum()
            n, k = x.shape
            hosts = len(cluster_score)
            se = np.sqrt(cluster_score.pow(2).sum() * hosts / (hosts - 1) * (n - 1) / (n - k)) / sq_norm
            interval = t.ppf((1 + config["statistics"]["ci_level"]) / 2, hosts - 1) * se
            assert result.N_listings == n and result.N_hosts == hosts
            assert result.N_classified_reviews == sample.N_classified.sum()
            np.testing.assert_allclose(
                [result.coef_P, result.se_P, result.ci_low, result.ci_high],
                [beta, se, beta - interval, beta + interval], rtol=1e-7, atol=1e-12,
            )
        correction = pd.DataFrame({"outcome": results.outcome, "exploratory_q": multipletests(
            results.p_value.fillna(1.), method="fdr_bh"
        )[1]})
        write_csv(root / "reports/shared/e6_exploratory_bh.csv", correction)
        summary.update({"eligible_english_corpus_reviews": int(english_n),
                        "adjusted_topics_verified": len(fits),
                        "analysis_listings": len(sample), "analysis_hosts": sample.host_id.nunique(),
                        "analysis_reviews": int(sample.N_classified.sum())})

    write_json(root / "reports/shared/e6_agent_audit.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.output.resolve(), Path(__file__).resolve().parents[1]), indent=2))
