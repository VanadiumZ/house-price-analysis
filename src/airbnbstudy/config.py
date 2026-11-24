"""Single source of truth for city snapshot and analysis configuration."""

from pathlib import Path

import yaml

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]


def load_cities(root: Path = DEFAULT_REPO_ROOT) -> dict:
    path = root / "config" / "cities.yml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or not isinstance(config.get("cities"), dict):
        raise ValueError(f"Invalid city source manifest: {path}")
    return config["cities"]


def load_analysis(root: Path = DEFAULT_REPO_ROOT) -> dict:
    path = root / "config" / "analysis.yml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid analysis config: {path}")
    return data


def source_path(root: Path, city: str, kind: str, cities: dict | None = None) -> Path:
    cities = load_cities(root) if cities is None else cities
    if city not in cities:
        raise ValueError(f"Unknown city '{city}'; choices: {', '.join(cities)}")
    if kind not in ("listings", "reviews"):
        raise ValueError(f"Unsupported source kind: {kind}")
    return (
        root
        / "data"
        / "raw"
        / city
        / cities[city]["snapshot_date"]
        / f"{kind}.csv.gz"
    )
