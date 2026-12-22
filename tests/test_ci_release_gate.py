"""CI release gate: the publisher answers with the release decision; the generated workflow gates on it."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import yaml
from fastapi.testclient import TestClient

from tests.test_framework_tiers import _build

WORKLOAD = {"version": "a" * 64, "commit": "b" * 40, "test": "checkout", "environment": "dev", "tier": "load"}


def summary(p95):
    # In a k6 summary export a threshold's value is true when it was crossed.
    return {
        "metrics": {
            "http_reqs": {"count": 40, "rate": 4},
            "http_req_duration": {"p(95)": p95, "thresholds": {"p(95)<1000": p95 >= 1000}},
            "http_req_failed": {"value": 0},
        }
    }


# ----- the publisher answers with the release decision -----


@pytest.fixture
def client():
    from perfagent.api.app import app

    with TestClient(app) as test_client:
        yield test_client


def test_publisher_returns_the_release_decision_for_the_pipeline(client):
    from perfagent.contracts.load_model import LoadModel
    from perfagent.db import PlanRow, get_session

    project = client.post("/api/projects", json={"name": "Gate"}).json()["project_id"]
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
                id="gate-plan",
                project_id=project,
                target_base_url=model.target_base_url,
                goal="gate",
                load_model_json=model.model_dump_json(),
            )
        )
        session.commit()
    config = {
        "name": "CI",
        "provider": "github",
        "plan_id": "gate-plan",
        "environment": "staging",
        "target": "https://fixture.test",
    }
    publisher = client.post(f"/api/projects/{project}/ci-publishers", json=config).json()
    endpoint = f"/api/ci-publishers/{publisher['id']}/results"

    def publish(p95, release, run, workload=WORKLOAD):
        data = {"release": release, "pipeline_url": f"https://github.com/o/r/actions/runs/{run}"}
        if workload is not None:
            data["workload"] = json.dumps(workload)
        response = client.post(
            endpoint,
            headers={"Authorization": f"Bearer {publisher['token']}"},
            data=data,
            files={"file": ("checkout-summary.json", json.dumps(summary(p95)), "application/json")},
        )
        assert response.status_code == 200, response.text
        return response.json()

    first = publish(200, "1.0", 1)
    assert first["release"]["status"] == "needs_evidence" and first["release"]["exit_code"] == 2
    report = client.get(f"/api/runs/{first['run_id']}/saved-report").json()
    assert report["execution"]["workload_version"] == "github:" + "a" * 64
    budgets = {"budgets": {"max_p95_ms": 400, "max_p95_regression_percent": 50}}
    approved = client.put(f"/api/runs/{first['run_id']}/release-policy", json=budgets)
    assert approved.status_code == 200, approved.text

    ready = publish(250, "1.1", 2)["release"]
    assert ready["status"] == "ready" and ready["exit_code"] == 0
    assert [rule["passed"] for rule in ready["rules"]] == [True, True]

    blocked_run = publish(450, "1.2", 3)
    blocked = blocked_run["release"]
    assert blocked["status"] == "blocked" and blocked["exit_code"] == 1
    # QA D-6: a blocked CI result reaches the bell, not only scheduled runs.
    alerts = [
        item
        for item in client.get("/api/notifications").json()["items"]
        if item["kind"] == "release" and item["link"].endswith(blocked_run["run_id"])
    ]
    assert [item["title"] for item in alerts] == ["Release budget breached"]

    # Without a workload identity the run cannot be compared with the baseline.
    unknown = publish(250, "1.3", 4, workload=None)["release"]
    assert unknown["status"] == "needs_evidence"
    # A malformed identity is ignored the same way, and a smoke tier is never a release candidate.
    assert publish(250, "1.4", 5, workload={**WORKLOAD, "version": "short"})["release"]["status"] == "needs_evidence"
    assert publish(250, "1.5", 6, workload={**WORKLOAD, "tier": "smoke"})["release"]["status"] == "needs_evidence"


# ----- the generated workflow step -----


def gate_step(tmp_path):
    _build(tmp_path)
    workflow = yaml.safe_load((tmp_path / ".github/workflows/perf-fw.yml").read_text())
    # The gate runs once, in the job that merges every machine's results.
    steps = workflow["jobs"]["results"]["steps"]
    [step] = [step for step in steps if step.get("name") == "PerfAgent release gate"]
    return step, [step.get("name") for step in steps]


def test_the_workflow_gates_only_single_load_runs_with_a_publisher(tmp_path):
    step, names = gate_step(tmp_path)
    assert names[-1] == "PerfAgent release gate" and names.index("Upload k6 results") < names.index(step["name"])
    assert step["if"].startswith("${{ always() && vars.PERFAGENT_RESULTS_URL != ''")
    assert "env.TEST != 'all'" in step["if"] and "env.PERF_TIER == 'load'" in step["if"]
    assert step["env"]["PERFAGENT_RESULTS_TOKEN"] == "${{ secrets.PERFAGENT_RESULTS_TOKEN }}"


class Stub(BaseHTTPRequestHandler):
    answer: dict = {}
    seen: list = []

    def do_POST(self):  # noqa: N802 - http.server API
        body = self.rfile.read(int(self.headers["Content-Length"]))
        message = BytesParser(policy=HTTP).parsebytes(
            b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + body
        )
        parts = {
            part.get_param("name", header="content-disposition"): part.get_content() for part in message.iter_parts()
        }
        Stub.seen.append({"auth": self.headers["Authorization"], **parts})
        payload = json.dumps({"run_id": "r", "release": Stub.answer}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


@pytest.fixture
def stub():
    server = HTTPServer(("127.0.0.1", 0), Stub)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    Stub.seen = []
    yield f"http://127.0.0.1:{server.server_address[1]}/api/ci-publishers/p/results"
    server.shutdown()


@pytest.mark.parametrize(
    "status,strict,code",
    [("ready", "", 0), ("blocked", "", 1), ("needs_evidence", "", 0), ("needs_evidence", "true", 1)],
)
def test_the_gate_script_exits_with_the_decision(tmp_path, stub, status, strict, code):
    step, _ = gate_step(tmp_path / "repo")
    work = tmp_path / "work"
    (work / "results").mkdir(parents=True)
    (work / "results" / "checkout-summary.json").write_text(json.dumps(summary(200)))
    (work / "results" / "checkout-workload.json").write_text(json.dumps(WORKLOAD))
    Stub.answer = {
        "status": status,
        "reason": "Because.",
        "rules": [{"name": "p95 latency", "actual": 200, "op": "≤", "limit": 400, "unit": "ms", "passed": True}],
    }
    step_summary = tmp_path / "summary.md"
    env = {
        "PATH": "/usr/bin:/bin:" + str(__import__("pathlib").Path(sys.executable).parent),
        "TEST": "checkout",
        "CI_RELEASE": "1.1",
        "CI_RUN_URL": "https://github.com/o/r/actions/runs/9",
        "PERFAGENT_RESULTS_URL": stub,
        "PERFAGENT_RESULTS_TOKEN": "tok",
        "PERFAGENT_GATE_STRICT": strict,
        "GITHUB_STEP_SUMMARY": str(step_summary),
    }
    done = subprocess.run(["sh", "-c", step["run"]], cwd=work, env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == code, done.stdout + done.stderr
    [sent] = Stub.seen
    assert sent["auth"] == "Bearer tok" and sent["release"] == "1.1"
    assert json.loads(sent["workload"]) == WORKLOAD and json.loads(sent["file"]) == summary(200)
    assert "PerfAgent release decision:" in done.stdout and "p95 latency" in step_summary.read_text()


def test_the_gate_script_needs_its_token_and_a_summary(tmp_path, stub):
    step, _ = gate_step(tmp_path / "repo")
    work = tmp_path / "work"
    (work / "results").mkdir(parents=True)
    env = {"PATH": "/usr/bin:/bin", "TEST": "checkout", "PERFAGENT_RESULTS_URL": stub}
    no_token = subprocess.run(["sh", "-c", step["run"]], cwd=work, env=env, capture_output=True, text=True, timeout=60)
    assert no_token.returncode == 1 and "PERFAGENT_RESULTS_TOKEN" in no_token.stdout
    env["PERFAGENT_RESULTS_TOKEN"] = "tok"
    no_summary = subprocess.run(
        ["sh", "-c", step["run"]], cwd=work, env=env, capture_output=True, text=True, timeout=60
    )
    assert no_summary.returncode == 0 and "Needs evidence" in no_summary.stdout and Stub.seen == []


def test_azure_records_the_workload_and_gates_on_the_published_result(tmp_path):
    from perfagent.gitexport.templates import RELEASE_GATE_SCRIPT, WORKLOAD_SCRIPT

    _build(tmp_path)
    pipeline = yaml.safe_load((tmp_path / "fw/ci/azure-pipelines.yml").read_text())
    performance, results = pipeline["jobs"]
    steps = {step["displayName"]: step for step in performance["steps"] if "bash" in step}
    names = list(steps)
    workload = steps["Record workload identity"]
    gate = next(
        step
        for step in results["steps"]
        if step.get("displayName") == "Publish result to PerfAgent and apply the release gate"
    )
    assert names.index("Run performance tests") < names.index(workload["displayName"])
    assert workload["condition"] == gate["condition"] == "succeededOrFailed()"
    assert WORKLOAD_SCRIPT.strip() in workload["bash"] and RELEASE_GATE_SCRIPT.strip() in gate["bash"]
    assert gate["env"]["PERFAGENT_RESULTS_URL"] == "$(PERFAGENT_PUBLISH_URL)"
    assert gate["env"]["PERFAGENT_RESULTS_TOKEN"] == "$(PERFAGENT_PUBLISH_TOKEN)"
    assert gate["env"]["PERF_TIER"] == "${{ parameters.tier }}"
    assert gate["bash"].startswith('case "$PERFAGENT_RESULTS_URL" in https://*)')


def test_a_smoke_run_is_published_but_never_gated(tmp_path, stub):
    step, _ = gate_step(tmp_path / "repo")
    work = tmp_path / "work"
    (work / "results").mkdir(parents=True)
    (work / "results" / "checkout-summary.json").write_text(json.dumps(summary(200)))
    Stub.answer = {"status": "blocked", "reason": "Smoke.", "rules": []}
    env = {
        "PATH": "/usr/bin:/bin",
        "TEST": "checkout",
        "PERF_TIER": "smoke",
        "PERFAGENT_RESULTS_URL": stub,
        "PERFAGENT_RESULTS_TOKEN": "t",
    }
    done = subprocess.run(["sh", "-c", step["run"]], cwd=work, env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "Smoke runs are not release candidates" in done.stdout and len(Stub.seen) == 1


# ----- Jenkins and GitLab run the same scripts from files -----


def test_jenkins_gates_in_post_after_archiving_on_unix_agents(tmp_path):
    _build(tmp_path)
    text = (tmp_path / "fw/ci/Jenkinsfile").read_text()
    post = text[text.index("  post {") :]
    assert post.index("archiveArtifacts") < post.index("release_gate.py")
    assert "if (env.PERFAGENT_RESULTS_URL?.trim())" in post and "isUnix()" in post
    assert "credentialsId: 'PERFAGENT_RESULTS_TOKEN'" in post
    assert "sh 'python3 scripts/workload_identity.py && python3 scripts/release_gate.py'" in post
    assert "PATH+K6=${env.WORKSPACE}/.bin/k6-" in post and "\\" not in text  # no Groovy escapes


def test_gitlab_runs_the_gate_in_a_python_job_after_the_k6_job(tmp_path):
    _build(tmp_path)
    jobs = yaml.safe_load((tmp_path / "fw/ci/gitlab-ci.yml").read_text())
    k6_job, gate = jobs["perf-fw"], jobs["perf-fw-release-gate"]
    assert "k6 version > results/k6-version.txt" in k6_job["script"][1]
    assert gate["image"] == "python:3.12-slim" and gate["needs"] == [{"job": "perf-fw", "artifacts": True}]
    assert gate["rules"] == [{"if": "$PERFAGENT_RESULTS_URL", "when": "always"}]
    assert gate["script"][-2:] == ["python3 scripts/workload_identity.py", "python3 scripts/release_gate.py"]


def test_the_script_files_work_without_k6_or_git(tmp_path, stub):
    """GitLab's gate job: a Python image, the k6 version from a file, the commit from CI."""
    _build(tmp_path)
    fw = tmp_path / "fw"
    results = fw / "results"
    results.mkdir(exist_ok=True)
    (results / "checkout-summary.json").write_text(json.dumps(summary(200)))
    (results / "k6-version.txt").write_text("k6 v1.0.0\n")
    env = {
        "PATH": str(__import__("pathlib").Path(sys.executable).parent),  # python only: no k6, no git
        "TEST": "checkout",
        "PERF_ENV": "dev",
        "PERF_TIER": "load",
        "CI_COMMIT_SHA": "c" * 40,
        "CI_RELEASE": "c" * 40,
        "PERFAGENT_RESULTS_URL": stub,
        "PERFAGENT_RESULTS_TOKEN": "tok",
    }
    for script in ("workload_identity.py", "release_gate.py"):
        assert (fw / "scripts" / script).read_text().startswith("# Managed by PerfAgent")
    identity = subprocess.run(
        [sys.executable, "scripts/workload_identity.py"], cwd=fw, env=env, capture_output=True, text=True
    )
    assert identity.returncode == 0, identity.stderr
    workload = json.loads((results / "checkout-workload.json").read_text())
    assert workload["commit"] == "c" * 40 and len(workload["version"]) == 64
    Stub.answer = {"status": "ready", "reason": "Fine.", "rules": []}
    gate = subprocess.run([sys.executable, "scripts/release_gate.py"], cwd=fw, env=env, capture_output=True, text=True)
    assert gate.returncode == 0 and "Ready" in gate.stdout, gate.stdout + gate.stderr
    assert json.loads(Stub.seen[0]["workload"]) == workload
    skipped = subprocess.run(
        [sys.executable, "scripts/release_gate.py"], cwd=fw, env={**env, "TEST": "all"}, capture_output=True, text=True
    )
    assert skipped.returncode == 0 and "single test" in skipped.stdout and len(Stub.seen) == 1
