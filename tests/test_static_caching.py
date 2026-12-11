"""Browser caching of the workspace's files (security plan, batch 4b)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from perfagent.api import app as appmod

ASSETS = Path(appmod._SPA_DIR) / "assets"


@pytest.fixture
def client():
    if not (Path(appmod._SPA_DIR) / "index.html").is_file():
        pytest.skip("frontend not built")
    return TestClient(appmod.app)


def test_hashed_files_are_kept_for_a_year(client):
    script = next(path.name for path in ASSETS.glob("index-*.js"))
    response = client.get("/assets/" + script)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_pages_are_checked_on_every_visit(client):
    for path in ("/", "/projects/x/runs", "/sign-in"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.headers["cache-control"] == "no-cache", path
        assert "content-security-policy" in response.headers


def test_only_content_hashed_names_count_as_hashed():
    assert appmod._HASHED_ASSET.fullmatch("index-mGVFglg7.js")
    assert appmod._HASHED_ASSET.fullmatch("ibm-plex-sans-latin-400-normal-CDDApCn2.woff2")
    assert not appmod._HASHED_ASSET.fullmatch("favicon.svg")
    assert not appmod._HASHED_ASSET.fullmatch("app.js")


def test_api_answers_are_never_stored(client):
    assert client.get("/api/plans").headers["cache-control"] == "no-store"
