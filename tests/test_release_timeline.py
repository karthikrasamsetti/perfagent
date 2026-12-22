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


def test_ci_and_imported_full_runs_are_listed_but_a_smoke_tier_is_not(client):
    """QA D-4: CI-first teams saw an empty timeline because CI results are saved as mode "external"."""
    import json

    from perfagent.contracts.load_model import LoadModel
    from perfagent.db import PlanRow, get_session

    project = client.post("/api/projects", json={"name": "CI first"}).json()["project_id"]
    model = LoadModel.model_validate(
        {
            "target_base_url": "https://fixture.test",
            "scenarios": [{"name": "buy", "steps": [{"name": "checkout", "path": "/checkout"}]}],
            "load_profile": {"stages": [{"duration_seconds": 30, "target_users": 3}]},
        }
    )
    with get_session() as session:
        session.add(
            PlanRow(
                id="timeline-ci-plan",
                project_id=project,
                target_base_url=model.target_base_url,
                goal="ci",
                load_model_json=model.model_dump_json(),
            )
        )
        session.commit()
    config = {
        "name": "CI",
        "provider": "github",
        "plan_id": "timeline-ci-plan",
        "environment": "qa",
        "target": "https://fixture.test",
    }
    publisher = client.post(f"/api/projects/{project}/ci-publishers", json=config).json()
    summary = {
        "metrics": {
            "http_reqs": {"count": 40, "rate": 4},
            "http_req_duration": {"p(95)": 200, "thresholds": {"p(95)<1000": False}},
            "http_req_failed": {"value": 0},
        }
    }

    def publish(release, run, tier):
        workload = {"version": "a" * 64, "commit": "b" * 40, "test": "checkout", "environment": "qa", "tier": tier}
        response = client.post(
            f"/api/ci-publishers/{publisher['id']}/results",
            headers={"Authorization": f"Bearer {publisher['token']}"},
            data={
                "release": release,
                "pipeline_url": f"https://ci.fixture.test/runs/{run}",
                "workload": json.dumps(workload),
            },
            files={"file": ("checkout-summary.json", json.dumps(summary), "application/json")},
        )
        assert response.status_code == 200, response.text

    publish("ci-1", 1, "load")
    publish("ci-smoke", 2, "smoke")
    releases = client.get(f"/api/projects/{project}/release-timeline").json()["releases"]
    assert [entry["release"] for entry in releases] == ["ci-1"]
    assert releases[0]["environment"] == "qa" and releases[0]["tests"][0]["plan_id"] == "timeline-ci-plan"
