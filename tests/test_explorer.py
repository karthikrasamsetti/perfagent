"""The agent explores an API and builds a working journey (G2a).

Runs against the practice shop API on a real port. Exploration needs no k6; the last
test runs the explored journey on real k6 when a binary is installed.
"""

from __future__ import annotations

import json

import httpx
import pytest

from perfagent import explorer
from perfagent.explorer import ExploreRequest, explore, mask
from perfagent.importers.endpoints import parse_openapi
from perfagent.practice_api import app as practice
from perfagent.runner.k6_binary import find_k6
from tests.test_practice_api_acceptance import _endpoint, _run, shop  # noqa: F401  (fixture)
from tests.test_run_reliability import setup  # noqa: F401  (isolated SQLite app fixture)

ACCOUNT = {"email": "user001@practice.test", "password": "Practice-123"}


def _endpoints() -> list[dict]:
    spec = json.dumps(practice.app.openapi())
    return [{"method": e.method, "path": e.path, "example_body": e.example_body} for e in parse_openapi(spec).endpoints]


def _explore(shop, **overrides) -> dict:  # noqa: F811
    httpx.post(shop + "/practice/reset")
    request = {
        "target_base_url": shop,
        "endpoints": _endpoints(),
        "account": ACCOUNT,
        "site_kind": "test",
        "allow_writes": True,
    } | overrides
    return explore(ExploreRequest(**request))


def _step(result, name):
    return next(step for step in result["journey"]["steps"] if step["name"] == name)


def test_exploration_learns_the_shop_from_its_spec_and_one_account(shop):  # noqa: F811
    result = _explore(shop)
    assert result["requests_sent"] <= explorer.MAX_REQUESTS
    sign_in = result["journey"]["steps"][0]
    assert sign_in["name"] == "sign in" and sign_in["once_per_user"] is True
    assert sign_in["extract"] == [{"var": "token", "source": "json", "path": "access_token"}]
    assert {"cart_id", "product_id", "order_id", "token"} <= set(result["captured"])
    order = _step(result, "POST /orders")
    assert order["headers"] == {"Authorization": "Bearer ${token}", "Idempotency-Key": "${uuid}"}
    assert order["body"]["cart_id"] == "${cart_id}" and order["assertions"] == [{"kind": "status", "value": "201"}]
    assert _step(result, "POST /carts/{cart_id}/items")["path"] == "/carts/${cart_id}/items"
    assert _step(result, "GET /orders/{order_id}")["path"] == "/orders/${order_id}"
    assert _step(result, "GET /search")["query_params"] == {"q": "test"}
    names = [step["name"] for step in result["journey"]["steps"]]
    assert names.index("POST /carts/{cart_id}/items") < names.index("POST /orders")
    assert "POST /auth/refresh" not in names  # a refresh token works once; repeating it would fail
    assert result["failed"] == [
        {
            "method": "POST",
            "path": "/orders/{order_id}/receipt",
            "reason": "HTTP 422: file: Field required.",
        }
    ]
    assert [n["path"] for n in result["not_tried"]] == ["/oauth/token", "/practice/reset"]
    outcomes = [record["outcome"] for record in result["records"]]
    assert any("an Idempotency-Key header" in o for o in outcomes) and any("cart is empty" in o for o in outcomes)
    assert httpx.get(shop + "/practice/stats").json()["created"]["orders"] == 1


def test_records_never_show_passwords_or_tokens(shop):  # noqa: F811
    result = _explore(shop)
    shown = json.dumps(result["records"], ensure_ascii=False)
    assert "Practice-123" not in shown and "Bearer •••" in shown
    tokens = practice.STATE.tokens
    assert tokens and not any(token in shown for token in tokens)


@pytest.mark.parametrize(
    "overrides, reason",
    [
        ({"site_kind": "production"}, "the site is marked production"),
        ({"allow_writes": False}, "creating or changing data was not allowed"),
        ({"site_kind": "production", "allow_writes": True}, "the site is marked production"),
    ],
)
def test_no_data_is_created_on_production_or_without_permission(shop, overrides, reason):  # noqa: F811
    result = _explore(shop, **overrides)
    stats = httpx.get(shop + "/practice/stats").json()
    assert set(stats["created"]) <= {"logins"}  # signing in reads; nothing is created
    skipped = {(n["method"], n["path"]): n["reason"] for n in result["not_tried"]}
    assert "Review sign-in helper" in skipped[("POST", "/oauth/token")]
    assert reason in skipped[("POST", "/orders")] and reason in skipped[("POST", "/carts")]
    assert not [r for r in result["records"] if r["method"] in ("POST", "PUT", "PATCH") and r["path"] != "/auth/login"]


def test_exploration_stops_at_the_request_limit(shop, monkeypatch):  # noqa: F811
    monkeypatch.setattr(explorer, "MAX_REQUESTS", 5)
    many = [{"method": "GET", "path": f"/products/{n}"} for n in range(1, 21)]
    result = explore(ExploreRequest(target_base_url=shop, endpoints=many))
    assert result["requests_sent"] == 5
    assert sum("stopped at 5 requests" in n["reason"] for n in result["not_tried"]) == 15


def test_masking_hides_secret_fields_but_keeps_shape():
    assert mask({"password": "x", "nested": {"api_key": "k", "name": "Asha"}, "Authorization": "Bearer abc"}) == {
        "password": "•••",
        "nested": {"api_key": "•••", "name": "Asha"},
        "Authorization": "Bearer •••",
    }


def test_the_explore_route_is_documented_and_records_activity(setup, shop):  # noqa: F811
    client, *_ = setup
    httpx.post(shop + "/practice/reset")
    response = client.post(
        "/api/explore",
        json={"target_base_url": shop, "endpoints": _endpoints()[:3], "account": ACCOUNT},
    )
    assert response.status_code == 200, response.text
    assert client.get("/openapi.json").json()["paths"]["/api/explore"]["post"]["summary"]
    assert any(row["action"] == "api.explored" for row in client.get("/api/audit").json()["events"])


@pytest.mark.k6
@pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary")
def test_the_explored_journey_runs_on_real_k6_and_buys_things(setup, shop):  # noqa: F811
    client, engine, *_ = setup
    result = _explore(shop, account_columns=["email", "password"])
    steps = [step for step in result["journey"]["steps"] if not step["path"].startswith("/practice/")]
    assert steps[0]["body"] == {"email": "${email}", "password": "${password}"}
    run = _run(client, engine, shop, steps=steps)
    report, stats = run["report"], run["stats"]
    assert report["verdict"]["overall_passed"] is True, report["verdict"]
    orders = _endpoint(report, "POST /orders")
    assert orders["requests"] > 0 and orders["failed"] == 0
    assert stats["created"]["orders"] == orders["requests"] and stats["accounts_signed_in"] == 5


def test_a_plan_keeps_the_explored_journey_exactly(setup, shop):  # noqa: F811
    client, *_ = setup
    journey = _explore(shop)["journey"]
    response = client.post(
        "/api/plan",
        json={
            "target_base_url": shop,
            "goal": "Explored shop",
            "max_users": 5,
            "duration_seconds": 30,
            "endpoints": [{"method": "GET", "path": "/health"}],
            "explored_journey": journey,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["drafted_by"] == "exploration"
    steps = body["load_model"]["scenarios"][0]["steps"]
    assert [s["name"] for s in steps] == [s["name"] for s in journey["steps"]]
    assert steps[0]["once_per_user"] is True and body["load_model"]["load_profile"]["stages"]
    saved = client.get(f"/api/plans/{body['plan_id']}").json()
    assert saved["load_model"]["scenarios"][0]["steps"][0]["name"] == "sign in"


def test_exploring_twice_still_works_because_generated_values_are_fresh(shop):  # noqa: F811
    first = _explore(shop)
    second = explore(
        ExploreRequest(
            target_base_url=shop,
            endpoints=_endpoints(),
            account=ACCOUNT,
            site_kind="test",
            allow_writes=True,
        )
    )  # same shop, no reset
    for result in (first, second):
        assert [f["path"] for f in result["failed"]] == ["/orders/{order_id}/receipt"], result["failed"]
    assert httpx.get(shop + "/practice/stats").json()["created"]["orders"] == 2


def test_query_and_headers_from_the_tester_are_kept(monkeypatch):
    from perfagent.explorer import ExploreEndpoint

    ep = ExploreEndpoint(method="GET", path="/products", query_params={"page": "2"}, headers={"X-QA": "hello"})
    assert ep.query_params == {"page": "2"} and ep.headers == {"X-QA": "hello"}


def test_try_signs_in_from_the_attached_data_file_after_a_reload(setup, shop):  # noqa: F811
    """The browser keeps only the data file id; the password stays on the server."""
    client, *_ = setup
    httpx.post(shop + "/practice/reset")
    csv = "email,password\nuser001@practice.test,Practice-123\n"
    data = client.post("/api/data", files={"file": ("test-account.csv", csv, "text/csv")}).json()
    assert data["sample_rows"][0]["password"] != "Practice-123"
    body = {"target_base_url": shop, "endpoints": _endpoints(), "site_kind": "test", "allow_writes": True}
    without = client.post("/api/explore", json=body).json()
    with_file = client.post("/api/explore", json=body | {"data_file_id": data["data_file_id"]})
    assert with_file.status_code == 200, with_file.text
    result = with_file.json()
    assert result["worked"] > without["worked"]
    sign_in = result["journey"]["steps"][0]
    assert sign_in["name"] == "sign in"
    # The journey sends the data-file columns, never the stored password itself.
    assert sign_in["body"] == {"email": "${email}", "password": "${password}"}
    assert client.post("/api/explore", json=body | {"data_file_id": "missing"}).status_code == 404


def test_a_request_that_needs_sign_in_finds_the_login_with_the_account(shop):  # noqa: F811
    """Regression from real use: only GETs and an account were given, so /search got 401 three times."""
    endpoints = [
        {"method": "GET", "path": "/products"},
        {"method": "GET", "path": "/search", "query_params": {"q": "shoes"}},
        {"method": "GET", "path": "/products/1"},
    ]
    result = _explore(shop, endpoints=endpoints, allow_writes=False)
    assert result["failed"] == []
    steps = result["journey"]["steps"]
    assert steps[0]["name"] == "sign in" and steps[0]["path"] == "/auth/login" and steps[0]["once_per_user"]
    assert _step(result, "GET /search")["headers"]["Authorization"] == "Bearer ${token}"
    assert "Practice-123" not in json.dumps(result["records"])
    # The reply named /auth/login, so no other sign-in path was tried first.
    assert result["requests_sent"] == 5


def test_without_a_password_sign_in_is_not_promised(shop):  # noqa: F811
    endpoints = [{"method": "GET", "path": "/search", "query_params": {"q": "shoes"}}]
    result = _explore(shop, endpoints=endpoints, account={"email": "user001@practice.test"})
    assert result["requests_sent"] == 1
    assert "Give a test account with its password" in result["failed"][0]["reason"]
    assert not any("trying again after signing in" in r["outcome"] for r in result["records"])
