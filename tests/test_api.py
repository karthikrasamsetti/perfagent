"""API tests — drive the FastAPI app with a fake provider and a temp database."""

from __future__ import annotations

import importlib
from typing import TypeVar

import pytest
from pydantic import BaseModel

from perfagent.contracts.load_model import (
    LoadModel,
    LoadProfile,
    LoadProfileType,
    Scenario,
    Stage,
    Step,
)

T = TypeVar("T", bound=BaseModel)


def _canned_model() -> LoadModel:
    return LoadModel(
        target_base_url="http://127.0.0.1:8000",
        scenarios=[
            Scenario(name="browse", weight=0.8, steps=[Step(name="list", path="/products")]),
            Scenario(
                name="checkout",
                weight=0.2,
                steps=[Step(name="pay", method="POST", path="/checkout", body={"pay": "card"})],
            ),
        ],
        load_profile=LoadProfile(
            type=LoadProfileType.RAMP,
            stages=[Stage(duration_seconds=60, target_users=50)],
        ),
    )


class FakeProvider:
    name = "fake"

    def structured(self, *, response_model: type[T], system: str, user: str) -> T:
        return _canned_model()  # type: ignore[return-value]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # Point the DB at a temp file so tests don't touch the real one.
    from perfagent.db import models as dbmodels

    dbmodels._engine = None  # reset cached engine
    db_url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setattr(dbmodels, "get_engine", lambda *_a, **_k: _make_engine(db_url))

    # Import the app fresh and stub the provider factory.
    from perfagent.api import app as appmod

    importlib.reload(appmod)
    monkeypatch.setattr(appmod, "build_provider", lambda *_a, **_k: FakeProvider())

    from fastapi.testclient import TestClient

    return TestClient(appmod.app)


def _make_engine(db_url):
    from sqlalchemy import create_engine

    from perfagent.db.models import Base

    eng = create_engine(db_url)
    Base.metadata.create_all(eng)
    return eng


def _plan_body():
    return {
        "target_base_url": "http://127.0.0.1:8000",
        "goal": "test",
        "max_users": 100,
        "duration_seconds": 240,
        "endpoints": [
            {"method": "GET", "path": "/products"},
            {"method": "POST", "path": "/checkout"},
        ],
    }


def test_tools_endpoint(client):
    r = client.get("/api/tools")
    assert r.status_code == 200
    assert r.json()["tools"][0] == "k6"


def test_index_serves_ui(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "AI Performance Testing Agent" in r.text


def test_plan_then_generate_flow(client):
    # 1. draft a plan
    r = client.post("/api/plan", json=_plan_body())
    assert r.status_code == 200, r.text
    plan_id = r.json()["plan_id"]
    assert r.json()["load_model"]["scenarios"][0]["name"] == "browse"

    # 2. generate a k6 script from it
    r2 = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6"})
    assert r2.status_code == 200, r2.text
    assert "import http from 'k6/http'" in r2.json()["content"]
    script_id = r2.json()["script_id"]

    # 3. it's saved and listed with lineage
    r3 = client.get(f"/api/plans/{plan_id}")
    assert r3.status_code == 200
    assert len(r3.json()["scripts"]) == 1

    # 4. download works
    r4 = client.get(f"/api/scripts/{script_id}/download")
    assert r4.status_code == 200
    assert "k6/http" in r4.text


def test_generate_with_edited_model(client):
    r = client.post("/api/plan", json=_plan_body())
    plan_id = r.json()["plan_id"]
    edited = r.json()["load_model"]
    edited["scenarios"][0]["name"] = "edited_browse"

    r2 = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": edited})
    assert r2.status_code == 200
    # the edit persisted
    r3 = client.get(f"/api/plans/{plan_id}")
    names = [s["name"] for s in r3.json()["load_model"]["scenarios"]]
    assert "edited_browse" in names


def test_unknown_tool_rejected(client):
    r = client.post("/api/plan", json=_plan_body())
    plan_id = r.json()["plan_id"]
    r2 = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "notatool"})
    assert r2.status_code == 400


def test_smoke_plan_falls_back_when_ai_cannot_validate(client, monkeypatch):
    from instructor.core.exceptions import InstructorRetryException

    from perfagent.api import app as appmod

    class UnusableProvider(FakeProvider):
        def structured(self, **kwargs):
            raise InstructorRetryException("Invalid provider draft", n_attempts=3, total_usage=None)

    monkeypatch.setattr(appmod, "build_provider", UnusableProvider)
    response = client.post(
        "/api/plan",
        json={
            "target_base_url": "http://127.0.0.1:8010",
            "goal": "Smoke test",
            "test_intent": "smoke",
            "max_users": 1,
            "duration_seconds": 10,
            "success_criteria": ["No errors", "p95 under 2000 ms"],
            "thresholds": [{"metric": "p95_ms", "op": "<=", "value": 2000}],
            "endpoints": [{"method": "GET", "path": "/health"}],
        },
    )
    assert response.is_success, response.text
    draft = response.json()
    assert draft["drafted_by"] == "rules" and draft["ai_draft"] is None
    assert "AI drafting did not complete" in draft["rationale"]
    model = LoadModel.model_validate(draft["load_model"])
    assert model.scenarios[0].steps[0].path == "/health"
    assert model.load_profile.peak_users == 1
    assert model.load_profile.total_seconds == 10
    assert any(rule.metric == "p95_ms" and rule.value == 2000 for rule in model.thresholds)


def _guided_design():
    return {
        "target": "http://127.0.0.1:8010",
        "path": "/orders",
        "body": {"branch": "", "destination": {"city": "", "zip": ""}, "requested_at": ""},
        "bindings": [
            {"path": ["branch"], "source": "file_a", "value": "code"},
            {"path": ["destination", "city"], "source": "file_b", "value": "city"},
            {"path": ["destination", "zip"], "source": "file_b", "value": "code"},
            {"path": ["requested_at"], "source": "generated", "value": "utcSeconds"},
        ],
        "independent_files": True,
        "expected_status": 201,
        "response_field": "order.id",
        "rate": 5,
        "ramp_up": 2,
        "hold": 5,
        "ramp_down": 3,
        "users": 5,
        "p95_ms": 500,
        "error_percent": 1,
    }


def test_guided_post_keeps_review_and_approved_script_on_the_same_data(client):
    import json

    from perfagent.db import get_session
    from perfagent.db.models import ScriptSnapshotRow

    project = client.post("/api/projects", json={"name": "Guided practice", "environment": "local"}).json()
    url = f"/api/projects/{project['project_id']}/guided-post"
    files = {
        "file_a": ("branches.csv", b"code\nbranch-one\nbranch-two\n", "text/csv"),
        "file_b": ("destinations.csv", b"city,code\nPune,001\nBengaluru,002\n", "text/csv"),
    }
    form = {"test_name": "Guided order", "design": json.dumps(_guided_design())}
    created = client.post(url, data=form, files=files)
    assert created.status_code == 200, created.text
    assert created.json()["evaluation"]["grounded"]
    plan_id = created.json()["plan_id"]
    stale = client.get(f"/api/plans/{plan_id}").json()["load_model"]
    unchanged = client.post(url, data={**form, "draft_id": plan_id}).json()
    assert unchanged["plan_id"] == plan_id and unchanged["unchanged"]
    renamed = client.post(url, data={**form, "test_name": "Renamed guided order", "draft_id": plan_id})
    assert renamed.status_code == 200 and renamed.json()["plan_id"] == plan_id
    plan = client.get(f"/api/plans/{plan_id}").json()["load_model"]
    assert plan["environment"] == "local"
    assert plan["guided_post_bindings"]["guided_value_3"] == {"filename": "destinations.csv", "column": "code"}
    assert [stage["duration_seconds"] for stage in plan["load_profile"]["executor_options"]["rate_stages"]] == [2, 5, 3]
    preview = client.post("/api/request-preview", json={"load_model": plan})
    assert preview.status_code == 200, preview.text
    assert "branch-one" not in preview.text and "Pune" not in preview.text
    import re

    body = preview.json()["steps"][0]["requests"][0]["body"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", body["requested_at"])
    assert client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": stale}).status_code == 409
    result = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6"})
    assert result.status_code == 200, result.text
    assert "ramping-arrival-rate" in result.json()["content"]
    assert "toISOString().slice(0, 19)" in result.json()["content"]
    with get_session() as session:
        rows = json.loads(session.get(ScriptSnapshotRow, result.json()["script_id"]).data_content)
    assert {(row["guided_value_1"], row["guided_value_2"], row["guided_value_3"]) for row in rows} == {
        ("branch-one", "Pune", "001"),
        ("branch-one", "Bengaluru", "002"),
        ("branch-two", "Pune", "001"),
        ("branch-two", "Bengaluru", "002"),
    }
    updated = client.post(url, data={**form, "draft_id": plan_id, "base_revision": plan["guided_post_revision"]})
    assert updated.status_code == 200 and updated.json()["plan_id"] == plan_id
    saved = client.get(f"/api/plans/{plan_id}").json()
    assert saved["approval_pending"]
    assert saved["describe"]["files"]["file_b"]["fields"] == ["city", "code"]
    assert [item["script_id"] for item in saved["scripts"]] == [result.json()["script_id"]]
    assert (
        client.post(url, data={**form, "draft_id": plan_id, "base_revision": plan["guided_post_revision"]}).status_code
        == 409
    )
    second = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6"})
    assert second.status_code == 200 and second.json()["script_id"] != result.json()["script_id"]
    saved = client.get(f"/api/plans/{plan_id}").json()
    assert not saved["approval_pending"] and len(saved["scripts"]) == 2


@pytest.mark.parametrize(
    "overrides,expected",
    [
        ({"independent_files": False}, "Confirm the files are independent"),
        ({"target": "https://secret@localhost"}, "without credentials"),
        ({"path": "//other.example"}, "endpoint path"),
        ({"body": {"field": "${randomFrom(a,b)}"}, "bindings": []}, "source picker"),
    ],
)
def test_guided_post_rejects_invalid_inputs(client, overrides, expected):
    import json

    project = client.post("/api/projects", json={"name": "Guided practice"}).json()
    url = f"/api/projects/{project['project_id']}/guided-post"
    response = client.post(
        url,
        data={
            "test_name": "Unsafe draft",
            "design": json.dumps(_guided_design() | overrides),
        },
        files={"file_a": ("branches.csv", b"code\na"), "file_b": ("destinations.csv", b"city,code\nPune,001")},
    )
    assert response.status_code == 422
    assert expected in response.json()["detail"]


@pytest.mark.k6
@pytest.mark.parametrize("omit_order_id", [False, True])
def test_guided_post_real_k6_reports_business_checks(client, monkeypatch, omit_order_id):
    import json
    import re
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from time import monotonic, sleep

    from perfagent.runner.k6_binary import find_k6

    if not find_k6():
        pytest.skip("k6 is required for guided POST acceptance.")

    from perfagent.api import app as appmod

    monkeypatch.setattr(appmod, "build_provider", lambda: None)

    bodies = []

    class Target(BaseHTTPRequestHandler):
        def do_POST(self):
            bodies.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            payload = b'{"order":{}}' if omit_order_id and len(bodies) % 2 == 0 else b'{"order":{"id":"practice"}}'
            self.send_response(201)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Target) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            target_url = f"http://127.0.0.1:{server.server_port}"
            project = client.post("/api/projects", json={"name": "Local POST fixture", "target_url": target_url}).json()
            design = _guided_design() | {"target": target_url}
            draft = client.post(
                f"/api/projects/{project['project_id']}/guided-post",
                data={
                    "test_name": "Local POST evidence",
                    "design": json.dumps(design),
                },
                files={
                    "file_a": ("branches.csv", b"code\nalpha\nbeta"),
                    "file_b": ("destinations.csv", b"city,code\nPune,001\nBengaluru,002"),
                },
            )
            assert draft.status_code == 200, draft.text
            plan_id = draft.json()["plan_id"]
            generated = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6"})
            assert generated.status_code == 200, generated.text
            assert bodies == []
            sample = client.post(
                f"/api/projects/{project['project_id']}/describe/sample",
                data={
                    "confirmed": True,
                    "design": json.dumps(design | {"bindings": []}),
                },
            )
            assert sample.status_code == 200 and sample.json()["response_fields"] == ["order.id"]
            assert len(bodies) == 1
            bodies.clear()
            run = client.post(f"/api/scripts/{generated.json()['script_id']}/run", json={})
            assert run.status_code == 200, run.text
            run_id = run.json()["run_id"]
            deadline = monotonic() + 40
            while monotonic() < deadline:
                status = client.get(f"/api/runs/{run_id}").json()["status"]
                if status in {"finished", "error", "stopped"}:
                    break
                sleep(0.2)
            else:
                client.post(f"/api/runs/{run_id}/stop")
                pytest.fail("Guided POST k6 run did not finish.")
            report = client.get(f"/api/runs/{run_id}/report").json()
            assert status == "finished", report
            assert len(bodies) > 2
            assert all(
                (request["destination"]["city"], request["destination"]["zip"])
                in {("Pune", "001"), ("Bengaluru", "002")}
                for request in bodies
            )
            assert all(
                re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", request["requested_at"]) for request in bodies
            )
            assert report["verdict"]["overall_passed"] is not omit_order_id
            business_check = next(check for check in report["snapshot"]["checks"] if "order.id" in check["name"])
            assert (business_check["failed"] > 0) is omit_order_id
            assert report["snapshot"]["steady_requests"] > 0
            delivery = report["evidence"]["traffic_delivery"]
            rate = next(item for item in delivery["rates"] if item["unit"] == "req/s")
            assert rate["target"] == 5
            assert rate["achieved"] == report["snapshot"]["steady_requests"] / 5
        finally:
            server.shutdown()
            thread.join(timeout=2)


def test_guided_post_ai_suggestions_are_redacted_and_do_not_create_a_plan(client, monkeypatch):
    from perfagent.api import app as appmod
    from perfagent.db import PlanRow, get_session
    from perfagent.guardrails import GuardedProvider

    class NotesProvider:
        name = "notes-fixture"

        def structured(self, *, response_model, system, user):
            assert "user@practice.example" not in user
            assert "50 requests/s" in user
            assert "untrusted content" in system
            return response_model(rate=50, question="How many seconds should the workload hold?")

    monkeypatch.setattr(appmod, "build_provider", lambda: GuardedProvider(NotesProvider()))
    response = client.post(
        "/api/guided-post/notes", json={"notes": "Reach 50 requests/s. Contact user@practice.example."}
    )
    assert response.status_code == 200, response.text
    assert response.json()["rate"] == 50
    assert response.json()["hold"] is None
    with get_session() as session:
        assert session.query(PlanRow).count() == 0


@pytest.mark.parametrize(
    "notes,rate,status,field",
    [
        ("Reach 50 requests/s. Expect HTTP 201 and order.id.", 50, 201, "order.id"),
        ("Reach 50 users or 50 journeys/s. Check order.id.", None, None, "order.id"),
        ("Reach 25–50 req/s. Expect status 202 and order.id.", None, None, "order.id"),
        ("Reach 50 req/s normally and 75 req/s at peak. Expect status 201 or 202.", None, None, None),
        ("Reach 75 req/s. Expect HTTP status 201 and order.id.value.", None, 201, None),
    ],
)
def test_guided_notes_ground_throughput_and_checks(client, monkeypatch, notes, rate, status, field):
    from perfagent.api import app as appmod

    class NotesProvider:
        def structured(self, *, response_model, **_):
            return response_model(rate=50, expected_status=201, response_field="order.id")

    monkeypatch.setattr(appmod, "build_provider", NotesProvider)
    response = client.post("/api/guided-post/notes", json={"notes": notes})
    assert response.is_success, response.text
    suggestion = response.json()
    assert (suggestion["rate"], suggestion["expected_status"], suggestion["response_field"]) == (rate, status, field)
    if rate is None:
        assert suggestion["question"]


def test_describe_import_reads_curl_and_openapi_without_retaining_credentials(client):
    import json

    imported = client.post(
        "/api/describe/import",
        files={
            "file": (
                "request.curl",
                b"""curl http://127.0.0.1:8010/auth/signup --json '{"name":"Practice","password":"test-only-password"}'""",
            ),
        },
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["target"] == "http://127.0.0.1:8010"
    request = imported.json()["requests"][0]
    assert request["method"] == "POST" and request["path"] == "/auth/signup"
    assert request["body_redacted"] and "test-only-password" not in imported.text
    signed_in = client.post(
        "/api/describe/import",
        files={
            "file": (
                "request.curl",
                b"curl http://127.0.0.1:8010/me -H 'Authorization: Bearer secret-value'",
            )
        },
    )
    # The request is kept; the recorded credential is left out and named (QA B-1).
    assert signed_in.status_code == 200 and "secret-value" not in signed_in.text
    assert signed_in.json()["requests"][0]["path"] == "/me"
    assert "Authorization" in signed_in.json()["notices"][0]
    spec = {
        "openapi": "3.1.0",
        "servers": [{"url": "http://127.0.0.1:8010/v1"}],
        "paths": {"/health": {"get": {"responses": {"200": {"description": "OK"}}}}},
    }
    result = client.post("/api/describe/import", files={"file": ("api.json", json.dumps(spec))})
    assert result.status_code == 200, result.text
    assert result.json()["requests"][0]["path"] == "/v1/health"


def test_describe_import_keeps_query_strings_and_says_why_it_skips(client):
    text = (
        b"curl http://127.0.0.1:8010/products\n"
        b'curl "http://127.0.0.1:8010/search?q=shoes&page=2"\n'
        b"curl http://127.0.0.1:8010/products/1\n"
        b"curl -X DELETE http://127.0.0.1:8010/carts/7\n"
        b'curl "http://127.0.0.1:8010/products?api_key=secret-value"'
    )
    response = client.post("/api/describe/import", files={"file": ("request.curl", text)})
    assert response.status_code == 200, response.text
    body = response.json()
    assert [r["path"] for r in body["requests"]] == ["/products", "/search?q=shoes&page=2", "/products/1"]
    assert body["skipped"] == 2
    assert body["skipped_reasons"][0].startswith("DELETE /carts/7: only GET and POST")
    assert "credential" in body["skipped_reasons"][1]
    assert "secret-value" not in response.text


def test_describe_get_drafts_without_a_body_or_probe(client):
    import json

    project = client.post("/api/projects", json={"name": "Read-only practice"}).json()
    design = _guided_design() | {
        "method": "GET",
        "path": "/health",
        "body": {},
        "bindings": [],
        "response_field": "",
        "expected_status": 200,
    }
    response = client.post(
        f"/api/projects/{project['project_id']}/guided-post",
        data={
            "test_name": "Health",
            "design": json.dumps(design),
        },
    )
    assert response.status_code == 200, response.text
    plan_id = response.json()["plan_id"]
    plan = client.get(f"/api/plans/{plan_id}").json()["load_model"]
    assert plan["scenarios"][0]["steps"][0]["method"] == "GET"
    assert plan["scenarios"][0]["steps"][0]["body"] is None
    assert plan["success_criteria"][0]["links"] == ["traffic"]


def test_describe_sample_sends_once_and_reports_only_response_shape(client, monkeypatch):
    import json

    import httpx

    from perfagent.planner import sample_request as sample_module

    calls = []

    def target(request):
        calls.append(request)
        assert request.method == "POST"
        assert request.url == "http://127.0.0.1:8010/orders"
        assert json.loads(request.content)["branch"] == "example"
        return httpx.Response(
            201,
            headers={"Content-Type": "application/json"},
            stream=httpx.ByteStream(
                b'{"id":"private-id","token":"private-token"}',
            ),
        )

    original = httpx.Client
    monkeypatch.setattr(
        sample_module.httpx,
        "Client",
        lambda **kwargs: original(
            transport=httpx.MockTransport(target),
            **kwargs,
        ),
    )
    project = client.post(
        "/api/projects",
        json={
            "name": "Sample practice",
            "target_url": "http://127.0.0.1:8010",
        },
    ).json()
    endpoint = f"/api/projects/{project['project_id']}/describe/sample"
    design = _guided_design() | {"body": {"branch": "example"}, "bindings": [], "response_field": ""}
    no_confirmation = client.post(endpoint, data={"design": json.dumps(design)})
    assert no_confirmation.status_code == 422
    for target_url in ("http://127.0.0.1:8810", "http://localhost:8010", "https://example.com"):
        denied = client.post(endpoint, data={"confirmed": True, "design": json.dumps(design | {"target": target_url})})
        assert denied.status_code == 422
    assert not calls
    result = client.post(endpoint, data={"confirmed": True, "design": json.dumps(design)})
    assert result.status_code == 200, result.text
    assert len(calls) == 1 and result.json()["status"] == 201
    # Field names only (a secret-named field is listed for an "exists" check); no values.
    assert result.json()["response_fields"] == ["id", "token"] and "private" not in result.text
    assert result.json()["request_preview"] == {"method": "POST", "path": "/orders", "body": {"branch": "[masked]"}}
    assert result.json()["response_preview"] == {"id": "[masked]"}
    assert "example" not in result.text and "private-token" not in result.text


def test_describe_corrects_get_to_post_on_same_test(client):
    import json

    project = client.post("/api/projects", json={"name": "Correct method"}).json()
    project_id = project["project_id"]
    route = f"/api/projects/{project_id}/guided-post"
    design = _guided_design() | {"method": "GET", "path": "/health", "body": {}, "bindings": []}
    form = {"test_name": "Signup", "design": json.dumps(design)}
    first = client.post(route, data=form)
    assert first.status_code == 200, first.text
    identifier = first.json()["plan_id"]
    assert client.post(route, data=form).status_code == 409
    post = design | {"method": "POST", "path": "/auth/signup", "body": {"name": "Practice"}}
    revised = client.post(route, data={**form, "draft_id": identifier, "design": json.dumps(post)})
    assert revised.status_code == 200 and revised.json()["plan_id"] == identifier
    saved = client.get(f"/api/plans/{identifier}").json()
    assert saved["describe"]["design"]["method"] == "POST"
    model = saved["load_model"]
    model["thresholds"][0]["value"] = 450
    checkpoint = client.put(
        f"/api/projects/{project_id}/drafts/review?plan_id={identifier}", json={"payload": {"model": model}}
    )
    assert checkpoint.status_code == 200
    assert client.get(f"/api/plans/{identifier}").json()["review_draft"]["model"]["thresholds"][0]["value"] == 450
    assert client.post(f"/api/plan/{identifier}/generate", json={"tool": "k6", "load_model": model}).status_code == 200
    assert client.get(f"/api/plans/{identifier}").json()["review_draft"] is None


def test_run_activity_returns_scoped_local_checkpoint_and_saved_report(client, monkeypatch):
    import json
    from types import SimpleNamespace

    from perfagent.api import app as appmod
    from perfagent.api.run_checkpoints import record_launch
    from perfagent.db import RunResultRow, get_session
    from perfagent.db.models import RunCheckpointRow

    project_id = client.post("/api/projects", json={"name": "Live project"}).json()["project_id"]
    other_id = client.post("/api/projects", json={"name": "Other project"}).json()["project_id"]
    plan = client.post(
        f"/api/projects/{project_id}/guided-post",
        data={
            "test_name": "Local run activity",
            "design": json.dumps(_guided_design() | {"bindings": []}),
        },
    ).json()["plan_id"]
    script_id = client.post(f"/api/plan/{plan}/generate", json={"tool": "k6"}).json()["script_id"]
    record_launch("local-active", script_id, "http://127.0.0.1:8010", {"test_name": "Local run activity"})
    state = SimpleNamespace(status="running", snapshot={"active_vus": 38})
    monkeypatch.setattr(appmod, "get_run", lambda _: state)
    query = {"include_active": "true", "project_id": project_id}
    live = client.get("/api/runs", params=query).json()
    assert live["runs"] == []
    assert live["active_runs"][0]["stage"] == "running" and live["active_runs"][0]["plan_id"] == plan
    assert live["active_runs"][0]["active_vus"] == 38
    assert client.get("/api/runs", params=query | {"project_id": other_id}).json()["active_runs"] == []
    state.status = "finished"
    assert client.get("/api/runs", params=query).json()["active_runs"][0]["stage"] == "collecting"
    with get_session() as session:
        session.delete(session.get(RunCheckpointRow, "local-active"))
        session.add(
            RunResultRow(
                id="local-active",
                plan_id=plan,
                verdict="pass",
                report_json='{"status":"finished","execution":{"mode":"full"}}',
            )
        )
        session.commit()
    ready = client.get("/api/runs", params=query).json()
    assert ready["active_runs"] == [] and ready["runs"][0]["run_id"] == "local-active"


def test_current_verify_and_start_reject_a_stale_plan_revision(client):
    import json

    project = client.post("/api/projects", json={"name": "Approval revision"}).json()["project_id"]
    route = f"/api/projects/{project}/guided-post"
    design = _guided_design() | {"bindings": []}
    form = {"test_name": "Current approval", "design": json.dumps(design)}
    plan_id = client.post(route, data=form).json()["plan_id"]
    revision = client.get(f"/api/plans/{plan_id}").json()["load_model"]["guided_post_revision"]
    generated = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6"})
    assert generated.status_code == 200
    script = generated.json()["script_id"]
    recalibrated = client.get(f"/api/plans/{plan_id}").json()["load_model"]
    recalibrated["thresholds"][0]["value"] = 300
    replacement = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": recalibrated})
    assert replacement.status_code == 200 and replacement.json()["script_id"] != script
    assert (
        client.post("/api/preflight", json={"script_id": script, "expected_plan_revision": revision}).status_code == 409
    )
    script = replacement.json()["script_id"]
    resaved = client.post(route, data={**form, "draft_id": plan_id, "design": json.dumps(design | {"rate": 6})})
    assert resaved.status_code == 200
    assert (
        client.post("/api/preflight", json={"script_id": script, "expected_plan_revision": revision}).status_code == 409
    )
    assert client.post(f"/api/scripts/{script}/run", json={"expected_plan_revision": revision}).status_code == 409


def test_plan_review_counts_attached_data_columns(client):
    """A file attached in Review but not yet saved into the plan supplies its ${column} values."""
    model = {
        "target_base_url": "https://shop.example.test",
        "load_profile": {"stages": [{"duration_seconds": 10, "target_users": 1}]},
        "scenarios": [
            {
                "name": "Sign in",
                "weight": 1,
                "steps": [
                    {
                        "name": "Login",
                        "method": "POST",
                        "path": "/login",
                        "body": {"email": "${email}"},
                        "assertions": [{"kind": "status", "op": "eq", "value": "200"}],
                    }
                ],
            }
        ],
    }
    without = client.post("/api/plan-review", json={"load_model": model}).json()
    assert without["errors"] >= 1
    attached = client.post("/api/plan-review", json={"load_model": model, "data_columns": ["email", "password"]}).json()
    assert attached["errors"] == 0, attached["findings"]
