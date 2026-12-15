"""Explicit one-time download from pre-verified Inside Airbnb direct links."""

import csv
import gzip
import hashlib
import os
import shutil
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from .artifacts import write_json
from .config import DEFAULT_REPO_ROOT, load_cities, source_path


class SourceDownloadError(RuntimeError):
    """Network or source-integrity issue requiring an explicit decision."""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


class _DirectOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SourceDownloadError(f"Source redirected with HTTP {code}; verify the manifest again")


def _inspect_csv(path: Path, kind: str) -> int:
    keys = {"id"} if kind == "listings" else {"id", "listing_id", "date", "comments"}
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        if len(header) != len(set(header)) or not keys.issubset(header):
            raise SourceDownloadError(f"Missing required or duplicate CSV headers in {path}")
        count = 0
        for row in reader:
            if len(row) != len(header):
                raise SourceDownloadError(f"Unexpected CSV field count at line {reader.line_num}")
            count += 1
        if not count:
            raise SourceDownloadError(f"No data rows in {path}")
    return count


def download_source(
    city: str,
    kind: str,
    *,
    root: Path = DEFAULT_REPO_ROOT,
    confirm: bool = False,
    timeout: int = 60,
) -> dict:
    """Fetch and verify compressed bytes, and publish without overwriting a cached source."""
    if not 1 <= timeout <= 3600:
        raise ValueError("Download timeout must be 1..3600 seconds")
    cities = load_cities(root)
    path = source_path(root, city, kind, cities)
    url = cities[city]["files"][kind]
    parsed = urlparse(url)
    if (parsed.scheme, parsed.netloc) != ("https", "data.insideairbnb.com"):
        raise SourceDownloadError("Only manifest-listed official HTTPS data URLs are permitted")
    if cities[city].get("dataset_kind") == "synthetic":
        raise SourceDownloadError("The downloader requires official city metadata")
    if path.exists():
        with path.open("rb") as source:
            if source.read(2) != b"\x1f\x8b":
                raise SourceDownloadError(f"Cached file is not gzip: {path}")
        return {"status": "already_exists_skipped", "city": city, "kind": kind,
                "path": str(path), "sha256": file_sha256(path)}
    if not confirm:
        raise SourceDownloadError("Download not authorized: provide --confirm explicitly")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".part")
    try:
        output = partial.open("xb")
    except FileExistsError as error:
        raise SourceDownloadError(f"An active or interrupted download exists: {partial}") from error
    try:
        with output:
            if path.exists():
                return {"status": "already_exists_skipped", "city": city, "kind": kind,
                        "path": str(path), "sha256": file_sha256(path)}
            request = urllib.request.Request(url, headers={"User-Agent": "AirbnbResearch/0.1"})
            with urllib.request.build_opener(_DirectOnly()).open(request, timeout=timeout) as response:
                if "html" in response.headers.get("Content-Type", "").lower():
                    raise SourceDownloadError(f"Source returned HTML: {url}")
                shutil.copyfileobj(response, output, length=1024 * 1024)
        rows = _inspect_csv(partial, kind)
        record = {
            "status": "downloaded", "city": city, "kind": kind,
            "snapshot_date": cities[city]["snapshot_date"], "url": url, "path": str(path),
            "bytes": partial.stat().st_size, "sha256": file_sha256(partial),
            "downloaded_utc": datetime.now(timezone.utc).isoformat(), "source_rows": rows,
            "format": "gzip UTF-8 CSV", "license": "Inside Airbnb CC BY 4.0",
        }
        os.link(partial, path)
        write_json(path.parent / f"download_provenance_{kind}.json", record)
        return record
    except (OSError, SourceDownloadError, UnicodeError, csv.Error, EOFError) as error:
        status = "verified local file kept" if path.exists() else "no source file committed"
        raise SourceDownloadError(f"Download failed ({status}): {error}") from error
    finally:
        partial.unlink(missing_ok=True)
