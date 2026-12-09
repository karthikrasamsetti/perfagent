"""SCR-5: the capacity planner reads judged load stages from a test's past full runs."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from perfagent.api.app import app

    with TestClient(app) as test_client:
        yield test_client


def test_the_sample_test_has_judged_points_and_a_proven_load(client):
    sample = client.post("/api/sample-project").json()
    response = client.get(f"/api/plans/{sample['plan_id']}/capacity")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["runs"] >= 1 and data["unit"] and data["rules"]
    assert data["points"] and all(point["unit"] == data["unit"] for point in data["points"])
    loads = [point["load"] for point in data["points"]]
    assert loads == sorted(loads)
    if data["proven"]:
        assert data["proven"]["within"] is True
        assert data["proven"]["load"] == max(p["load"] for p in data["points"] if p["within"])
    assert client.get("/api/plans/missing/capacity").status_code == 404


def test_a_test_without_runs_has_no_points(client):
    from perfagent.analyzer.capacity_planner import test_capacity
    from perfagent.db import get_session

    with get_session() as s:
        result = test_capacity(s, "nothing")
    assert result["points"] == [] and result["proven"] is None and result["first_break"] is None
    assert result["unstable"] is False


def test_smoke_and_unfinished_runs_are_left_out(client):
    from perfagent.analyzer.capacity_planner import test_capacity
    from perfagent.db import RunResultRow, get_session

    sample = client.post("/api/sample-project").json()
    with get_session() as s:
        before = test_capacity(s, sample["plan_id"])
        source = (
            s.query(RunResultRow)
            .filter(RunResultRow.plan_id == sample["plan_id"])
            .order_by(RunResultRow.created_at.desc())
            .first()
        )
        report = json.loads(source.report_json)
        smoke = {**report, "execution": {**(report.get("execution") or {}), "mode": "smoke"}}
        stopped = {**report, "status": "stopped"}
        for payload in (smoke, stopped):
            s.add(RunResultRow(plan_id=sample["plan_id"], verdict="pass", report_json=json.dumps(payload)))
        s.commit()
        after = test_capacity(s, sample["plan_id"])
    assert after["runs"] == before["runs"] and len(after["points"]) == len(before["points"])
