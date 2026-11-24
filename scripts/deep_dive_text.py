"""Review evidence extensions using frozen AI-assisted labels and local VADER."""

import json
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache, partial
from pathlib import Path

import nltk
import numpy as np
import pandas as pd
from deep_dive_structured import adjust, gate
from nltk.sentiment import SentimentIntensityAnalyzer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_curve, precision_recall_fscore_support
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import FeatureUnion, make_pipeline
from sklearn.svm import LinearSVC

from airbnbstudy.artifacts import run_output, write_csv, write_json
from airbnbstudy.config import load_analysis
from airbnbstudy.econometrics import fit, result_row
from airbnbstudy.ingest import file_sha256
from airbnbstudy.nlp import PATTERNS, language, review_batches, rule_label
from airbnbstudy.pipeline import verify_run
from airbnbstudy.sample import common_strata, main_sample

ROOT = Path(__file__).resolve().parents[1]
RUN = "171e72c3708d8d68fb17"
E6 = "e0013ab707f9564c9819"
BASE = ROOT / "reports/runs" / RUN / "nlp/sydney" / E6
PRIVATE = ROOT / "data/interim" / RUN / "sydney"
OUTPUT = ROOT / "reports/deep_dive/text"
LEXICON = ROOT / "data/external/vader_lexicon.txt"
LEXICON_SHA = "0aabac74cd95def2dbedc04ce55e39698d91113ffadb6d86b87dd337c4d2184d"
MODELS = ("balanced word logistic", "balanced word+char logistic", "balanced word+char linear SVM")


def estimator(name):
    word = TfidfVectorizer(ngram_range=(1, 2), max_features=25000, sublinear_tf=True)
    chars = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=35000,
                            min_df=2, sublinear_tf=True)
    features = word if name == MODELS[0] else FeatureUnion([("word", word), ("char", chars)])
    classifier = (LinearSVC(C=1, class_weight="balanced", random_state=20261121) if name == MODELS[2]
                  else LogisticRegression(C=1, class_weight="balanced", max_iter=1000))
    return make_pipeline(features, classifier)


def training_threshold(expected, scored, minimum_precision):
    precision, recall, threshold = precision_recall_curve(expected, scored)
    trials = pd.DataFrame(dict(precision=precision[:-1], recall=recall[:-1], threshold=threshold))
    trials = trials.loc[trials.precision.ge(minimum_precision) & trials.recall.gt(0)]
    if trials.empty:
        return None
    trials["F1"] = 2 * trials.precision * trials.recall / (trials.precision + trials.recall)
    return trials.sort_values(["F1", "precision", "threshold"], ascending=False).iloc[0]


def evaluate_candidates(data, base_metrics, policy):
    training, testing = (data.loc[data.split.eq(value)].reset_index(drop=True) for value in ("train", "test"))
    assert set(training.host_id).isdisjoint(testing.host_id)
    folds = list(GroupKFold(n_splits=4).split(training, groups=training.host_id))
    outputs, deployed = [], {}
    for label in PATTERNS:
        actual = testing[label]
        positive_n = int(actual.sum())
        agreement = base_metrics.loc[base_metrics.label.eq(label), "agreement"].iloc[0]
        rows = []
        for name in MODELS:
            row = dict(label=label, model=name, training_N=len(training), validation_N=len(testing),
                       validation_hosts=testing.host_id.nunique(), validation_positives=positive_n,
                       agreement=agreement, training_selected=False, passes=False, applied=False)
            rows.append(row)
            y = training[label]
            if any(y.iloc[train].nunique() != 2 for train, _ in folds):
                row.update(failed_gates="single-class training fold")
                continue
            oof = np.empty(len(training))
            for train, val in folds:
                assert set(training.host_id.iloc[train]).isdisjoint(training.host_id.iloc[val])
                model = estimator(name).fit(training.text.iloc[train], y.iloc[train])
                oof[val] = model.decision_function(training.text.iloc[val])
            selection = training_threshold(y, oof, policy["minimum_precision"])
            if selection is None:
                row.update(failed_gates="no inner threshold with qualifying precision")
            else:
                row.update(inner_F1=selection.F1, inner_precision=selection.precision, threshold=selection.threshold)
        candidates = [row for row in rows if "inner_F1" in row]
        chosen = max(candidates, key=lambda row: (row["inner_F1"], row["inner_precision"])) if candidates else None
        for row in candidates:
            row["training_selected"] = row is chosen
            model = estimator(row["model"]).fit(training.text, training[label])
            detected = model.decision_function(testing.text) >= row["threshold"]
            precision, recall, f1, _ = precision_recall_fscore_support(
                actual, detected, average="binary", zero_division=0
            )
            gates = {
                "holdout_support": min(positive_n, len(testing) - positive_n) >= policy["minimum_validation_class"],
                "precision": precision >= policy["minimum_precision"],
                "F1": f1 >= policy["minimum_f1"],
                "coder_agreement": agreement >= policy["minimum_coder_agreement"],
            }
            passed = all(gates.values())
            row.update(precision=precision, recall=recall, F1=f1, passes=passed,
                       failed_gates=", ".join(name for name, accepted in gates.items() if not accepted),
                       applied=passed and row is chosen)
            if row["applied"]:
                deployed[label] = (model, row["threshold"], row["model"])
        outputs.extend(rows)
    return pd.DataFrame(outputs), deployed


@lru_cache(maxsize=1)
def vader():
    nltk.data.path.insert(0, str(LEXICON.parent))
    return SentimentIntensityAnalyzer(lexicon_file="nltk:vader_lexicon.txt")


def signals(text, seed):
    code = language(text, seed)
    return code, vader().polarity_scores(text)["compound"] if code == "en" else None


def collect_corpus(path, listings, secret, config, prior_rules, deployed):
    totals = {365: [], 180: []}
    measures = ["N_classified", "mean_length", "mean_age_days", "vader_compound", "vader_negative"]
    measures += [f"rule__{label}" for label in prior_rules] + [f"learned__{label}" for label in deployed]
    with ProcessPoolExecutor(max_workers=6) as pool:
        signal = partial(signals, seed=config["random_seed"])
        for batch in review_batches(path, listings, secret, config, detect_language=False):
            results = list(pool.map(signal, batch.text, chunksize=64))
            lang, compound = zip(*results, strict=True)
            batch = batch.assign(language=lang, vader_compound=compound)
            batch = batch.loc[batch.language.eq("en")].copy()
            if batch.empty:
                continue
            batch["vader_negative"] = batch.vader_compound.le(-.05).astype(int)
            batch["N_classified"] = 1
            batch["mean_length"], batch["mean_age_days"] = batch.length, batch.age_days
            for label in prior_rules:
                batch[f"rule__{label}"] = batch.text.map(lambda text, label=label: rule_label(text, label)).astype(int)
            for label, (model, threshold, _) in deployed.items():
                batch[f"learned__{label}"] = (model.decision_function(batch.text) >= threshold).astype(int)
            for window in totals:
                eligible = batch.loc[batch.age_days.lt(window)]
                totals[window].append(eligible.groupby("listing_id")[measures].sum())
    return {window: pd.concat(files).groupby("listing_id").sum() for window, files in totals.items()}


def regress_text(listings, corpora, config, deployed):
    main = main_sample(listings, config)
    usable = main.dropna(subset=["host_id", "accommodates", "property_group"])
    results = []
    for window, totals in corpora.items():
        fields = totals.columns.drop(["N_classified", "mean_length", "mean_age_days"])
        aggregated = totals[["N_classified"]].join(totals.drop(columns="N_classified").div(totals.N_classified, axis=0))
        for minimum in (1, 5):
            available = usable.join(aggregated.loc[aggregated.N_classified.ge(minimum)], on="listing_id",
                                    validate="one_to_one")
            sample = common_strata(available.dropna(subset=["N_classified"]))
            for name in fields:
                source, _, topic = name.partition("__")
                if not topic:
                    source, topic = "VADER", name
                estimator_name = deployed[topic][2] if source == "learned" else source
                frame = sample.assign(y=sample[name])
                row = result_row(frame, "E6", topic, "raw", None, 0, "X", len(main))
                row.update(window=window, min_english_reviews=minimum, measurement=estimator_name,
                           N_classified_reviews=int(sample.N_classified.sum()), city="sydney",
                           snapshot_date=listings.snapshot_date.iloc[0], annotation_source="ai_assisted")
                unit = 1 if name == "vader_compound" else 100
                row["display_unit"] = "compound score" if unit == 1 else "percentage points"
                try:
                    gate(frame, main, config)
                    row.update(fit(frame, "X", config), status="ok")
                    for column in ("coef_P", "ci_low", "ci_high"):
                        row[f"display_{column}"] = unit * row[column]
                except (ValueError, FloatingPointError, np.linalg.LinAlgError) as error:
                    row.update(status="failed", error=str(error))
                results.append(row)
    return pd.DataFrame(results)


def main():
    verify_run(ROOT, RUN)
    assert file_sha256(LEXICON) == LEXICON_SHA
    config = load_analysis(ROOT)
    manifest = json.loads((BASE / "run_manifest.json").read_text())
    for name, checksum in manifest["artifacts"].items():
        assert file_sha256(BASE / name) == checksum
    label_files = [PRIVATE / "agent_annotation" / f for f in ("reconciled.csv", "coder_a.csv", "coder_b.csv")]
    assert [file_sha256(path) for path in label_files] == manifest["annotations_sha256"]
    data = pd.read_csv(PRIVATE / "annotation_index_private.csv", dtype=str).merge(
        pd.read_csv(label_files[0]), on="review_key", validate="one_to_one"
    ).merge(pd.read_csv(PRIVATE / f"holdout_{E6}_private.csv"), on="review_key", validate="one_to_one")
    assert len(data) == 350
    checks, deployed = evaluate_candidates(data, pd.read_csv(BASE / "nlp_eval.csv"), config["reviews"])
    print("Frozen-holdout comparison complete. Applied supplemental topics:", sorted(deployed), flush=True)
    cached = ROOT / "data/processed" / RUN / "sydney"
    listings = pd.read_parquet(cached / "gold_listings_master.parquet")
    secret = (ROOT / "data/interim/nlp-sydney-secret").read_bytes()
    prior_rules = json.loads((BASE / "nlp_eval.json").read_text())["deployed_models"]
    assert all(model == "rules" for model in prior_rules.values())
    corpora = collect_corpus(cached / "silver_reviews.parquet", listings, secret, config, prior_rules, deployed)
    language_counts = pd.read_csv(BASE.parent / "review_languages.csv")
    assert corpora[365].N_classified.sum() == language_counts.loc[language_counts.language.eq("en"), "N"].sum()
    effects = regress_text(listings, corpora, config, deployed)
    reference = pd.read_csv(BASE / "topic_differences.csv").set_index("outcome")
    original = effects.loc[effects.window.eq(365) & effects.min_english_reviews.eq(1)
                           & effects.measurement.eq("rule")].set_index("outcome").loc[reference.index]
    for field in ("N_listings", "N_hosts", "N_classified_reviews", "coef_P", "se_P"):
        np.testing.assert_allclose(original[field], reference[field], atol=1e-12)
    adjust(effects, ["measurement"])
    with run_output(OUTPUT) as dest:
        write_csv(dest / "classifier_checks.csv", checks)
        write_csv(dest / "text_effects.csv", effects)
        write_json(dest / "run_manifest.json", {
            "source_run": RUN, "annotation_run": E6, "annotation_source": "ai_assisted",
            "e6_manifest_sha256": file_sha256(BASE / "run_manifest.json"), "lexicon_sha256": LEXICON_SHA,
            "script_sha256": file_sha256(Path(__file__)), "nltk_version": nltk.__version__,
            "corpus_english_reviews": {days: int(table.N_classified.sum()) for days, table in corpora.items()},
            "artifacts": {f.name: file_sha256(f) for f in sorted(dest.glob("*.csv"))},
        })
    print(OUTPUT)


if __name__ == "__main__":
    main()
