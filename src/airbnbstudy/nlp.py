"""Local review annotation, validation and validated listing-level topic inference."""

import hashlib
import hmac
import html
import json
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from functools import partial
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import cohen_kappa_score, precision_recall_fscore_support
from sklearn.model_selection import GroupShuffleSplit

from .artifacts import run_output, write_csv, write_json
from .econometrics import fit, result_row
from .ingest import file_sha256
from .sample import common_strata, main_sample

PATTERNS = {
    "warmth_hospitality": r"warm welcome|welcoming host|wonderful hospitality",
    "personal_communication": r"quick replies|responsive host|great communication",
    "local_tips": r"local (?:tips|recommendations)|recommended restaurants",
    "flexible_help": r"flexible check.in|helped us with|extra help",
    "positive_value": r"great value|good value|worth every penny",
    "poor_communication": r"did not respond|never (?:replied|responded)|poor communication",
    "dirty_room": r"dirty (?:room|bathroom|sheets)|filthy|unclean",
    "checkin_access_problem": r"could not (?:check in|get in)|locked out|difficult check.in",
    "noise": r"very noisy|too noisy|loud noise|kept us awake",
    "unexpected_fees": r"unexpected (?:charge|fee)|hidden (?:charge|fee)",
    "listing_inaccurate": r"not as described|misleading (?:photos|listing)|inaccurate listing",
    "maintenance_issue": r"broken (?:shower|heater|lock)|leaking|did not work",
    "impersonal_service": r"impersonal service|automated replies|felt impersonal",
}


def clean_text(value: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", html.unescape(value)).split())


def language(text: str, seed: int) -> str:
    from langdetect import DetectorFactory, LangDetectException, detect

    DetectorFactory.seed = seed
    try:
        return detect(text) if text else "unknown"
    except LangDetectException:
        return "unknown"


def rule_label(text: str, label: str) -> bool:
    text = re.sub(r"n['’]t\b", " not", text.casefold())
    for match in re.finditer(PATTERNS[label], text):
        before = re.split(r"[.!?,;]|\bbut\b", text[:match.start()])[-1]
        context = re.findall(r"\b\w+\b", before)[-5:]
        after = text[match.end():].lstrip()
        if not set(context).intersection({"no", "not", "never", "without"}) and not re.match(
            r"(?:was|were|is)\s+(?:not|never)\b", after
        ):
            return True
    return False


def review_batches(path: Path, listings: pd.DataFrame, secret: bytes, config: dict, *,
                   detect_language: bool = True, language_executor=None):
    listing = listings.set_index("listing_id")[
        ["host_id", "host_scale", "review_scores_rating", "snapshot_date"]
    ]
    recent_keys = set()
    seed = config["random_seed"]
    review_table = pq.ParquetFile(path)
    for batch in review_table.iter_batches(
        columns=["listing_id", "review_id", "comments", "recent", "date"], batch_size=25000
    ):
        raw = batch.to_pandas()
        records = raw.loc[raw.recent & raw.comments.notna()].join(listing, on="listing_id", how="inner")
        rows = []
        for row in records.itertuples(index=False):
            text = clean_text(row.comments)
            duplicate = (row.listing_id, hashlib.sha256(text.casefold().encode()).digest())
            if not text or duplicate in recent_keys:
                continue
            recent_keys.add(duplicate)
            identifier = hmac.new(
                secret, f"{path.parent.name}:{row.snapshot_date}:{row.review_id}".encode(), "sha256"
            ).hexdigest()
            rows.append({"review_key": identifier, "listing_id": row.listing_id,
                         "host_id": row.host_id, "host_scale": row.host_scale, "text": text,
                         "length": len(text),
                         "age_days": (pd.Timestamp(row.snapshot_date) - row.date).days,
                         "listing_rating": row.review_scores_rating})
        if rows:
            frame = pd.DataFrame(rows)
            if not detect_language:
                frame["language"] = None
            elif language_executor is None:
                frame["language"] = [language(text, seed) for text in frame.text]
            else:
                detect = partial(language, seed=seed)
                frame["language"] = list(language_executor.map(detect, frame.text, chunksize=64))
            yield frame


def _paths(root: Path, run: str, city: str, key_file: Path):
    if not re.fullmatch(r"[0-9a-f]{20}", run) or not re.fullmatch(r"[a-z][a-z_]+", city):
        raise ValueError("Invalid run ID or city")
    run_path = root / "data/processed" / run
    if not (run_path / "run_manifest.json").exists():
        raise ValueError(f"Completed private run required: {run_path}")
    secret = key_file.read_bytes()
    if len(secret) < 32:
        raise ValueError("A local secret of at least 32 bytes is required")
    folder = run_path / city
    path = folder / "silver_reviews.parquet"
    if not path.is_file():
        raise FileNotFoundError(f"Missing private Silver review table: {path}; run with --with-reviews")
    return path, pd.read_parquet(folder / "gold_listings_master.parquet"), secret


def prepare(root: Path, run: str, city: str, key_file: Path, config: dict, vader: Path | None):
    path, listings, secret = _paths(root, run, city, key_file)
    analyzer = None
    if vader is not None:
        from nltk.sentiment.vader import SentimentIntensityAnalyzer

        analyzer = SentimentIntensityAnalyzer(lexicon_file=vader.resolve().as_uri())
    groups = Counter()
    candidates = []
    limit = config["reviews"]["annotation_per_arm"]
    allowed = config["reviews"]["language_priority"]
    main = main_sample(listings, config)
    main_ids = set(main.listing_id)
    for frame in review_batches(path, listings, secret, config):
        groups.update(frame.groupby(["host_scale", "language"]).size().to_dict())
        sample = frame.loc[
            frame.language.isin(allowed) & frame.host_scale.isin(["S", "P"])
            & frame.host_id.notna() & frame.listing_id.isin(main_ids)
        ].copy()
        sample["sentiment"] = sample.text.map(
            lambda t: np.sign(analyzer.polarity_scores(t)["compound"]) if analyzer
            else np.sign(sum(rule_label(t, label) for label in list(PATTERNS)[:5])
                         - sum(rule_label(t, label) for label in list(PATTERNS)[5:]))
        )
        sample["length_band"] = np.digitize(sample.length, [120, 350])
        sample["rating_band"] = np.digitize(sample.listing_rating.fillna(-1), [0, 4.5, 4.8])
        candidates.append(_stratified_head(sample, limit))
    if not candidates:
        raise ValueError("No nonempty linked reviews available to prepare")
    selected = _stratified_head(pd.concat(candidates), limit)
    bins = ["host_scale", "sentiment", "length_band", "rating_band"]
    selected["within_stratum"] = selected.groupby(bins).cumcount()
    selected = selected.sort_values(["within_stratum", "review_key"]).groupby("host_scale").head(limit)
    arms = selected.groupby("host_scale")
    if selected.host_scale.nunique() != 2 or arms.host_id.nunique().min() < 2:
        raise ValueError("Both S and P require annotatable reviews from multiple hosts")
    selected = arms.head(arms.size().min())
    destination = root / "data/interim" / run / city
    destination.mkdir(parents=True, exist_ok=True)
    write_csv(destination / "annotation_index_private.csv",
              selected[["review_key", "listing_id", "host_id", "host_scale", "text"]])
    blank_labels = {label: "" for label in PATTERNS}
    review_keys = selected.sort_values("review_key").review_key
    visible = selected.set_index("review_key").loc[review_keys].reset_index()
    write_csv(destination / "annotation_blinded_private.csv",
              visible[["review_key", "text"]].assign(**blank_labels))
    double_size = min(len(visible), max(2, round(len(visible) * .25)))
    write_csv(destination / "annotation_double_code_private.csv",
              visible[["review_key", "text"]].sample(n=double_size, random_state=config["random_seed"])
              .assign(**blank_labels))
    public = root / "reports/runs" / run / "nlp" / city
    write_csv(public / "review_languages.csv", pd.DataFrame([
        {"city": city, "snapshot_date": listings.snapshot_date.iloc[0], "host_scale": arm,
         "language": lang, "N": n} for (arm, lang), n in sorted(groups.items())
    ]))
    write_json(public / "annotation_design.json", {
        "N": len(selected), "counts_by_group": selected.host_scale.value_counts().to_dict(),
        "double_code_sample_N": double_size, "languages": allowed,
        "nltk_vader_lexicon_sha256": file_sha256(vader) if vader else None,
        "sampling_score": "VADER" if analyzer else "signed rule count",
        "langdetect_version": version("langdetect"), "snapshot_date": listings.snapshot_date.iloc[0],
        "run_id": run,
    })
    return destination


def _stratified_head(frame: pd.DataFrame, n: int) -> pd.DataFrame:
    strata = ["host_scale", "sentiment", "length_band", "rating_band"]
    return frame.sort_values("review_key").groupby(strata).head(n)


def _labels(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, dtype={"review_key": str}, keep_default_na=False)
    if frame.empty or frame.review_key.duplicated().any():
        raise ValueError(f"Annotation keys must be unique and nonempty: {path}")
    values = frame.set_index("review_key")[list(PATTERNS)]
    values = values.apply(pd.to_numeric, errors="coerce")
    if not values.isin([0, 1]).all().all():
        raise ValueError(f"Complete each label with 0 or 1: {path}")
    return values.astype(int)


def evaluate(root: Path, run: str, city: str, key_file: Path, config: dict, labels_path: Path,
             coder_a: Path, coder_b: Path, *, annotation_source: str = "human", language_workers: int = 1):
    if annotation_source not in ("human", "ai_assisted"):
        raise ValueError(f"Unknown annotation source: {annotation_source}")
    if language_workers < 1:
        raise ValueError("Language workers must be at least 1")
    path, listings, secret = _paths(root, run, city, key_file)
    private = root / "data/interim" / run / city
    indexed = pd.read_csv(private / "annotation_index_private.csv", dtype=str).set_index("review_key")
    labels, a, b = map(_labels, (labels_path, coder_a, coder_b))
    if set(labels.index) != set(indexed.index) or set(a.index) != set(b.index):
        raise ValueError("Reconciled labels must cover the selected corpus; both coders need the same subset")
    b = b.reindex(a.index)
    expected = set(pd.read_csv(private / "annotation_double_code_private.csv").review_key)
    if len(a) < 2 or set(a.index) != expected or not expected <= set(labels.index):
        raise ValueError("Both independent coders must complete the designated double-code sample")
    data = indexed.join(labels, validate="one_to_one")
    # Verify selected keys against the Silver corpus before evaluating annotation labels.
    unverified = set(indexed.index)
    for batch in review_batches(path, listings, secret, config, detect_language=False):
        seen = sorted(unverified.intersection(batch.review_key))
        columns = ["text", "listing_id", "host_id", "host_scale"]
        known = batch.set_index("review_key").loc[seen, columns]
        if not known.eq(indexed.loc[seen, columns]).all().all():
            raise ValueError("Selected annotation data differ from the private Silver corpus")
        unverified.difference_update(seen)
        if not unverified:
            break
    if unverified:
        raise ValueError("Annotation keys do not match this corpus and local secret")
    policy = config["reviews"]
    seed = config["random_seed"]
    train, test = next(GroupShuffleSplit(test_size=.30, random_state=seed).split(
        data, groups=data.host_id
    ))
    training, testing = data.iloc[train], data.iloc[test]
    assert set(training.host_id).isdisjoint(testing.host_id)
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=30000, sublinear_tf=True)
    train_x = vectorizer.fit_transform(training.text)
    test_x = vectorizer.transform(testing.text)
    metrics, models = [], {}
    for label in PATTERNS:
        rule = testing.text.map(lambda value, label=label: rule_label(value, label))
        predictions = {"negation-aware rules": rule}
        if training[label].nunique() == 2:
            model = LogisticRegression(max_iter=1000, random_state=seed).fit(train_x, training[label])
            predictions["TF-IDF logistic"] = model.predict_proba(test_x)[:, 1] >= .5
        for name, pred in predictions.items():
            precision, recall, f1, _ = precision_recall_fscore_support(
                testing[label], pred, average="binary", zero_division=0
            )
            support = int(testing[label].sum())
            agreement = a[label].eq(b[label]).mean()
            gates = {
                "validation_class_support": min(support, len(testing) - support)
                >= policy["minimum_validation_class"],
                "precision": precision >= policy["minimum_precision"],
                "F1": f1 >= policy["minimum_f1"],
                "coder_agreement": agreement >= policy["minimum_coder_agreement"],
            }
            failed_gates = [name for name, meets_gate in gates.items() if not meets_gate]
            passed = not failed_gates
            kappa = cohen_kappa_score(a[label], b[label]) if pd.concat([a[label], b[label]]).nunique() > 1 else None
            metrics.append({
                "label": label, "model": name, "annotation_source": annotation_source,
                "precision": precision, "recall": recall, "F1": f1,
                "validation_negatives": len(test) - support, "validation_positives": support, "validation_N": len(test), "training_N": len(train),
                "validation_hosts": testing.host_id.nunique(), "training_hosts": training.host_id.nunique(),
                "double_coded_N": len(a), "agreement": agreement, "kappa": kappa,
                "coder_a_positive": int(a[label].sum()), "coder_b_positive": int(b[label].sum()),
                "double_coded_both_positive": int((a[label].eq(1) & b[label].eq(1)).sum()),
                "label_positive_total": data[label].sum(), "passes": passed,
                "failed_gates": ", ".join(failed_gates), "threshold": .5,
            })
            # Prefer the fixed rule when it validates. The holdout remains separate from fitting.
            if passed and label not in models:
                models[label] = model if name == "TF-IDF logistic" else None
    label_hashes = [file_sha256(file) for file in (labels_path, coder_a, coder_b)]
    identity = {
        "annotations_sha256": label_hashes, "annotation_source": annotation_source,
        "analysis_sha256": file_sha256(root / "config/analysis.yml"),
        "nlp_code_sha256": file_sha256(Path(__file__)),
    }
    evaluation_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:20]
    destination = root / "reports/runs" / run / "nlp" / city / evaluation_id
    if (destination / "run_manifest.json").is_file():
        return destination
    with run_output(destination) as output:
        write_csv(output / "nlp_eval.csv", pd.DataFrame(metrics))
        by_group = data.groupby("host_scale")[list(PATTERNS)]
        positives = by_group.sum().reset_index()
        sample_summary = positives.melt(id_vars="host_scale", var_name="label", value_name="positive_N")
        group_sizes = data.groupby("host_scale").size()
        sample_summary["sample_N"] = sample_summary.host_scale.map(group_sizes)
        sample_summary["sample_share"] = sample_summary.positive_N / sample_summary.sample_N
        write_csv(output / "adjudicated_sample.csv", sample_summary.assign(annotation_source=annotation_source))
        write_csv(private / f"holdout_{evaluation_id}_private.csv",
                  data.assign(split=np.where(data.index.isin(testing.index), "test", "train"))
                  .reset_index()[["review_key", "split"]])
        if models:
            executor = ProcessPoolExecutor(max_workers=language_workers) if language_workers > 1 else nullcontext()
            with executor as language_executor:
                _score_topics(path, listings, secret, config, vectorizer, models, output, private,
                              evaluation_id, annotation_source, language_executor)
        status = "validated_topics" if models else "exploratory_only"
        if annotation_source == "ai_assisted":
            status = "exploratory_ai_assisted"
        write_json(output / "nlp_eval.json", {
            **identity, "status": status,
            "deployed_models": {label: "rules" if model is None else "TF-IDF logistic"
                                for label, model in models.items()},
            "sklearn_version": version("scikit-learn"),
            "languages": policy["language_priority"], "language_workers": language_workers,
        })
        artifacts = {item.name: file_sha256(item) for item in sorted(output.iterdir()) if item.is_file()}
        write_json(output / "run_manifest.json", {
            **identity, "run_id": run, "evaluation_id": evaluation_id, "city": city,
            "artifacts": artifacts,
        })
    return destination


def _score_topics(path, listings, secret, config, vectorizer, models, output, private,
                  evaluation_id, annotation_source, language_executor):
    totals = []
    for reviews in review_batches(path, listings, secret, config, language_executor=language_executor):
        reviews = reviews.loc[reviews.language.isin(config["reviews"]["language_priority"])].copy()
        if reviews.empty:
            continue
        matrix = vectorizer.transform(reviews.text)
        reviews["N_classified"] = 1
        for label, model in models.items():
            reviews[label] = (
                reviews.text.map(lambda text, label=label: rule_label(text, label)).astype(int)
                if model is None else (model.predict_proba(matrix)[:, 1] >= .5).astype(int)
            )
        measures = ["N_classified", "length", "age_days", *models]
        totals.append(reviews.groupby("listing_id")[measures].sum())
    if not totals:
        raise ValueError("Validated language selection has no records in the scoring corpus")
    aggregated = pd.concat(totals).groupby("listing_id").sum()
    for name in ("length", "age_days", *models):
        aggregated[f"fraction_{name}" if name in models else f"mean_{name}"] = (
            aggregated[name] / aggregated.N_classified
        )
    aggregated.reset_index().to_parquet(
        private / f"topics_{evaluation_id}_private.parquet", index=False
    )
    main = main_sample(listings, config)
    selected = main.dropna(subset=["host_id", "accommodates", "property_group"])
    selected = common_strata(selected.join(aggregated, on="listing_id").dropna(subset=["N_classified"]))
    rows = []
    for label in models:
        frame = selected.assign(y=selected[f"fraction_{label}"])
        row = result_row(frame, "E6", label, "raw", None, 0, "X", len(main))
        row["model"] = "rules" if models[label] is None else "TF-IDF logistic"
        row["N_classified_reviews"] = int(frame.N_classified.sum())
        try:
            row.update(fit(frame, "X", config), status="ok")
        except (ValueError, np.linalg.LinAlgError) as error:
            row.update(status="failed", error=str(error))
        rows.append(row)
    city, snapshot = listings.city.iloc[0], listings.snapshot_date.iloc[0]
    results = pd.DataFrame(rows).assign(city=city, snapshot_date=snapshot,
                                        annotation_source=annotation_source)
    write_csv(output / "topic_differences.csv", results)
    successful = results.loc[results.status.eq("ok")].copy()
    if not successful.empty:
        from .visualization import forest

        for name in ("coef_P", "ci_low", "ci_high"):
            successful[f"display_{name}"] = 100 * successful[name]
        successful["display_unit"] = "percentage points"
        manifest = json.loads((path.parents[1] / "run_manifest.json").read_text())
        title = "AI-assisted review themes (exploratory)" if annotation_source == "ai_assisted" else "Validated public-review themes"
        forest(successful.assign(plot_label=successful.outcome), output / "topics.png",
               f"{city} · {title}", manifest["source_label"],
               config["statistics"]["ci_level"])
