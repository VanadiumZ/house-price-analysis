"""Shared E0 and model sample definitions."""

import numpy as np
import pandas as pd

from .host_labels import label_host_scale
from .prices import parse_local_price

KEY = ["city", "snapshot_date", "listing_id"]
GROUPS = ("S", "M", "P", "unknown")
RATINGS = tuple(
    f"review_scores_{dimension}"
    for dimension in ("rating", "value", "communication", "cleanliness", "checkin", "accuracy",
                      "location")
)
STRATA = ["neighbourhood_cleansed", "room_type"]
PHYSICAL = ["accommodates", "bedrooms", "beds", "bathrooms"]
CORE_FIELDS = ("id", "host_id", "calculated_host_listings_count", "room_type", "minimum_nights")


def column(frame: pd.DataFrame, name: str) -> pd.Series:
    return frame.get(name, pd.Series(pd.NA, index=frame.index, dtype="string"))


def clean_string(values: pd.Series) -> pd.Series:
    values = values.astype("string").str.strip()
    return values.mask(values.eq(""))


def numeric(values: pd.Series) -> pd.Series:
    result = pd.to_numeric(values, errors="coerce").astype(float)
    return result.where(np.isfinite(result))


def validated_fields(raw: pd.DataFrame) -> dict[str, pd.Series]:
    """Apply the same valid-value policy in audit and Silver."""
    nights = numeric(column(raw, "minimum_nights"))
    fields = {
        name: clean_string(column(raw, name))
        for name in ("id", "host_id", "room_type", "neighbourhood_cleansed", "property_type")
    }
    fields["minimum_nights"] = nights.where(nights.ge(1) & nights.mod(1).eq(0))
    fields["price"] = column(raw, "price").map(parse_local_price).astype(float)
    groups = column(raw, "calculated_host_listings_count").map(label_host_scale)
    fields["calculated_host_listings_count"] = groups.mask(groups.eq("unknown"))
    for name in RATINGS:
        score = numeric(column(raw, name))
        fields[name] = score.where(score.between(1, 5))
    for name in (*PHYSICAL, "number_of_reviews"):
        value = numeric(column(raw, name))
        fields[name] = value.where(value.ge(1 if name == "accommodates" else 0))
    return fields


def cohort(frame: pd.DataFrame, config: dict) -> dict[str, pd.Series]:
    rule = config["main_population"]
    all_rows = pd.Series(True, index=frame.index)
    entire = frame.room_type.eq(rule["room_type"]).fillna(False)
    nights = entire & frame.minimum_nights.notna()
    main = nights & frame.minimum_nights.le(rule["max_minimum_nights"])
    return {"full": all_rows, "entire_home": entire, "valid_minimum_nights": nights, "main": main}


def main_sample(frame: pd.DataFrame, config: dict) -> pd.DataFrame:
    return frame.loc[cohort(frame, config)["main"]].copy()


def outcome_masks(frame: pd.DataFrame, price: str = "price_local") -> dict[str, pd.Series]:
    return {price: frame[price].gt(0), **{name: frame[name].notna() for name in RATINGS}}


def common_strata(frame: pd.DataFrame) -> pd.DataFrame:
    sp = frame.loc[frame.host_scale.isin(["S", "P"])].dropna(subset=STRATA)
    sizes = sp.groupby(STRATA, observed=True).host_scale.transform("nunique")
    return sp.loc[sizes.eq(2)].copy()


def flow_row(stage: str, frame: pd.DataFrame) -> dict:
    return {
        "stage": stage, "N_listings": len(frame), "N_hosts": frame.host_id.nunique(),
        **{f"N_{group}": int(frame.host_scale.eq(group).sum()) for group in GROUPS},
    }
