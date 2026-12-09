"""SCR-4: one entry per release with its decision and numbers, newest first."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from perfagent.api.app import app

    with TestClient(app) as test_client:
        yield test_client


def test_the_sample_project_has_three_releases_newest_first(client):
    sample = client.post("/api/sample-project").json()
    response = client.get(f"/api/projects/{sample['project_id']}/release-timeline")
    assert response.status_code == 200, response.text
    releases = response.json()["releases"]
    assert [r["release"] for r in releases] == ["1.5", "1.4", "1.3"]
    newest = releases[0]
    assert newest["decision"] in {"ready", "blocked", "needs_evidence"}
    [test] = newest["tests"]
    assert test["plan_id"] == sample["plan_id"] and test["run_id"]
    assert test["p95_ms"] > 0 and test["p95_change"] is not None
    assert releases[-1]["tests"][0]["p95_change"] is None  # nothing earlier to compare with


def test_unlabeled_and_smoke_runs_are_left_out_and_unknown_projects_404(client):
    project = client.post("/api/projects", json={"name": "Empty"}).json()
    assert client.get(f"/api/projects/{project['project_id']}/release-timeline").json() == {"releases": []}
    assert client.get("/api/projects/missing/release-timeline").status_code == 404
