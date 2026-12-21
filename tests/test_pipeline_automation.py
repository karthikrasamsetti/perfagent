import asyncio
import json

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from perfagent.api import azure_pipelines as azure
from perfagent.api import external_runs, schedules
from perfagent.db import PlanRow
from perfagent.db.models import ProjectRow
from tests.test_run_reliability import setup


def project(engine):
    with Session(engine) as session:
        session.add(ProjectRow(id="project", name="Local checkout", settings_json="{}"))
        session.get(PlanRow, "plan").project_id = "project"
        session.commit()


@pytest.mark.parametrize("conclusion", ["failed", "canceled"])
def test_azure_dispatch_and_import_after_browser_leaves(setup, monkeypatch, conclusion):
    client, engine, *_ = setup
    project(engine)
    key = Fernet.generate_key()
    monkeypatch.setattr(azure, "_credential_key", lambda: key)
    calls = []

    def request(connection, token, method, path, *args):
        assert token == "fixture-only-azure-token"
        calls.append((method, path, args))
        if not path:
            return {"value": [{"id": 7, "name": "Fixture pipeline"}]}
        if path == "/7/runs":
            return {"id": 42}
        if path == "/7/runs/42":
            return {"state": "completed", "result": conclusion}
        return {"id": 7}

    monkeypatch.setattr(azure, "_call", request)
    root = "/api/projects/project"
    path = root + "/azure-pipelines"
    response = client.put(
        path,
        json={"url": "https://dev.azure.com/fixture/AI%20Test%20setup/_build", "token": "fixture-only-azure-token"},
    )
    assert response.status_code == 200, response.text
    assert "token" not in response.text and client.get(path).json()["pipelines"][0]["id"] == 7
    assert "sealed_token" not in client.get(root).text
    publisher = client.post(
        root + "/ci-publishers",
        json={
            "name": "test publisher",
            "provider": "azure",
            "plan_id": "plan",
            "target": "http://fixture.test",
            "environment": "qa",
        },
    ).json()
    launch = client.post(
        path + "/plan/dispatch",
        json={"pipeline": 7, "ref": "main", "test": "checkout", "pool": "Linux Pool", "publisher": publisher["id"]},
    )
    assert launch.status_code == 200, launch.text
    assert calls[-1][2][0]["templateParameters"]["agentPool"] == "Linux Pool"
    assert "parts" not in calls[-1][2][0]["templateParameters"]  # older pipelines keep starting
    split = client.post(
        path + "/plan/dispatch",
        json={
            "pipeline": 7,
            "ref": "main",
            "test": "checkout",
            "pool": "Linux Pool",
            "publisher": publisher["id"],
            "parts": 4,
        },
    )
    assert split.status_code == 200, split.text
    assert calls[-1][2][0]["templateParameters"]["parts"] == "4"
    assert (
        client.put(
            root,
            json={
                "name": "Regions",
                "ci": ["azure"],
                "load_regions": [{"name": "eu", "azure_pool": "perf-eu"}],
            },
        ).status_code
        == 200
    )
    refused = client.post(
        path + "/plan/dispatch",
        json={
            "pipeline": 7,
            "ref": "main",
            "test": "checkout",
            "pool": "Linux Pool",
            "publisher": publisher["id"],
            "parts": 4,
        },
    )
    assert refused.status_code == 409 and "loads from regions" in refused.json()["detail"]
    job = launch.json()
    raw = json.dumps(
        {
            "metrics": {
                "http_reqs": {"count": 10, "rate": 2},
                "http_req_duration": {"p(95)": 10, "avg": 5},
                "http_req_failed": {"value": 0},
                "errors": {"value": 0, "thresholds": {"rate<0": True}},
            }
        }
    )
    # The runner builds its URL from SYSTEM_COLLECTIONURI: legacy host and different capitalization.
    runner_url = job["url"].replace(
        "https://dev.azure.com/fixture/AI%20Test%20setup", "https://Fixture.visualstudio.com/AI%20Test%20Setup"
    )
    assert runner_url != job["url"]
    delivery = {
        "files": {"file": ("summary.json", raw)},
        "data": {"release": "fixture", "pipeline_url": runner_url},
        "headers": {"Authorization": "Bearer " + publisher["token"]},
    }
    telemetry = client.post(
        "/api/ci-publishers/" + publisher["id"] + "/telemetry",
        json={
            "pipeline_url": runner_url,
            "test": "checkout",
            "environment": "qa",
            "sample": {"t": 5, "rps": 2, "p95": 10, "err": 0, "active_vus": 3, "dropped_iterations": 0},
        },
        headers={"Authorization": "Bearer " + publisher["token"]},
    )
    assert telemetry.status_code == 200 and telemetry.json()["accepted"], telemetry.text
    url = "/api/ci-publishers/" + publisher["id"] + "/results"
    result = client.post(url, **delivery)
    assert result.status_code == 200, result.text
    assert client.post(url, **delivery).json()["reused"]
    assert asyncio.run(external_runs.reconcile_one())
    record = client.get(root + "/external-runs/" + job["tracking_id"]).json()
    assert record["status"] == "report_ready" and record["report_id"] == result.json()["run_id"]
    assert record["conclusion"] == conclusion
    report = client.get("/api/runs/" + record["report_id"] + "/saved-report").json()
    if conclusion == "canceled":
        assert report["status"] == "stopped" and report["verdict"]["overall_passed"] is None
        assert "pipeline stopped" in report["narrative"]["summary"]
    else:
        assert report["status"] == "finished" and report["verdict"]["overall_passed"] is False


def test_schedule_claim_and_pause_on_changed_mapping(setup, monkeypatch):
    client, engine, _, script, _ = setup
    project(engine)
    cfg = {"repository": "org/repo", "environment": "local"}
    monkeypatch.setattr(schedules, "_configuration", lambda _: (cfg, None))
    monkeypatch.setattr(
        schedules, "github_prelaunch", lambda *_: {"commit": "a" * 40, "ready": True, "script_identity": "matched"}
    )
    calls = []

    def launch(plan_id, body):
        calls.append(body)
        return {"tracking_id": "job"}

    monkeypatch.setattr(schedules, "dispatch_github_run", launch)
    path = "/api/projects/project/schedules/plan"
    result = client.put(path, json={"interval_hours": 1, "script_id": script, "commit": "a" * 40})
    assert result.status_code == 200, result.text
    due = result.json()["schedule"]["next_at"]
    monkeypatch.setattr(schedules.time, "time", lambda: due)
    schedules.reconcile_schedules()
    schedules.reconcile_schedules()
    assert len(calls) == 1 and calls[0].expected_commit == "a" * 40
    cfg["environment"] = "another"
    monkeypatch.setattr(schedules.time, "time", lambda: due + 3601)
    schedules.reconcile_schedules()
    paused = client.get(path).json()["schedule"]
    assert paused["next_at"] is None and paused["last_status"].startswith("Paused")
    assert len(calls) == 1
    assert client.delete(path).status_code == 200


def test_exported_collector_records_pass_and_threshold_failure(tmp_path, monkeypatch):
    import json
    import os
    import subprocess
    import sys
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from pathlib import Path

    import pytest

    from perfagent.analyzer.ci_evidence import CiEvidence
    from perfagent.gitexport import collect_k6
    from perfagent.runner.k6_binary import find_k6

    binary = find_k6()
    if not binary:
        pytest.skip("requires local k6")

    class Fixture(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Fixture)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        monkeypatch.setenv("PATH", str(Path(binary).parent) + os.pathsep + os.environ["PATH"])
        folder = tmp_path / "tests" / "checkout"
        folder.mkdir(parents=True)
        (tmp_path / "results").mkdir()
        for threshold, exit_code in (("rate<1", 0), ("rate<0", 99)):
            (folder / "loadtest.js").write_text(
                "import http from 'k6/http'; import { check } from 'k6';\n"
                "export const options={iterations:2,vus:1,thresholds:{http_req_failed:['" + threshold + "']}};\n"
                "export default function(){const r=http.get('http://127.0.0.1:"
                + str(server.server_port)
                + "/',{tags:{name:'checkout'}});check(r,{'ok':r=>r.status===200},{perfagent_endpoint:'checkout'});}"
            )
            run = subprocess.run(
                [sys.executable, collect_k6.__file__, "checkout", "fixture"],
                cwd=tmp_path,
                capture_output=True,
                timeout=30,
            )
            assert run.returncode == exit_code, run.stderr.decode()
            summary = json.loads((tmp_path / "results/checkout-summary.json").read_text())
            evidence = CiEvidence.model_validate(summary["perfagent_evidence"])
            assert evidence.samples and evidence.per_endpoint[0].requests == 2
            assert evidence.checks[0].passed == 2
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def test_orphaned_schedule_entry_does_not_block_later_entries(setup, monkeypatch):
    _, engine, *_ = setup
    monkeypatch.setattr(schedules, "require_local_execution", lambda: None)
    with Session(engine) as session:
        session.add(
            ProjectRow(
                id="orphans",
                name="Orphan schedules",
                settings_json=json.dumps({schedules.KEY: {"missing-plan": {"next_at": 1, "interval_hours": 24}}}),
            )
        )
        session.commit()
    schedules.reconcile_schedules()
    with Session(engine) as session:
        saved = json.loads(session.get(ProjectRow, "orphans").settings_json)
    assert "missing-plan" not in saved[schedules.KEY]


def test_ci_failure_examples_and_phase_use_only_structured_evidence():
    from perfagent.analyzer.ci_evidence import CiEvidence
    from perfagent.analyzer.report_evidence import failure_groups
    from perfagent.gitexport.collect_k6 import Evidence

    collector = Evidence()
    for metric, value, tags in [
        ("http_req_duration", 12.75, {"name": "Checkout", "status": "429", "url": "https://secret"}),
        (
            "checks",
            0,
            {
                "perfagent_endpoint": "Checkout",
                "check": "order exists",
                "perfagent_phase": "Steady state",
                "body": "private data",
            },
        ),
    ]:
        collector.add({"type": "Point", "metric": metric, "data": {"value": value, "tags": tags}})
    evidence = CiEvidence.model_validate(collector.finish())
    assert "secret" not in evidence.model_dump_json() and "private data" not in evidence.model_dump_json()
    groups = {row["signal"]: row for row in failure_groups(evidence.model_dump())}
    assert groups["HTTP 429"]["example_ms"] == 12.75
    assert groups["order exists"]["phase"] == "Steady state"
