"""E0 inventories, cohort flow and outcome-specific feasibility gates."""

import csv
import gzip
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from .artifacts import write_csv, write_json
from .config import DEFAULT_REPO_ROOT, load_analysis, load_cities, source_path
from .ingest import file_sha256
from .sample import (
    CORE_FIELDS,
    GROUPS,
    PHYSICAL,
    RATINGS,
    STRATA,
    clean_string,
    cohort,
    column,
    common_strata,
    flow_row,
    numeric,
    outcome_masks,
    validated_fields,
)

LISTINGS_REQUIRED = (
    *CORE_FIELDS, "price", *RATINGS, *PHYSICAL, "number_of_reviews", "amenities",
    "bathrooms_text", "neighbourhood_cleansed", "property_type", "host_response_rate",
    "host_is_superhost", "instant_bookable",
)
REVIEWS_REQUIRED = ("id", "listing_id", "date", "comments")
CHUNK_SIZE = 25000


def read_csv(path: Path, **kwargs):
    try:
        with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
            header = next(csv.reader(stream, strict=True), [])
            if not header or len(set(header)) != len(header) or "" in header:
                raise ValueError(f"Empty or duplicate CSV header: {path}")
            stream.seek(0)
            result = pd.read_csv(stream, dtype="string", keep_default_na=False, **kwargs)
            if isinstance(result, pd.DataFrame):
                yield result
            else:
                yield from result
    except (OSError, UnicodeError, pd.errors.ParserError, EOFError, csv.Error) as exc:
        raise ValueError(f"Cannot decode source {path}: {exc}") from exc


def review_fields(raw: pd.DataFrame, snapshot: str, lookback: int) -> pd.DataFrame:
    result = pd.DataFrame({
        "review_id": clean_string(column(raw, "id")),
        "listing_id": clean_string(column(raw, "listing_id")),
        "date": pd.to_datetime(column(raw, "date"), format="%Y-%m-%d", errors="coerce"),
        "comments": clean_string(column(raw, "comments")),
    })
    end = date.fromisoformat(snapshot)
    start = pd.Timestamp(end - timedelta(days=lookback))
    result["recent"] = result.date.gt(start) & result.date.le(pd.Timestamp(end))
    return result


def require_keys(raw: pd.DataFrame, keys: tuple[str, ...], path: Path) -> pd.DataFrame:
    absent = set(keys) - set(raw)
    if absent:
        raise ValueError(f"Missing structural keys {sorted(absent)} in {path}")
    if raw.empty:
        raise ValueError(f"Empty CSV: {path}")
    ids = raw[list(keys)].apply(clean_string)
    if ids.isna().any().any():
        raise ValueError(f"Empty structural keys {keys} in {path}")
    return ids


def inventory(raw: pd.DataFrame, parsed: dict, expected: tuple, kind: str) -> list[dict]:
    rows = []
    for name in sorted(set(raw) | set(expected)):
        present = name in raw
        source = clean_string(column(raw, name))
        valid = parsed.get(name)
        rows.append({
            "kind": kind, "field": name, "present": present, "rows": len(raw),
            "type": str(valid.dtype) if valid is not None else "string",
            "missing_rows": int(source.isna().sum()) if present else None,
            "invalid_rows": int((source.notna() & valid.isna()).sum())
            if present and valid is not None else None,
            "zero_rows": int((valid if name == "price" else numeric(source)).eq(0).sum())
            if present and valid is not None and name not in ("id", "host_id", "listing_id", "date")
            else None,
        })
    return rows


def feasibility(main: pd.DataFrame, config: dict) -> pd.DataFrame:
    gates = config["quality_gates"]
    overlap = common_strata(main)
    rows = []
    for outcome, mask in outcome_masks(main, "price").items():
        eligible = common_strata(overlap.loc[mask.reindex(overlap.index) & overlap.host_id.notna()])
        for group in GROUPS:
            raw_group = main.loc[main.host_scale.eq(group)]
            observed = raw_group.loc[mask.reindex(raw_group.index)]
            arm = eligible.loc[eligible.host_scale.eq(group)]
            share = len(observed) / len(raw_group) if len(raw_group) else 0
            rows.append({
                "outcome": outcome, "host_scale": group, "main_N": len(raw_group),
                "observed_N": len(observed), "observed_share": share,
                "observed_hosts": observed.host_id.nunique(), "support_N": len(arm),
                "support_hosts": arm.host_id.nunique(),
                "eligible": len(arm) >= gates["min_listings_per_arm"]
                and arm.host_id.nunique() >= gates["min_hosts_per_arm"]
                and share >= gates["min_outcome_observed_share_per_arm"],
            })
    return pd.DataFrame(rows)


def duplicate_review_ids(path: Path) -> set[str]:
    """Identify every ambiguous review ID without loading review text."""
    seen: set[str] = set()
    duplicates: set[str] = set()
    for batch in read_csv(path, usecols=["id"], chunksize=CHUNK_SIZE):
        ids = require_keys(batch, ("id",), path).id
        duplicates.update(ids.loc[ids.duplicated()])
        unique = set(ids)
        duplicates.update(seen & unique)
        seen.update(unique)
    return duplicates


def audit_reviews(path: Path, snapshot: str, config: dict, listing_groups: pd.Series, *,
                  review_language: bool = False):
    accumulated = Counter()
    dates = Counter()
    languages = Counter()
    if review_language:
        from .nlp import clean_text, language
    duplicate_ids = duplicate_review_ids(path)
    dates["quarantined_duplicate_ids"] = len(duplicate_ids)
    structure = []
    for raw in read_csv(path, chunksize=CHUNK_SIZE):
        ids = require_keys(raw, ("id", "listing_id"), path)
        usable = ~ids.id.isin(duplicate_ids)
        parsed = review_fields(raw, snapshot, config["reviews"]["lookback_days"])
        structure = inventory(raw, {"date": parsed.date}, REVIEWS_REQUIRED, "reviews")
        for row in structure:
            for label in ("rows", "missing_rows", "invalid_rows", "zero_rows"):
                if row[label] is not None:
                    accumulated[row["field"], label] += row[label]
        valid_text = usable & parsed.recent & parsed.comments.notna()
        labels = parsed.loc[valid_text, "listing_id"].map(listing_groups).fillna("unlinked")
        dates.update({"recent_reviews_with_text": int(valid_text.sum()),
                      "dated_reviews": int((usable & parsed.date.notna()).sum()),
                      "future_reviews": int((usable & parsed.date.gt(pd.Timestamp(snapshot))).sum()),
                      "source_rows": len(raw), "usable_review_rows": int(usable.sum()),
                      "quarantined_duplicate_rows": int((~usable).sum())})
        dates.update({f"recent_reviews_{group}": int(n) for group, n in labels.value_counts().items()})
        if review_language:
            codes = parsed.loc[valid_text, "comments"].map(
                lambda text: language(clean_text(text), config["random_seed"])
            )
            languages.update(zip(labels, codes, strict=True))
    for row in structure:
        for label in ("rows", "missing_rows", "invalid_rows", "zero_rows"):
            if row[label] is not None:
                row[label] = accumulated[row["field"], label]
    return structure, dates, languages


def source_record(root: Path, path: Path, url: str, snapshot: str) -> dict:
    return {"url": url, "sha256": file_sha256(path), "bytes": path.stat().st_size,
            "file": str(path.relative_to(root)), "snapshot_date": snapshot,
            "license": "Inside Airbnb CC BY 4.0"}


def audit_city(city: str, *, root: Path = DEFAULT_REPO_ROOT,
               review_language: bool = False) -> tuple[Path, Path]:
    cities = load_cities(root)
    paths = {kind: source_path(root, city, kind, cities) for kind in ("listings", "reviews")}
    if not paths["listings"].is_file():
        raise FileNotFoundError(f"Missing official local file: {paths['listings']}")
    if review_language and not paths["reviews"].is_file():
        raise FileNotFoundError(f"Missing official local file: {paths['reviews']}")
    config = load_analysis(root)
    meta = cities[city]
    snapshot = meta["snapshot_date"]
    raw = next(read_csv(paths["listings"]))
    ids = require_keys(raw, ("id",), paths["listings"])
    if ids.id.duplicated().any():
        raise ValueError(f"Duplicate listing IDs: {paths['listings']}")
    values = validated_fields(raw)
    all_rows = pd.DataFrame(values)
    all_rows["host_scale"] = values["calculated_host_listings_count"].fillna("unknown")
    masks = cohort(all_rows, config)
    main = all_rows.loc[masks["main"]]
    flow = pd.DataFrame([flow_row(stage, all_rows.loc[mask]) for stage, mask in masks.items()])
    availability = feasibility(main, config)
    quality = inventory(raw, values, LISTINGS_REQUIRED, "listings")
    host_groups = all_rows.dropna(subset=["host_id"]).groupby("host_id").host_scale.nunique()
    summary = {"listings_source_rows": len(raw), "listings_duplicate_listing_ids": 0,
               "listings_conflicting_host_groups": int(host_groups.gt(1).sum()),
               "listings_main_total": len(main), "reviews_source_available": paths["reviews"].is_file()}
    for group in GROUPS:
        summary[f"listings_all_{group}"] = int(all_rows.host_scale.eq(group).sum())
        summary[f"listings_main_{group}"] = int(main.host_scale.eq(group).sum())
        summary[f"listings_main_hosts_{group}"] = main.loc[main.host_scale.eq(group), "host_id"].nunique()
        for outcome, name in (("price", "price"), ("review_scores_rating", "rating")):
            row = availability.loc[availability.outcome.eq(outcome) & availability.host_scale.eq(group)]
            summary[f"listings_{name}_valid_main_{group}"] = int(row.observed_N.iloc[0])
    records = {"listings": source_record(root, paths["listings"], meta["files"]["listings"], snapshot)}
    languages = {}
    if paths["reviews"].is_file():
        listing_groups = all_rows.set_index("id").host_scale
        review_quality, review_summary, languages = audit_reviews(
            paths["reviews"], snapshot, config, listing_groups, review_language=review_language
        )
        quality.extend(review_quality)
        summary.update({f"reviews_{name}": count for name, count in review_summary.items()})
        records["reviews"] = source_record(root, paths["reviews"], meta["files"]["reviews"], snapshot)
    quality_frame = pd.DataFrame(quality)
    quality_frame["missing_share"] = quality_frame.missing_rows / quality_frame.rows
    strata = [*STRATA, "property_type"]
    support = main.groupby([*strata, "host_scale"], dropna=False).agg(
        N_listings=("id", "size"), N_hosts=("host_id", "nunique"),
        valid_price=("price", lambda values: values.gt(0).sum()),
        valid_rating=("review_scores_rating", "count"),
    ).reset_index()
    output = root / "reports/shared"
    output.mkdir(parents=True, exist_ok=True)
    tables = [
        ("quality_report.csv", quality_frame), ("audit_summary.csv", pd.DataFrame([summary])),
        ("sample_flow.csv", flow), ("outcome_availability.csv", availability),
        ("stratum_overlap.csv", support),
    ]
    if review_language:
        language_rows = [{"host_scale": group, "language": lang, "N": count}
                         for (group, lang), count in sorted(languages.items())]
        tables.append(("review_language_audit.csv", pd.DataFrame(language_rows, columns=[
            "host_scale", "language", "N"
        ])))
    for filename, frame in tables:
        frame = frame.assign(city=city, snapshot_date=snapshot, currency=meta["currency"],
                             dataset_kind=meta.get("dataset_kind", "official"))
        path = output / filename
        if path.exists():
            existing = pd.read_csv(path)
            frame = pd.concat([existing.loc[existing.city.ne(city)], frame], ignore_index=True)
        write_csv(path, frame.sort_values("city", kind="stable"))
    manifest = output / "source_manifest.json"
    sources = json.loads(manifest.read_text()) if manifest.exists() else {}
    sources[city] = {**records, "analysis_sha256": file_sha256(root / "config/analysis.yml"),
                     "missing_core_fields": sorted(set(CORE_FIELDS) - set(raw)),
                     "approved_outcome_candidates": sorted(
                         outcome for outcome, arms in availability[
                             availability.host_scale.isin(["S", "P"])
                         ].groupby("outcome") if arms.eligible.all()
                     )}
    write_json(manifest, sources)
    return output / "quality_report.csv", output / "audit_summary.csv"
