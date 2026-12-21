"""SCR-2: a project's data files, the tests that use them, rows left and refresh."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from perfagent.api.app import app

    with TestClient(app) as test_client:
        yield test_client


def _sample_file(client):
    sample = client.post("/api/sample-project").json()
    files = client.get(f"/api/projects/{sample['project_id']}/data-files").json()["files"]
    assert files, "the sample test uses a data file"
    return sample, files[0]


def test_the_sample_projects_data_file_is_listed_with_its_test_and_no_values(client):
    sample, entry = _sample_file(client)
    assert entry["filename"] and entry["fields"] and entry["row_count"] > 0
    [test] = [t for t in entry["tests"] if t["plan_id"] == sample["plan_id"]]
    assert test["test_name"] and test["row_mode"] in {"random", "sequential", "unique"}
    assert "content" not in json.dumps(entry) and "sample_rows" not in entry
    assert client.get("/api/projects/missing/data-files").status_code == 404
    empty = client.post("/api/projects", json={"name": "No data"}).json()
    assert client.get(f"/api/projects/{empty['project_id']}/data-files").json() == {"files": []}


def test_refresh_replaces_rows_and_keeps_the_columns_the_tests_use(client):
    sample, entry = _sample_file(client)
    url = f"/api/projects/{sample['project_id']}/data-files/{entry['data_file_id']}"
    fields = entry["fields"]
    header = ",".join(fields)
    rows = "\n".join(",".join(f"{field}{i}" for field in fields) for i in range(7))
    response = client.post(url, files={"file": ("new.csv", header + "\n" + rows + "\n", "text/csv")})
    assert response.status_code == 200, response.text
    refreshed = response.json()["file"]
    assert refreshed["row_count"] == 7 and refreshed["filename"] == entry["filename"]
    assert refreshed["data_file_id"] == entry["data_file_id"]
    from perfagent.db import get_session
    from perfagent.db.models import DataFileRow

    with get_session() as s:
        stats = json.loads(s.get(DataFileRow, entry["data_file_id"]).stats_json)
    assert stats[fields[0]] == {"distinct": 7, "repeats": 0}  # F5: kept for the readiness check

    missing = client.post(url, files={"file": ("new.csv", "something_else\nx\n", "text/csv")})
    assert missing.status_code == 400 and fields[0] in missing.json()["detail"]
    empty = client.post(url, files={"file": ("new.csv", header + "\n", "text/csv")})
    assert empty.status_code == 400

    other = client.post("/api/projects", json={"name": "Other"}).json()
    elsewhere = f"/api/projects/{other['project_id']}/data-files/{entry['data_file_id']}"
    assert client.post(elsewhere, files={"file": ("new.csv", header + "\n" + rows, "text/csv")}).status_code == 404


def test_rows_left_uses_the_latest_full_runs_iterations_for_each_row_once_tests(client):
    from perfagent.api.test_data import project_data_files
    from perfagent.db import PlanRow, RunResultRow, get_session

    sample, entry = _sample_file(client)
    with get_session() as s:
        plan = s.get(PlanRow, sample["plan_id"])
        model = json.loads(plan.load_model_json)
        model["data_file"]["row_mode"] = "unique"
        plan.load_model_json = json.dumps(model)
        report = {"status": "finished", "execution": {"mode": "full"}, "snapshot": {"iterations": 3}}
        s.add(RunResultRow(plan_id=plan.id, verdict="pass", report_json=json.dumps(report)))
        s.commit()
        [listed] = [
            f for f in project_data_files(s, sample["project_id"]) if f["data_file_id"] == entry["data_file_id"]
        ]
    [test] = [t for t in listed["tests"] if t["plan_id"] == sample["plan_id"]]
    assert test["rows_needed"] == 3
    assert listed["rows_needed"] == 3 and listed["rows_left"] == listed["row_count"] - 3
