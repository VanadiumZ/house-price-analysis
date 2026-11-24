"""Adapt Quattrone et al.'s review vocabulary measures to the frozen Sydney sample."""

import json
import math
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from deep_dive_structured import ROOT, adjust, gate
from deep_dive_text import BASE, E6, PRIVATE, RUN
from nltk.stem import SnowballStemmer
from sklearn.metrics import average_precision_score, precision_recall_fscore_support, roc_auc_score

from airbnbstudy.artifacts import run_output, write_csv, write_json
from airbnbstudy.config import load_analysis
from airbnbstudy.econometrics import fit, result_row
from airbnbstudy.ingest import file_sha256
from airbnbstudy.nlp import review_batches
from airbnbstudy.pipeline import verify_run
from airbnbstudy.sample import common_strata, main_sample

OUTPUT = ROOT / "reports/literature_extension/text"
# Frozen local vocabulary. Categories measure wording regardless of polarity.
WORDS = {
    "social": ("befriend bonding chatting considerate conversation cordial farewell friendship "
               "generous gracious kindness laughter personable sociable thoughtful warmth"),
    "conduct": ("access automated arrival checkin checkout directions instructions keypad keys lockbox "
                "message prompt punctual recommendations replies reservation respond schedule service"),
    "property": ("balcony bathroom bedding bedroom carpet dishwasher furnishings hallway heater "
                 "kitchen laundry mattress shower sofa stovetop terrace towels ventilation"),
    "location": ("airport beach central convenient downtown landmark metro neighbourhood parking "
                 "railway restaurants station street suburb supermarket transit waterfront"),
}
TOKEN = re.compile(r"[^\W\d_]+", re.UNICODE)
WINDOWS = (365, 180)
MINIMUMS = (1, 5)
STEMMER = SnowballStemmer("english")
stem = lru_cache(maxsize=50000)(STEMMER.stem)
LEXICON = {category: {stem(word) for word in words.split()} for category, words in WORDS.items()}
PROXIES = {
    "social": ("warmth_hospitality",),
    "conduct": ("personal_communication", "poor_communication", "checkin_access_problem"),
    "property": ("dirty_room", "maintenance_issue"),
}


def adoption(text):
    frequencies = Counter(stem(word) for word in TOKEN.findall(text.casefold()))
    weights = {word: 1 + math.log(count) for word, count in frequencies.items()}
    denominator = sum(weights.values())
    return [100 * sum(value for word, value in weights.items() if word in vocab) / denominator
            if denominator else 0.0 for vocab in LEXICON.values()]


def validate_vocabulary(annotation_path, index_path, split_path):
    indexed = pd.read_csv(index_path, dtype=str)
    labels = pd.read_csv(annotation_path)
    split = pd.read_csv(split_path)
    annotated = indexed.merge(labels, on="review_key", validate="one_to_one").merge(
        split, on="review_key", validate="one_to_one"
    )
    assert len(annotated) == 350
    train = annotated.loc[annotated.split.eq("train")]
    held_out = annotated.loc[annotated.split.eq("test")]
    assert len(held_out) == 118 and set(train.host_id).isdisjoint(held_out.host_id)
    scores = pd.DataFrame(held_out.text.map(adoption).tolist(), columns=WORDS, index=held_out.index)
    rows = []
    for category, columns in PROXIES.items():
        for arm, block in [("all", held_out), *held_out.groupby("host_scale")]:
            truth = block.loc[:, list(columns)].any(axis=1)
            score = scores.loc[block.index, category]
            precision, recall, f1, _ = precision_recall_fscore_support(
                truth, score.gt(0), average="binary", zero_division=0
            )
            rows.append(dict(category=category, proxy_labels="+".join(columns), group=arm, N=len(block),
                             N_hosts=block.host_id.nunique(), positives=int(truth.sum()), positive_share=truth.mean(),
                             auc=roc_auc_score(truth, score) if truth.nunique() == 2 else np.nan,
                             average_precision=average_precision_score(truth, score) if truth.any() else np.nan,
                             any_match_precision=precision, any_match_recall=recall, any_match_f1=f1))
    return pd.DataFrame(rows)


def collect(listings, config):
    cached = ROOT / "data/processed" / RUN / "sydney"
    secret = (ROOT / "data/interim/nlp-sydney-secret").read_bytes()
    batches = []
    with ProcessPoolExecutor(max_workers=6) as pool:
        for batch in review_batches(cached / "silver_reviews.parquet", listings, secret, config,
                                    language_executor=pool):
            english = batch.loc[batch.language.eq("en"),
                                ["listing_id", "host_scale", "age_days", "length", "text"]].reset_index(drop=True)
            scores = list(pool.map(adoption, english.pop("text"), chunksize=64))
            batches.append(english.join(pd.DataFrame(scores, columns=WORDS)))
    return pd.concat(batches, ignore_index=True)


def analyze(words, listings, config):
    main = main_sample(listings, config)
    usable = main.dropna(subset=["host_id", "accommodates", "property_group"])
    effects, coverage = [], []
    for days in WINDOWS:
        reviews = words.loc[words.age_days.lt(days)]
        for group, frame in [("all", reviews), *reviews.groupby("host_scale")]:
            for category in WORDS:
                values = frame[category]
                coverage.append(dict(window=days, group=group, category=category, N_reviews=len(frame),
                                     with_word_N=values.gt(0).sum(), average_adoption_pct=values.mean()))
        grouped = reviews.groupby("listing_id")
        means = grouped[["length", "age_days", *WORDS]].mean().rename(
            columns={"length": "mean_length", "age_days": "mean_age_days"}
        )
        means["N_english"] = grouped.size()
        for minimum in MINIMUMS:
            pool = usable.join(means.loc[means.N_english.ge(minimum)], on="listing_id", validate="one_to_one")
            sample = common_strata(pool.dropna(subset=["N_english"]))
            for category in WORDS:
                frame = sample.assign(y=sample[category])
                row = result_row(frame, "E6L", category, "raw", None, 0, "X", len(main))
                row.update(city="sydney", snapshot_date=listings.snapshot_date.iloc[0], window=days,
                           min_english_reviews=minimum, N_reviews=int(sample.N_english.sum()),
                           unit="percentage points of weighted vocabulary")
                try:
                    gate(frame, main, config)
                    row.update(fit(frame, "X", config), status="ok")
                except (ValueError, FloatingPointError, np.linalg.LinAlgError) as error:
                    row.update(status="failed", error=str(error))
                effects.append(row)
    table = pd.DataFrame(effects)
    adjust(table, ["experiment_id"])
    return table, pd.DataFrame(coverage)


def main():
    base_manifest = verify_run(ROOT, RUN).parent / "run_manifest.json"
    config_path = ROOT / "config/analysis.yml"
    configs = load_analysis(ROOT)
    e6_manifest = BASE / "run_manifest.json"
    manifest = json.loads(e6_manifest.read_text())
    label_path = PRIVATE / "agent_annotation/reconciled.csv"
    index_path = PRIVATE / "annotation_index_private.csv"
    split_path = PRIVATE / f"holdout_{E6}_private.csv"
    assert file_sha256(label_path) == manifest["annotations_sha256"][0]
    checks = validate_vocabulary(label_path, index_path, split_path)
    cached = ROOT / "data/processed" / RUN / "sydney/gold_listings_master.parquet"
    listings = pd.read_parquet(cached)
    assert listings.listing_id.is_unique
    words = collect(listings, configs)
    previous = pd.read_csv(BASE.parent / "review_languages.csv")
    assert len(words) == previous.loc[previous.language.eq("en"), "N"].sum()
    effects, coverage = analyze(words, listings, configs)
    with run_output(OUTPUT) as dest:
        for name, table in (("vocabulary_effects", effects), ("vocabulary_coverage", coverage),
                            ("vocabulary_validation", checks)):
            write_csv(dest / f"{name}.csv", table)
        write_json(dest / "run_manifest.json", {
            "source_run": RUN, "e6_run": E6, "vocabulary_source": "fixed project adaptation",
            "token_stemming": "NLTK English Snowball", "category_stem_counts": {k: len(v) for k, v in LEXICON.items()},
            "input_hashes": {str(path.relative_to(ROOT)): file_sha256(path) for path in
                             (base_manifest, config_path, e6_manifest, label_path, index_path, split_path)},
            "script_sha256": file_sha256(Path(__file__)),
            "artifacts": {p.name: file_sha256(p) for p in sorted(dest.glob("*.csv"))},
        })
    print(OUTPUT, flush=True)


if __name__ == "__main__":
    main()
