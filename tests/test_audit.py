import shutil
from pathlib import Path

import pandas as pd
import pytest
import yaml

from airbnbstudy.audit import audit_city
from airbnbstudy.config import source_path


def _fixture_root(tmp_path: Path) -> Path:
    config = tmp_path / "config"
    config.mkdir()
    shutil.copy(Path(__file__).resolve().parents[1] / "config/analysis.yml", config)
    metadata = {"cities": {"demo": {
        "snapshot_date": "2026-09-17", "currency": "GBP",
        "files": {"listings": "https://data.insideairbnb.com/mock/listings.csv.gz",
                  "reviews": "https://data.insideairbnb.com/mock/reviews.csv.gz"},
    }}}
    (config / "cities.yml").write_text(yaml.safe_dump(metadata), encoding="utf-8")
    return tmp_path


def test_audit_local_data_counts_and_missing(tmp_path):
    root = _fixture_root(tmp_path)
    folder = root / "data/raw/demo/2026-09-17"
    folder.mkdir(parents=True)
    pd.DataFrame({
        "id": ["1", "2", "3"], "host_id": ["h1", "h2", "h3"],
        "calculated_host_listings_count": ["1", "5", "2"],
        "room_type": ["Entire home/apt"] * 3,
        "minimum_nights": ["3", "2", "4"],
        "price": ["£100.0", "$200.00", None],
        "review_scores_rating": ["4.9", None, "4.6"],
    }).to_csv(folder / "listings.csv.gz", index=False, compression="gzip")
    quality, summary = audit_city("demo", root=root)
    result = pd.read_csv(summary).iloc[0]
    assert result["listings_source_rows"] == 3
    assert result["listings_main_S"] == 1
    assert result["listings_main_P"] == 1
    assert result["listings_main_M"] == 0
    assert result["listings_price_valid_main_P"] == 1
    assert (pd.read_csv(quality)["field"] == "review_scores_value").any()


def test_audit_needs_real_source(tmp_path):
    root = _fixture_root(tmp_path)
    with pytest.raises(FileNotFoundError, match="Missing official local file"):
        audit_city("demo", root=root)


def test_source_path_correct_structure(tmp_path):
    root = _fixture_root(tmp_path)
    assert source_path(root, "demo", "listings") == (
        root / "data/raw/demo/2026-09-17/listings.csv.gz"
    )


def test_audit_rejects_invalid_utf8_and_duplicate_or_empty_keys(tmp_path):
    import gzip

    root = _fixture_root(tmp_path)
    path = source_path(root, "demo", "listings")
    path.parent.mkdir(parents=True)
    for content, expected in (
        (b"id,host_id\n1,\xff\n", "Cannot decode"),
        (b"id,host_id\n1,x\n1,y\n", "Duplicate listing IDs"),
        (b"id,host_id\n,x\n", "Empty structural keys"),
        (b"id,host_id\n", "Empty CSV"),
    ):
        path.write_bytes(gzip.compress(content))
        with pytest.raises(ValueError, match=expected):
            audit_city("demo", root=root)
    assert not (root / "reports/shared/source_manifest.json").exists()


def test_review_language_audit_uses_snapshot_window(tmp_path, monkeypatch):
    root = _fixture_root(tmp_path)
    listings = source_path(root, "demo", "listings")
    listings.parent.mkdir(parents=True)
    pd.DataFrame({"id": ["1"], "calculated_host_listings_count": ["1"]}).to_csv(
        listings, index=False
    )
    reviews = source_path(root, "demo", "reviews")
    pd.DataFrame({
        "id": ["1", "2", "3", "4"],
        "listing_id": ["1", "1", "1", "1"],
        "date": ["2026-09-17", "2025-09-17", "2026-09-18", "2026-09-16"],
        "comments": ["This is a synthetic fixture", "outside", "future", ""],
    }).to_csv(reviews, index=False, date_format="%Y-%m-%d")
    monkeypatch.setattr("airbnbstudy.nlp.language", lambda text, seed: "en")
    audit_city("demo", root=root, review_language=True)
    coverage = pd.read_csv(root / "reports/shared/review_language_audit.csv")
    assert coverage.set_index(["host_scale", "language"]).N.to_dict() == {("S", "en"): 1}


def test_ambiguous_review_ids_quarantine_all_versions(tmp_path, monkeypatch):
    from airbnbstudy.transform import silver_reviews

    root = _fixture_root(tmp_path)
    listings = source_path(root, "demo", "listings")
    listings.parent.mkdir(parents=True)
    pd.DataFrame({"id": ["1", "2"], "calculated_host_listings_count": ["1", "5"]}).to_csv(
        listings, index=False
    )
    path = source_path(root, "demo", "reviews")
    pd.DataFrame({
        "id": ["shared", "valid", "shared"],
        "listing_id": ["1", "1", "2"],
        "date": ["2026-09-17"] * 3,
        "comments": ["Synthetic version A", "Synthetic valid review", "Synthetic version B"],
    }).to_csv(path, index=False)
    monkeypatch.setattr("airbnbstudy.audit.CHUNK_SIZE", 2)
    monkeypatch.setattr("airbnbstudy.transform.CHUNK_SIZE", 2)
    _, summary = audit_city("demo", root=root)
    record = pd.read_csv(summary).iloc[0]
    assert record.reviews_source_rows == 3
    assert record.reviews_quarantined_duplicate_ids == 1
    assert record.reviews_quarantined_duplicate_rows == 2
    assert record.reviews_recent_reviews_with_text == 1
    table = tmp_path / "silver_reviews.parquet"
    silver_reviews(path, table, "demo", "2026-09-17", 365)
    assert pd.read_parquet(table).review_id.tolist() == ["valid"]
