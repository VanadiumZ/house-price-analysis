import pandas as pd
import pytest

from airbnbstudy.transform import join_listing_aggregates


def _base():
    return pd.DataFrame({
        "city": ["london", "london"],
        "snapshot_date": ["2026-09-17"] * 2,
        "listing_id": ["11", "12"],
        "price_local": [110.0, 90.0],
    })


def test_safe_join_preserves_rows():
    reviews = pd.DataFrame({
        "city": ["london"], "snapshot_date": ["2026-09-17"],
        "listing_id": ["11"], "n_recent_reviews": [3],
    })
    result = join_listing_aggregates(_base(), reviews)
    assert len(result) == 2
    assert result.loc[0, "n_recent_reviews"] == 3
    assert pd.isna(result.loc[1, "n_recent_reviews"])


def test_prevent_review_fanout():
    reviews = pd.DataFrame({
        "city": ["london", "london"],
        "snapshot_date": ["2026-09-17", "2026-09-17"],
        "listing_id": ["11", "11"], "n_recent_reviews": [2, 3],
    })
    with pytest.raises(ValueError, match="duplicate keys"):
        join_listing_aggregates(_base(), reviews)
