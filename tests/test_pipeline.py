"""Synthetic CLI fixtures. Every generated row is artificial."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from airbnbstudy.nlp import PATTERNS, rule_label

REPO = Path(__file__).resolve().parents[1]
SYNTHETIC_CITIES = {"demo_north": "GBP", "demo_south": "AUD"}


def cli(root, *args, expected=0):
    env = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
           "MPLCONFIGDIR": str(root / "mpl")}
    result = subprocess.run(
        [sys.executable, "-m", "airbnbstudy.cli", "--root", str(root), *args],
        text=True, capture_output=True, check=False, env=env,
    )
    assert result.returncode == expected, result.stdout + result.stderr
    return result.stdout.strip() if expected == 0 else result.stderr


def write_yaml(path, value):
    path.write_text(yaml.safe_dump(value), encoding="utf-8")


@pytest.fixture(scope="module")
def synthetic_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("synthetic-study")
    config = root / "config"
    config.mkdir()
    shutil.copy(REPO / "uv.lock", root)
    settings = yaml.safe_load((REPO / "config/analysis.yml").read_text())
    settings["quality_gates"].update({
        "min_listings_per_arm": 12, "min_hosts_per_arm": 3,
        "target_effective_sample_size_per_arm": 10,
    })
    settings["reviews"].update({"minimum_validation_class": 2, "annotation_per_arm": 24})
    write_yaml(config / "analysis.yml", settings)
    cities = {}
    for city_num, (city, currency) in enumerate(SYNTHETIC_CITIES.items()):
        snapshot = f"2026-09-{17 + city_num}"
        cities[city] = {
            "snapshot_date": snapshot, "currency": currency, "tier": "core", "dataset_kind": "synthetic",
            "files": {kind: f"https://data.insideairbnb.com/synthetic/{city}/{kind}.csv.gz"
                      for kind in ("listings", "reviews")},
        }
        rng = np.random.default_rng(101 + city_num)
        folder = root / "data/raw" / city / snapshot
        folder.mkdir(parents=True)
        listings, reviews = [], []
        for size in (1, 3, 5, 0):
            for i in range(48 if size in (1, 5) else 12):
                listing_id = str(size * 1000 + i)
                row = {
                    "id": listing_id, "host_id": f"{city}:{size}:{i if size == 1 else i // 4}",
                    "calculated_host_listings_count": size, "room_type": "Entire home/apt",
                    "minimum_nights": 2 if size else "malformed",
                    "price": f"${42 + i + rng.integers(4, 60)}" if size else "bogus",
                    "neighbourhood_cleansed": f"District {i % 2}", "property_type": "Entire home",
                    "accommodates": 2 + i % 3, "bedrooms": i % 4, "bathrooms_text": "1 bath",
                    "beds": 2 + i % 5, "amenities": '["Wifi", "Heating"]',
                    "number_of_reviews": 4 + i % 16, "host_response_rate": f"{90 + i % 10}%",
                    "host_is_superhost": "t" if i % 3 == 0 else "f", "instant_bookable": "f",
                }
                for metric in ("rating", "communication", "value", "cleanliness", "checkin", "accuracy",
                               "location"):
                    row[f"review_scores_{metric}"] = rng.uniform(4.15, 5) if size else "8"
                listings.append(row)
                text = ("The bathroom was extremely filthy and we felt quite disappointed by it."
                        if i % 2 else "The entire apartment was excellent and we enjoyed our visit.")
                reviews.extend([
                    {"id": f"{listing_id}r1", "listing_id": listing_id, "date": snapshot, "comments": text},
                    {"id": f"{listing_id}r2", "listing_id": listing_id, "date": snapshot, "comments": text},
                ])
        pd.DataFrame(listings).to_csv(folder / "listings.csv.gz", index=False)
        pd.DataFrame(reviews).to_csv(folder / "reviews.csv.gz", index=False)
    write_yaml(config / "cities.yml", {"cities": cities})
    write_yaml(config / "approved_cities.yml", {"cities": {}})
    return root


def test_synthetic_cli_all_phases(synthetic_root):
    root = synthetic_root
    assert "No frozen E0 cities" in cli(root, "run", "--synthetic", expected=2)
    assert "cached" in cli(root, "doctor")
    cli(root, "audit", "--all-core")
    shared = root / "reports/shared"
    records = json.loads((shared / "source_manifest.json").read_text())
    assert set(records) == set(SYNTHETIC_CITIES)
    assert "可行结果" in Path(cli(root, "select-cities")).read_text()
    quality = pd.read_csv(shared / "quality_report.csv")
    assert quality.loc[quality.field.eq("price"), "invalid_rows"].sum() == 24
    assert quality.loc[quality.field.eq("review_scores_rating"), "invalid_rows"].sum() == 24
    assert pd.read_csv(shared / "audit_summary.csv").listings_main_total.tolist() == [108, 108]
    frozen = {}
    for i, (city, record) in enumerate(records.items()):
        assert len(record["approved_outcome_candidates"]) == 8
        frozen[city] = {
            "role": "primary" if i == 0 else "secondary",
            "analysis_sha256": record["analysis_sha256"],
            "listings_sha256": record["listings"]["sha256"],
            "reviews_sha256": record["reviews"]["sha256"],
            "outcomes": record["approved_outcome_candidates"],
        }
        assert hashlib.sha256((root / record["listings"]["file"]).read_bytes()).hexdigest() == (
            frozen[city]["listings_sha256"]
        )
    write_yaml(root / "config/approved_cities.yml", {"cities": frozen})
    assert "Synthetic runs require" in cli(root, "run", expected=2)
    args = ("run", "--with-reviews", "--ml", "--choice", "--quantile", "--synthetic")
    output = Path(cli(root, *args))
    run = output.name
    assert output == Path(cli(root, *args))
    qa = json.loads(Path(cli(root, "qa", "--run-id", run, "--recompute")).read_text())
    assert qa["status"] == "verified" and qa["dataset_kind"] == "synthetic" and qa["recomputed"]
    coeff = pd.read_csv(output / "coefficients.csv")
    ok = coeff.loc[coeff.status.eq("ok")]
    assert set(ok.covariate_spec) == {"U", "L", "X", "O"}
    assert set(ok.experiment_id) == {"E3", "E4", "E5"}
    assert (ok.N_listings >= ok.N_hosts).all()
    assert ok.fdr_q_value.notna().sum() == 10
    assert pd.read_csv(output / "cross_city.csv").city.nunique() == 2
    assert (output / "member_A/report.md").is_file()
    assert (output / "member_B/report.md").is_file()
    assert (output / "demo_north/choice_scenarios.csv").is_file()
    quantiles = pd.read_csv(output / "demo_north/price_quantiles.csv")
    assert quantiles["quantile"].tolist() == [.25, .5, .75]
    assert quantiles.status.eq("ok").any()
    private = root / "data/processed" / run
    folds = pd.read_parquet(private / "ml_folds_private.parquet")
    assert folds.groupby(["outcome", "host_id"]).fold.nunique().max() == 1
    gold = pd.read_parquet(private / "demo_north/gold_listings_master.parquet")
    assert len(gold) == 120
    assert gold.n_recent_reviews.eq(2).all()

    key = root / "synthetic-key"
    key.write_bytes(b"synthetic key only" * 2)
    command = ("--run-id", run, "--city", "demo_north", "--key-file", str(key))
    sheets = Path(cli(root, "nlp-prepare", *command))
    double = pd.read_csv(sheets / "annotation_double_code_private.csv")
    reconciled = pd.read_csv(sheets / "annotation_blinded_private.csv")
    for frame in (double, reconciled):
        for label in PATTERNS:
            frame[label] = frame.text.str.contains("filthy").astype(int) if label == "dirty_room" else 0
    reconciled.to_csv(sheets / "reconciled.csv", index=False)
    double.to_csv(sheets / "coder_a.csv", index=False)
    double.to_csv(sheets / "coder_b.csv", index=False)
    nlp = Path(cli(root, "nlp-evaluate", *command, "--labels", str(sheets / "reconciled.csv"),
                   "--coder-a", str(sheets / "coder_a.csv"), "--coder-b", str(sheets / "coder_b.csv"),
                   "--annotation-source", "ai_assisted", "--language-workers", "2"))
    result = json.loads((nlp / "nlp_eval.json").read_text())
    assert result["status"] == "exploratory_ai_assisted"
    assert result["annotation_source"] == "ai_assisted"
    assert list(result["deployed_models"]) == ["dirty_room"]
    sample = pd.read_csv(nlp / "adjudicated_sample.csv")
    assert set(sample.host_scale) == {"P", "S"} and len(sample) == 2 * len(PATTERNS)
    assert (nlp / "topic_differences.csv").is_file()
    assert "text" not in pd.read_csv(nlp / "nlp_eval.csv").columns


def test_negation_baseline():
    assert rule_label("The room was filthy, but we liked the location.", "dirty_room")
    assert not rule_label("It was not filthy at all.", "dirty_room")
    assert not rule_label("There was no very loud noise.", "noise")
    assert rule_label("We could not get in.", "checkin_access_problem")
