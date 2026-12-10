"""Phase A3/A4: import evidence reaches the planner; rationale and assumptions are truthful."""

from __future__ import annotations

import json

from perfagent.contracts.load_model import (
    Assertion,
    ExecutorOptions,
    LoadModel,
    LoadProfile,
    LoadProfileType,
    Scenario,
    Stage,
    Step,
    Threshold,
)
from perfagent.importers import import_endpoints
from perfagent.plan_summary import plan_rationale
from perfagent.planner.assumptions import plan_assumptions
from perfagent.planner.planner import draft_plan, draft_plan_without_ai
from perfagent.planner.profile import build_profile
from perfagent.planner.prompts import build_user_prompt
from perfagent.planner.review import blocking, review_plan
from perfagent.planner.spec import EndpointSpec, PlanRequest

TOKEN = "eyJhbGciOi.secretpart.sig123"


def _entry(method, url, status=200, body=None, response=None, headers=None):
    entry = {
        "request": {"method": method, "url": url, "headers": headers or []},
        "response": {
            "status": status,
            "headers": [],
            "content": {"mimeType": "application/json", "text": json.dumps(response) if response is not None else ""},
        },
    }
    if body is not None:
        entry["request"]["postData"] = {"text": json.dumps(body)}
    return entry


def _shop_har() -> str:
    auth = [{"name": "Authorization", "value": f"Bearer {TOKEN}"}]
    entries = [
        _entry(
            "POST", "https://shop.test/api/login", 200, {"user": "alice"}, {"access_token": TOKEN, "user": {"id": 7}}
        )
    ]
    entries += [
        _entry("GET", "https://shop.test/api/products", 200, response={"items": [{"sku": "SKU-1001"}]}, headers=auth)
        for _ in range(6)
    ]
    entries.append(_entry("GET", "https://shop.test/app.js"))
    entries.append(
        _entry(
            "POST",
            "https://shop.test/api/orders",
            201,
            {"sku": "SKU-1001", "qty": 1},
            {"id": 98765, "status": "pending"},
            headers=auth,
        )
    )
    entries.append(_entry("GET", "https://shop.test/api/orders/98765", 200, response={"id": 98765}, headers=auth))
    return json.dumps({"log": {"entries": entries}})


def _request(result, **kwargs) -> PlanRequest:
    return PlanRequest(
        target_base_url=result.base_url,
        max_users=10,
        duration_seconds=120,
        endpoints=[EndpointSpec(**e) for e in result.to_dict()["endpoints"]],
        **kwargs,
    )


# ---------- importers -> evidence ----------


def test_openapi_import_reads_statuses_and_response_fields_through_refs():
    spec = json.dumps(
        {
            "openapi": "3.0.0",
            "servers": [{"url": "https://api.test"}],
            "components": {
                "schemas": {
                    "Order": {
                        "type": "object",
                        "required": ["id"],
                        "properties": {
                            "status": {"type": "string"},
                            "id": {"type": "integer"},
                            "total": {"type": "object", "properties": {"amount": {"type": "number"}}},
                        },
                    },
                    "NewOrder": {"type": "object", "properties": {"sku": {"type": "string"}}},
                }
            },
            "paths": {
                "/orders": {
                    "post": {
                        "requestBody": {
                            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/NewOrder"}}}
                        },
                        "responses": {
                            "201": {
                                "description": "made",
                                "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Order"}}},
                            },
                            "400": {"description": "bad"},
                        },
                    },
                    "get": {
                        "responses": {
                            "200": {
                                "content": {
                                    "application/json": {
                                        "schema": {"type": "array", "items": {"$ref": "#/components/schemas/Order"}}
                                    }
                                }
                            }
                        }
                    },
                },
            },
        }
    )
    result = import_endpoints("api.json", spec)
    create = next(e for e in result.endpoints if e.method == "POST")
    assert create.expected_statuses == [201]
    assert create.response_fields == ["id", "status", "total", "total.amount"]
    assert create.example_body == {"sku": "string"}
    listing = next(e for e in result.endpoints if e.method == "GET")
    assert listing.expected_statuses == [200] and listing.response_fields == []
    assert result.to_dict()["endpoints"][0]["evidence_source"] == "openapi"


def test_har_import_counts_calls_and_turns_reused_values_into_captures():
    result = import_endpoints("shop.har", _shop_har())
    by_key = {(e.method, e.path): e for e in result.endpoints}
    assert list(by_key) == [
        ("POST", "/api/login"),
        ("GET", "/api/products"),
        ("POST", "/api/orders"),
        ("GET", "/api/orders/${order_id}"),
    ]
    assert by_key[("GET", "/api/products")].call_count == 6
    assert by_key[("POST", "/api/orders")].expected_statuses == [201]
    assert by_key[("POST", "/api/login")].response_fields == ["access_token", "user", "user.id"]
    order = by_key[("POST", "/api/orders")]
    assert order.example_body == {"sku": "${sku}", "qty": 1}
    links = {(c["var"], c["used_in"]) for c in by_key[("GET", "/api/orders/${order_id}")].correlations}
    assert links == {("order_id", "path"), ("access_token", "header")}
    header = next(c for c in order.correlations if c["used_in"] == "header")
    assert header["header_value"] == "Bearer ${access_token}" and header["source_path"] == "access_token"
    # Recorded secret values are never copied into the import result.
    assert TOKEN not in json.dumps(result.to_dict()) and "98765" not in json.dumps(result.to_dict())


def test_har_values_the_user_sent_first_are_not_treated_as_correlations():
    har = json.dumps(
        {
            "log": {
                "entries": [
                    _entry("POST", "https://a.test/search", 200, {"term": "widgets-2024"}, {"term": "widgets-2024"}),
                    _entry("GET", "https://a.test/items/widgets-2024", 200, response={}),
                ]
            }
        }
    )
    result = import_endpoints("a.har", har)
    assert [e.path for e in result.endpoints] == ["/search", "/items/widgets-2024"]
    assert all(not e.correlations for e in result.endpoints)


def test_har_paging_chains_each_page_to_the_previous_response():
    har = json.dumps(
        {
            "log": {
                "entries": [
                    _entry("GET", "https://a.test/pages/page-0001", 200, response={"next": "page-0002"}),
                    _entry("GET", "https://a.test/pages/page-0002", 200, response={"next": "page-0003"}),
                    _entry("GET", "https://a.test/pages/page-0003", 200, response={"next": "page-0004"}),
                ]
            }
        }
    )
    result = import_endpoints("a.har", har)
    # Each page's id comes from the previous page's response; no request captures its own input.
    assert [e.path for e in result.endpoints] == ["/pages/page-0001", "/pages/${next}", "/pages/${next_2}"]
    request = _request(result)
    assert not blocking(review_plan(draft_plan_without_ai(request).load_model))


def test_postman_import_reads_test_scripts_counts_and_saved_responses():
    col = json.dumps(
        {
            "info": {"_postman_id": "1", "name": "C", "schema": "x"},
            "item": [
                {
                    "name": "Login",
                    "request": {"method": "POST", "url": {"raw": "https://a.test/login", "path": ["login"]}},
                    "event": [
                        {
                            "listen": "test",
                            "script": {
                                "exec": [
                                    "var data = pm.response.json();",
                                    'pm.environment.set("token", data.access_token);',
                                ]
                            },
                        }
                    ],
                    "response": [{"code": 200, "body": '{"access_token": "x"}'}],
                },
                {
                    "name": "Create",
                    "request": {
                        "method": "POST",
                        "url": {"path": ["orders"]},
                        "header": [{"key": "Authorization", "value": "Bearer {{token}}"}],
                    },
                    "event": [
                        {
                            "listen": "test",
                            "script": {"exec": "pm.collectionVariables.set('order_id', pm.response.json().data.id);"},
                        }
                    ],
                },
                {"name": "Get", "request": {"method": "GET", "url": {"path": ["orders", "{{order_id}}"]}}},
                {"name": "Get again", "request": {"method": "GET", "url": {"path": ["orders", "{{order_id}}"]}}},
            ],
        }
    )
    result = import_endpoints("c.json", col)
    login, create, get, _again = result.endpoints
    assert login.expected_statuses == [200] and login.response_fields == ["access_token"]
    assert get.call_count == 2 and login.call_count == 1
    assert create.correlations == [
        {
            "var": "token",
            "from_method": "POST",
            "from_path": "/login",
            "source": "json",
            "source_path": "access_token",
            "used_in": "header",
            "field": "Authorization",
            "header_value": "Bearer ${token}",
        }
    ]
    assert get.correlations[0]["source_path"] == "data.id" and get.correlations[0]["used_in"] == "path"


# ---------- rules draft with evidence ----------


def test_rules_draft_wires_captures_checks_and_weights_from_a_recording():
    result = import_endpoints("shop.har", _shop_har())
    request = _request(result)
    model = draft_plan_without_ai(request).load_model
    main = model.scenarios[0]
    assert [e.var for e in main.steps[0].extract] == ["access_token"]
    assert [e.var for e in main.steps[2].extract] == ["order_id"]
    assert main.steps[2].assertions[0] == Assertion(kind="status", op="eq", value="201")
    assert model.headers["Authorization"] == "Bearer ${access_token}"
    findings = review_plan(model)
    assert not blocking(findings), findings
    assert not {"unresolved_value", "capture_order", "no_checks"} & {f.code for f in findings}

    frequent = model.scenarios[1]
    assert frequent.name == "Frequent requests" and frequent.weight == 5.0
    assert [(s.method.value, s.path) for s in frequent.steps] == [("POST", "/api/login"), ("GET", "/api/products")]


def test_user_checks_win_over_evidence_and_plain_requests_are_unchanged():
    mine = [Assertion(kind="json_path", op="exists", path="ok")]
    request = PlanRequest(
        target_base_url="http://a.test",
        max_users=2,
        duration_seconds=30,
        endpoints=[
            EndpointSpec(method="POST", path="/a", assertions=mine, expected_statuses=[201], response_fields=["id"]),
            EndpointSpec(method="GET", path="/b"),
        ],
    )
    model = draft_plan_without_ai(request).load_model
    assert model.scenarios[0].steps[0].assertions == mine
    assert model.scenarios[0].steps[1].assertions == [] and model.scenarios[0].steps[1].extract == []
    assert len(model.scenarios) == 1 and model.headers == {}


def test_ai_draft_gets_evidence_in_the_prompt_and_missing_captures_added_in_code():
    result = import_endpoints("shop.har", _shop_har())
    request = _request(result)
    prompt = build_user_prompt(request)
    assert "seen 6 times in the recording" in prompt
    assert "sends ${order_id} in path from POST /api/orders response field id" in prompt
    assert TOKEN not in prompt

    class Fake:
        name = "fake"

        def structured(self, *, response_model, system, user):
            assert "EVIDENCE" in system
            steps = [Step(name=f"s{i}", method=e.method, path=e.path) for i, e in enumerate(request.endpoints)]
            return LoadModel(
                target_base_url="http://wrong",
                scenarios=[Scenario(name="Shop", steps=steps)],
                load_profile=build_profile(LoadProfileType.RAMP, 1, 10),
            )

    model = draft_plan(request, Fake()).load_model
    assert not blocking(review_plan(model))
    assert [e.var for e in model.scenarios[0].steps[2].extract] == ["order_id"]
    items = plan_assumptions(request, model, "ai")
    assert any(i["source"] == "inferred" and "AI grouped" in i["text"] and "call counts" in i["text"] for i in items)


# ---------- rationale ----------


def _model(profile, **kwargs):
    return LoadModel(
        target_base_url="http://a.test",
        load_profile=profile,
        scenarios=[Scenario(name="Browse", steps=[Step(name="home", path="/")])],
        **kwargs,
    )


def test_rationale_describes_the_actual_profile():
    spike = plan_rationale(
        _model(
            build_profile(LoadProfileType.SPIKE, 50, 100), thresholds=[Threshold(metric="p95_ms", op="<=", value=800)]
        )
    )
    assert "ramps up, holds" not in spike
    assert "ramp up to 10 over 25s, then rise to 50 over 5s" in spike and "spike test" in spike
    assert "p95 latency ≤ 800 ms" in spike

    rate = plan_rationale(
        _model(LoadProfile(stages=[Stage(duration_seconds=90, target_users=20)], arrival_rate=30, pre_allocated_vus=20))
    )
    assert "k6 starts 30 journeys per second for 1m 30s" in rate and "20 virtual users" in rate

    fixed = plan_rationale(
        _model(
            LoadProfile(
                stages=[Stage(duration_seconds=60, target_users=4)],
                executor_options=ExecutorOptions(executor="per-vu-iterations", iterations=5),
            )
        )
    )
    assert "Each of 4 virtual users runs the journey 5 times (20 runs in all)" in fixed
    assert "One journey, “Browse”, runs 1 request in order." in fixed


# ---------- assumptions ----------


def test_assumptions_label_what_came_from_the_user_and_what_is_default():
    request = PlanRequest(target_base_url="http://a.test", endpoints=[EndpointSpec(path="/")])
    model = draft_plan_without_ai(request).load_model
    items = plan_assumptions(request, model, "rules")
    by_field = {i.get("field"): i for i in items}
    assert by_field["target_base_url"]["source"] == "you"
    assert by_field["scenarios[0].think_time"]["source"] == "default"
    assert by_field["thresholds"]["source"] == "default"
    assert any(i["source"] == "default" and "default check" in i["text"] for i in items)
    assert all(set(i) <= {"text", "source", "field"} and i["source"] in {"you", "inferred", "default"} for i in items)

    chosen = PlanRequest(
        target_base_url="http://a.test",
        endpoints=[EndpointSpec(path="/")],
        max_users=7,
        profile_type="spike",
        thresholds=[Threshold(metric="error_rate", op="<", value=0.01)],
    )
    chosen_items = plan_assumptions(chosen, draft_plan_without_ai(chosen).load_model, "rules")
    assert {i["text"]: i["source"] for i in chosen_items}["Peak of 7 virtual users."] == "you"
    assert next(i for i in chosen_items if i.get("field") == "thresholds")["source"] == "you"
    assert next(i for i in chosen_items if i.get("field") == "load_profile.type")["source"] == "you"


def test_api_plan_returns_assumptions_and_evidence_checks(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from perfagent.api import app as appmod
    from perfagent.db import models as dbmodels
    from tests.test_api import _make_engine

    # A throwaway database: never the workspace configured in .env.
    dbmodels._engine = None
    monkeypatch.setattr(dbmodels, "get_engine", lambda *_a, **_k: _make_engine(f"sqlite:///{tmp_path / 'a3.db'}"))

    def no_provider(*_args, **_kwargs):
        raise ValueError("OPENAI_API_KEY is not set (see .env).")

    monkeypatch.setattr(appmod, "build_provider", no_provider)
    client = TestClient(appmod.app)
    imported = client.post("/api/import-endpoints", files={"file": ("shop.har", _shop_har(), "application/json")})
    assert imported.status_code == 200, imported.text
    payload = imported.json()
    response = client.post(
        "/api/plan",
        json={
            "target_base_url": payload["base_url"],
            "max_users": 2,
            "duration_seconds": 30,
            "endpoints": payload["endpoints"],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["drafted_by"] == "rules"
    assert body["assumptions"] and {"text", "source"} <= set(body["assumptions"][0])
    assert any(i["source"] == "inferred" and "recording" in i["text"] for i in body["assumptions"])
    assert not [f for f in body["findings"] if f["severity"] == "error"]
    assert "Frequent requests" in body["rationale"]
