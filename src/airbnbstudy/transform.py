"""Silver and Gold tables. Private raw columns stay in the data directory."""

import ast
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .audit import CHUNK_SIZE, duplicate_review_ids, read_csv, require_keys, review_fields
from .sample import KEY, RATINGS, clean_string, column, numeric, validated_fields

AMENITIES = {
    "wifi": ("wifi", "wi-fi"),
    "kitchen": ("kitchen",),
    "washer": ("washer", "washing machine"),
    "dryer": ("dryer",),
    "air_conditioning": ("air conditioning",),
    "heating": ("heating",),
    "parking": ("free parking", "paid parking"),
    "workspace": ("dedicated workspace",),
    "elevator": ("elevator",),
    "self_checkin": ("self check-in",),
}
# Self check-in is a potentially scale-dependent service process.
PHYSICAL_AMENITIES = [f"amenity_{name}" for name in AMENITIES if name != "self_checkin"]


def parse_amenities(value: str) -> set[str] | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        entries = json.loads(value)
    except ValueError:
        try:
            entries = ast.literal_eval(value)
        except (ValueError, SyntaxError, RecursionError):
            return None
    if not isinstance(entries, list) or not all(isinstance(entry, str) for entry in entries):
        return None
    return {item.casefold().strip() for item in entries}


def property_group(values: pd.Series) -> pd.Series:
    # First match wins. The raw property_type remains available for the audit.
    groups = pd.Series("other", index=values.index, dtype="string").mask(values.isna())
    for pattern, name in (
        (r"serviced apartment|aparthotel", "serviced"),
        (r"hotel|hostel|resort", "hotel"),
        (r"rental unit|condo|loft|apartment", "apartment"),
        (r"home|townhouse|villa|bungalow|cottage|cabin", "house"),
        (r"guesthouse|guest suite", "guest"),
    ):
        groups = groups.mask(groups.eq("other") & values.str.contains(pattern, case=False, na=False),
                             name)
    return groups


def silver_listings(path: Path, city: str, meta: dict) -> pd.DataFrame:
    raw = next(read_csv(path))
    ids = require_keys(raw, ("id",), path)
    if ids.id.duplicated().any():
        raise ValueError(f"Duplicate listing IDs: {path}")
    frame = raw.copy().assign(
        city=city, snapshot_date=meta["snapshot_date"], currency=meta["currency"],
        listing_id=ids.id,
    )
    parsed = validated_fields(raw)
    changes = ("host_id", "room_type", "minimum_nights", "neighbourhood_cleansed", "property_type",
               "accommodates", "bedrooms", "beds", "bathrooms", "number_of_reviews", *RATINGS)
    for name in changes:
        frame[f"{name}_raw"] = column(raw, name)
        frame[name] = parsed[name]
    frame["host_scale"] = parsed["calculated_host_listings_count"].fillna("unknown")
    frame["price_raw"] = column(raw, "price")
    frame["price_local"] = parsed["price"]
    bath = clean_string(column(raw, "bathrooms_text")).str.lower()
    amount = numeric(bath.str.extract(r"^([0-9]+(?:\.[0-9]+)?)\s+(?:shared\s+|private\s+)?baths?\b",
                                     expand=False))
    amount = amount.mask(bath.str.fullmatch(r"(?:shared |private )?half-bath").fillna(False), 0.5)
    frame["bathrooms"] = frame.bathrooms.fillna(amount)
    frame["property_group"] = property_group(frame.property_type)
    source_amenities = clean_string(column(raw, "amenities"))
    amenities = source_amenities.map(parse_amenities)
    frame["amenities_parse_error"] = source_amenities.notna() & amenities.isna()
    for name, terms in AMENITIES.items():
        frame[f"amenity_{name}"] = amenities.map(
            lambda entries, terms=terms: float(any(term in item for item in entries for term in terms))
            if entries is not None else np.nan
        )
    frame["host_response_fraction"] = (
        numeric(clean_string(column(raw, "host_response_rate")).str.rstrip("%")) / 100
    ).where(lambda values: values.between(0, 1))
    for name in ("instant_bookable", "host_is_superhost"):
        frame[f"{name}_flag"] = clean_string(column(raw, name)).str.lower().map(
            {"t": 1., "true": 1., "f": 0., "false": 0.}
        )
    return frame


def silver_reviews(path: Path, destination: Path, city: str, snapshot: str, lookback: int) -> None:
    writer = None
    duplicate_ids = duplicate_review_ids(path)
    try:
        for raw in read_csv(path, chunksize=CHUNK_SIZE):
            ids = require_keys(raw, ("id", "listing_id"), path)
            raw = raw.loc[~ids.id.isin(duplicate_ids)]
            if raw.empty:
                continue
            fields = review_fields(raw, snapshot, lookback)
            frame = raw.rename(columns={name: f"{name}_raw" for name in fields if name in raw})
            frame = frame.assign(city=city, snapshot_date=snapshot, **fields)
            table = pa.Table.from_pandas(frame, preserve_index=False)
            if writer is None:
                writer = pq.ParquetWriter(destination, table.schema)
            writer.write_table(table)
    finally:
        if writer is not None:
            writer.close()
    if writer is None:
        raise ValueError(f"No reviews with unique IDs: {path}")


def join_listing_aggregates(listings: pd.DataFrame, review_summary: pd.DataFrame) -> pd.DataFrame:
    for name, frame in (("listings", listings), ("review_summary", review_summary)):
        if set(KEY) - set(frame):
            raise ValueError(f"{name} missing keys: {sorted(set(KEY) - set(frame))}")
        if frame[KEY].isna().any().any():
            raise ValueError(f"{name} contains empty keys")
        if frame.duplicated(KEY).any():
            raise ValueError(f"{name} contains duplicate keys; prevent row fanout")
    merged = listings.merge(review_summary, how="left", on=KEY, validate="one_to_one")
    if len(merged) != len(listings):
        raise AssertionError("Unsafe join changed listing count")
    return merged


def build_tables(listings_path: Path, reviews_path: Path | None, dest: Path,
                 city: str, meta: dict, config: dict) -> pd.DataFrame:
    dest.mkdir(parents=True, exist_ok=True)
    listings = silver_listings(listings_path, city, meta)
    listings.to_parquet(dest / "silver_listings.parquet", index=False)
    hosts = listings.dropna(subset=["host_id"]).groupby(["city", "snapshot_date", "host_id"])
    host_rows = hosts.agg(n_city_listings=("listing_id", "size"),
                          host_scale=("host_scale", "first"),
                          labels=("host_scale", "nunique")).reset_index()
    host_rows.loc[host_rows.labels.ne(1), "host_scale"] = "unknown"
    host_rows.to_parquet(dest / "silver_hosts.parquet", index=False)

    if reviews_path is None:
        listings["n_recent_reviews"] = pd.Series(pd.NA, index=listings.index, dtype="Int64")
        listings["n_recent_text"] = pd.Series(pd.NA, index=listings.index, dtype="Int64")
    else:
        review_table = dest / "silver_reviews.parquet"
        silver_reviews(reviews_path, review_table, city, meta["snapshot_date"],
                       config["reviews"]["lookback_days"])
        with duckdb.connect() as connection:
            features = connection.execute("""
                SELECT city, snapshot_date, listing_id, count(*) AS n_recent_reviews,
                       count(comments) AS n_recent_text
                FROM read_parquet(?) WHERE recent
                GROUP BY city, snapshot_date, listing_id
                ORDER BY city, snapshot_date, listing_id
            """, [str(review_table)]).df()
        features.to_parquet(dest / "gold_reviews_listing.parquet", index=False)
        listings = join_listing_aggregates(listings, features)
        for name in ("n_recent_reviews", "n_recent_text"):
            listings[name] = listings[name].fillna(0).astype("Int64")
    listings["text_recent"] = listings.n_recent_text.gt(0)
    listings.to_parquet(dest / "gold_listings_master.parquet", index=False)
    return listings
