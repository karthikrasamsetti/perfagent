"""Real-k6 acceptance for requirement tracing, capacity by stage and throttling.

Runs only when a k6 binary is installed. Traffic goes to a loopback fixture that
slows down or throttles above a known rate, so each report's answer is predictable.
"""

import json
import subprocess
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from time import monotonic, sleep

import pytest
from sqlalchemy.orm import Session

from perfagent.db.models import RunResultRow
from perfagent.runner.k6_binary import find_k6
from tests.test_run_reliability import setup  # noqa: F401  (isolated SQLite app fixture)

pytestmark = [pytest.mark.k6, pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary")]


class Fixture(BaseHTTPRequestHandler):
    """/checkout omits orderId on every 10th order; /slow and /limited react to load."""

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        with self.server.lock:
            self.server.orders += 1
            missing = self.server.orders % 10 == 0
        self.respond(201, b'{"status":"ok"}' if missing else b'{"orderId":"o-1","status":"ok"}')

    def do_GET(self):
        now = monotonic()
        with self.server.lock:
            recent = self.server.recent
            recent.append(now)
            while recent and recent[0] < now - 1:
                recent.popleft()
            rate = len(recent)
        if self.path == "/slow":
            sleep(0.25 if rate > 14 else 0.01)  # Latency breaks above ~14 req/s.
            self.respond(200, b'{"items":[1]}')
        elif self.path == "/limited":
            self.respond(429, b"{}") if rate > 8 else self.respond(200, b'{"ok":true}')
        else:
            self.respond(404, b"{}")

    def respond(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


@pytest.fixture()
def target():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
    server.lock, server.orders, server.recent = Lock(), 0, deque()
    Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def _draft_and_run(client, engine, body):
    drafted = client.post("/api/plan", json=body)
    assert drafted.status_code == 200, drafted.text
    plan_id, model = drafted.json()["plan_id"], drafted.json()["load_model"]
    generated = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": model})
    assert generated.status_code == 200, generated.text
    started = client.post(f"/api/scripts/{generated.json()['script_id']}/run", json={"release_label": "rc-1"})
    assert started.status_code == 200, started.text
    run_id = started.json()["run_id"]
    deadline = monotonic() + 120
    while monotonic() < deadline:
        with Session(engine) as session:
            row = session.get(RunResultRow, run_id)
            if row is not None and row.report_json:
                break
        sleep(0.2)
    else:
        pytest.fail("The run did not save a report in time.")
    report = client.get(f"/api/runs/{run_id}/report").json()
    html = client.get(f"/api/runs/{run_id}/report/download").text
    return model, report, html


def _base(target, **extra):
    return {"target_base_url": target, "max_users": 40, "goal": "acceptance", **extra}


def test_peak_run_judges_each_requirement_on_real_k6(setup, target):  # noqa: F811
    client, engine, *_ = setup
    model, report, html = _draft_and_run(
        client,
        engine,
        _base(
            target,
            duration_seconds=15,
            target_request_rate=10,
            ramp_request_rate=True,
            test_intent="peak",
            endpoints=[
                {
                    "method": "POST",
                    "path": "/checkout",
                    "example_body": {"sku": "A1"},
                    "response_fields": ["orderId", "status"],
                }
            ],
            success_criteria=[
                "Checkout returns an order ID",
                "Checkout p95 under 800 ms",
                "Sustains 10 req/s",
                "Customers love it",
            ],
        ),
    )
    assert model["test_intent"] == "peak"
    outcomes = {row["text"]: row for row in report["evidence"]["success_criteria"]}
    order = outcomes["Checkout returns an order ID"]
    assert order["result"] == "Not met"  # Every 10th order omits the ID.
    assert "passed (" in order["evidence"][0]["measured"]
    assert outcomes["Checkout p95 under 800 ms"]["result"] == "Met"
    assert outcomes["Customers love it"]["result"] == "Not measured"
    assert outcomes["Sustains 10 req/s"]["evidence"][0]["description"].startswith("Whole test · at least 10")
    summary = report["evidence"]["stakeholder_summary"]
    assert summary["headline"].endswith("requirements not met") and summary["tone"] == "fail"
    assert report["evidence"]["question"]["intent"] == "peak"
    assert "Release requirements" in html and "Checkout returns an order ID" in html


def test_breaking_point_finds_highest_tested_stage_on_real_k6(setup, target):  # noqa: F811
    client, engine, *_ = setup
    stages = [
        {"duration_seconds": 8, "target_rate": 6},
        {"duration_seconds": 8, "target_rate": 6},
        {"duration_seconds": 8, "target_rate": 24},
        {"duration_seconds": 8, "target_rate": 24},
    ]
    _, report, html = _draft_and_run(
        client,
        engine,
        _base(
            target,
            duration_seconds=32,
            test_intent="breaking_point",
            executor_options={"executor": "ramping-arrival-rate", "start_rate": 6, "rate_stages": stages},
            thresholds=[
                {"metric": "p95_ms", "op": "<", "value": 150},
                {"metric": "error_rate", "op": "<", "value": 0.05},
            ],
            endpoints=[{"method": "GET", "path": "/slow"}],
        ),
    )
    capacity = report["evidence"]["capacity"]
    assert capacity and capacity["intent"] == "breaking_point", json.dumps(capacity)[:2000]
    judged = [stage for stage in capacity["stages"] if stage["within_rules"] is not None]
    assert any(stage["within_rules"] for stage in judged), json.dumps(capacity["stages"])[:2000]
    assert capacity["first_breach"] and capacity["first_breach"]["metric"] == "p95_ms", json.dumps(capacity)[:2000]
    assert "Highest tested load" in capacity["answer"]
    assert "Capacity by stage" in html


def test_rate_limit_counts_throttling_apart_from_failures_on_real_k6(setup, target):  # noqa: F811
    client, engine, *_ = setup
    stages = [
        {"duration_seconds": 8, "target_rate": 4},
        {"duration_seconds": 8, "target_rate": 4},
        {"duration_seconds": 8, "target_rate": 20},
        {"duration_seconds": 8, "target_rate": 20},
    ]
    _, report, _ = _draft_and_run(
        client,
        engine,
        _base(
            target,
            duration_seconds=32,
            test_intent="rate_limit",
            executor_options={"executor": "ramping-arrival-rate", "start_rate": 4, "rate_stages": stages},
            endpoints=[{"method": "GET", "path": "/limited"}],
        ),
    )
    throttling = report["evidence"]["throttling"]
    assert throttling and throttling["count"] > 0 and throttling.get("other_http_failures", 0) == 0, throttling
    assert "Throttling began" in report["evidence"]["capacity"]["answer"], report["evidence"]["capacity"]
    assert any("429" in reason for reason in report["evidence"]["stakeholder_summary"]["reasons"])


@pytest.mark.parametrize("route,expected_exit", [("/slow", 0), ("/missing", 99)])
def test_external_k6_summary_to_saved_report(setup, target, tmp_path, route, expected_exit):
    """Exercise the same import for a passing run and a k6 threshold failure on loopback."""
    client, _, _, _, _ = setup
    script = tmp_path / "acceptance.js"
    script.write_text(
        """
import http from 'k6/http';
export const options = { vus: 1, iterations: 2, thresholds: {
  http_req_failed: ['rate<0.01'], 'http_req_duration{name:probe}': ['p(95)<5000']
}};
export default function () { http.get(__ENV.PROBE, {tags: {name: 'probe'}}); }
""",
        encoding="utf-8",
    )
    proc = subprocess.run(
        [
            find_k6(),
            "run",
            "--no-usage-report",
            "--address=",
            "--quiet",
            "--summary-export",
            "summary.json",
            "-e",
            f"PROBE={target}{route}",
            script.name,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == expected_exit, proc.stderr
    project = client.post("/api/projects", json={"name": "Runner acceptance"}).json()["project_id"]
    assert client.put("/api/plans/plan/project", json={"project_id": project}).is_success
    imported = client.post(
        f"/api/projects/{project}/ci-results",
        data={"plan_id": "plan", "target": target, "environment": "acceptance", "release": "probe"},
        files={"file": ("summary.json", (tmp_path / "summary.json").read_bytes(), "application/json")},
    )
    assert imported.is_success, imported.text
    path = "/api/runs/" + imported.json()["run_id"]
    report = client.get(path + "/saved-report").json()
    assert report["execution"]["mode"] == "external"
    assert report["verdict"]["overall_passed"] is (expected_exit == 0)
    assert any(c.get("step") == "probe" for c in report["verdict"]["checks"])
    assert report["snapshot"]["requests"] == 2
    html = client.get(path + "/report/download")
    assert html.is_success and ("Test passed" if expected_exit == 0 else "Test failed") in html.text
