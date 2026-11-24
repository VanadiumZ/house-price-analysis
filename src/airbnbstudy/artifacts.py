"""Publish complete files atomically and isolate run artifacts from earlier runs."""

import json
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

import pandas as pd


@contextmanager
def atomic_file(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=path.suffix, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        yield temporary
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path: Path, payload: dict) -> None:
    with atomic_file(path) as temporary:
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
                             + "\n", encoding="utf-8")


def write_csv(path: Path, frame: pd.DataFrame) -> None:
    with atomic_file(path) as temporary:
        frame.to_csv(temporary, index=False)


@contextmanager
def run_output(destination: Path):
    """An interrupted run cannot be consumed as a completed run."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".working-") as temp:
        stage = Path(temp) / destination.name
        stage.mkdir()
        yield stage
        try:
            stage.rename(destination)
        except OSError:
            if not (destination / "run_manifest.json").is_file():
                raise
