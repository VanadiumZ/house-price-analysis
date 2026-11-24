"""Ingest integrity tests with a synthetic transport; no network."""

import gzip
from io import BytesIO

import pytest
import yaml

from airbnbstudy.config import source_path
from airbnbstudy.ingest import SourceDownloadError, download_source, file_sha256


class FakeResponse(BytesIO):
    headers = {"Content-Type": "application/gzip"}


@pytest.fixture
def local_root(tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    manifest = {"cities": {"demo": {
        "snapshot_date": "2026-09-17", "currency": "GBP",
        "files": {"listings": "https://data.insideairbnb.com/synthetic/listings.csv.gz"},
    }}}
    (config / "cities.yml").write_text(yaml.safe_dump(manifest))
    return tmp_path


def test_ingest_requires_confirm(local_root):
    with pytest.raises(SourceDownloadError, match="not authorized"):
        download_source("demo", "listings", root=local_root)
    assert not source_path(local_root, "demo", "listings").exists()


def test_ingest_checks_full_gzip_and_reuses_verified_bytes(local_root, monkeypatch):
    cache = source_path(local_root, "demo", "listings")
    calls = []
    official_mock = gzip.compress(b"id,host_id\n1,synthetic\n", mtime=0)

    class FakeOpener:
        def open(self, request, timeout):
            calls.append(request.full_url)
            return FakeResponse(official_mock if len(calls) > 1 else official_mock[:-4])

    monkeypatch.setattr("urllib.request.build_opener", lambda _: FakeOpener())
    with pytest.raises(SourceDownloadError, match="no source file committed"):
        download_source("demo", "listings", root=local_root, confirm=True)
    assert not cache.exists() and not cache.with_suffix(".gz.part").exists()
    result = download_source("demo", "listings", root=local_root, confirm=True)
    assert result["source_rows"] == 1
    assert result["sha256"] == file_sha256(cache)
    assert cache.read_bytes() == official_mock
    assert download_source("demo", "listings", root=local_root)["status"] == "already_exists_skipped"
    assert len(calls) == 2
