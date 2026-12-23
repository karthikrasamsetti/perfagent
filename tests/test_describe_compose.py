"""Describe: find the site's API description and compose the journey the notes describe."""

from __future__ import annotations

import importlib
import json

import httpx
import pytest

from perfagent.describe import discover
from perfagent.describe.compose import ChosenJourney, ChosenStep, compose, from_recorded
from perfagent.importers.endpoints import import_endpoints, parse_openapi
from perfagent.practice_api.app import app as practice_app

SALE = "Check the shop holds up during a sale: people browse products, add to cart and order."
JOURNEY = [
    ("POST", "/auth/login"),
    ("GET", "/products"),
    ("POST", "/carts"),
    ("POST", "/carts/${cart_id}/items"),
    ("POST", "/orders"),
]


@pytest.fixture(scope="module")
def shop():
    return parse_openapi(json.dumps(practice_app.openapi())).endpoints


def _index(endpoints, method, path):
    return next(i for i, ep in enumerate(endpoints) if (ep.method, ep.path) == (method, path))


class Chooser:
    """A fake AI that returns the given catalogue numbers and records what it was sent."""

    def __init__(self, picks):
        self.picks, self.sent = picks, ""

    def structured(self, *, response_model, system, user):
        self.sent = system + user
        return ChosenJourney(steps=[ChosenStep(index=i, why="Part of the sale.") for i in self.picks])


def _shape(composed):
    return [(s["method"], s["path"]) for s in composed.steps]


def test_sale_notes_give_the_shop_journey_without_ai(shop):
    composed = compose(shop, SALE)
    assert _shape(composed) == JOURNEY
    login, _, _, items, order = composed.steps
    assert login["body"] == {"email": "${email}", "password": "${password}"}
    assert items["body"]["product_id"] == "${product_id}"
    assert order["body"]["cart_id"] == "${cart_id}"
    assert order["headers"] == {"Idempotency-Key": "${uuid}"}
    assert composed.needs == [{"kind": "account", "columns": ["email", "password"]}]
    assert all(s["why"] for s in composed.steps)


def test_unsafe_and_unrelated_operations_are_left_out_with_reasons(shop):
    left = {(x["method"], x["path"]): x["reason"] for x in compose(shop, SALE).left_out}
    assert "resets" in left[("POST", "/practice/reset")]
    assert "service check" in left[("GET", "/health")]
    assert "file" in left[("GET", "/practice/users.csv")]
    assert "Uploads" in left[("POST", "/orders/{order_id}/receipt")]
    assert "accounts" in left[("POST", "/auth/signup")]
    assert "Machine sign-in" in left[("POST", "/oauth/token")]
    assert left[("GET", "/search")] == "Not in your notes"
    assert len(left) + len(JOURNEY) == len(shop)


def test_ai_choice_is_ordered_wired_and_cannot_add_unsafe_or_invented_steps(shop):
    picks = [
        _index(shop, "POST", "/orders"),
        _index(shop, "POST", "/practice/reset"),
        140,  # in range, but no such operation
        _index(shop, "POST", "/carts/{cart_id}/items"),
        _index(shop, "GET", "/products"),
    ]
    ai = Chooser(picks)
    composed = compose(shop, SALE, provider=ai)
    assert composed.chosen_by == "ai"
    # Sign-in and POST /carts are added because the chosen steps need them.
    assert _shape(composed) == JOURNEY
    assert "Practice-123" not in ai.sent and "practice.test" not in ai.sent
    assert "Practice-123" not in json.dumps(composed.steps)
    assert "REDACTED" not in json.dumps(composed.steps)


def test_a_failing_ai_falls_back_to_the_word_match(shop):
    class Broken:
        def structured(self, **_):
            raise ValueError("down")

    assert _shape(compose(shop, SALE, provider=Broken())) == JOURNEY


def test_vague_notes_choose_nothing_and_list_everything_left_out(shop):
    composed = compose(shop, "Make sure it is fast.")
    assert composed.steps == [] and len(composed.left_out) == len(shop)


def test_recorded_requests_keep_their_order_and_drop_unsafe_ones():
    har = {
        "log": {
            "entries": [
                {
                    "request": {"method": "GET", "url": "https://shop.test/products", "headers": []},
                    "response": {"status": 200},
                },
                {
                    "request": {"method": "POST", "url": "https://shop.test/practice/reset", "headers": []},
                    "response": {"status": 200},
                },
                {
                    "request": {"method": "GET", "url": "https://shop.test/products/7", "headers": []},
                    "response": {"status": 200},
                },
            ]
        }
    }
    composed = from_recorded(import_endpoints("trace.har", json.dumps(har)).endpoints)
    assert [s["path"] for s in composed.steps] == ["/products", "/products/7"]
    assert composed.left_out[0]["path"] == "/practice/reset"


# ---------------------------------------------------------------- discovery


def test_discovery_reads_only_well_known_paths_with_get_and_no_credentials():
    seen = []
    spec = json.dumps(practice_app.openapi())

    def handler(request: httpx.Request):
        seen.append(request)
        if request.url.path == "/swagger.json":
            return httpx.Response(200, text=spec)
        return httpx.Response(404)

    found = discover.fetch_description("http://shop.test:8010/some/page", transport=httpx.MockTransport(handler))
    assert found.url == "http://shop.test:8010/swagger.json"
    assert [r.url.path for r in seen] == ["/openapi.json", "/swagger.json"]
    assert all(r.method == "GET" for r in seen)
    assert all("authorization" not in r.headers and "cookie" not in r.headers for r in seen)


def test_discovery_does_not_follow_redirects_or_accept_other_pages():
    def handler(request: httpx.Request):
        if request.url.path == "/openapi.json":
            return httpx.Response(302, headers={"Location": "https://elsewhere.test/openapi.json"})
        return httpx.Response(200, text="<html>not an API description</html>")

    found = discover.fetch_description("https://shop.test", transport=httpx.MockTransport(handler))
    assert found.content == "" and len(found.tried) == 4


def test_discovery_stops_at_the_size_cap(monkeypatch):
    monkeypatch.setattr(discover, "MAX_BYTES", 100)
    big = '{"openapi": "3.0.0", "paths": {' + " " * 500 + "}}"
    found = discover.fetch_description(
        "https://shop.test", transport=httpx.MockTransport(lambda r: httpx.Response(200, text=big))
    )
    assert found.content == ""


@pytest.mark.parametrize("url", ["ftp://shop.test", "https://user:pw@shop.test", "shop.test"])
def test_discovery_refuses_addresses_that_are_not_plain_sites(url):
    with pytest.raises(ValueError):
        discover.origin_of(url)


# ---------------------------------------------------------------- the route


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from sqlalchemy import create_engine

    from perfagent.db import models as dbmodels

    dbmodels._engine = None
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    dbmodels.Base.metadata.create_all(engine)
    monkeypatch.setattr(dbmodels, "get_engine", lambda *_a, **_k: engine)
    from perfagent.api import app as appmod

    importlib.reload(appmod)
    monkeypatch.setattr(appmod, "build_provider", lambda *_a, **_k: None)
    from fastapi.testclient import TestClient

    return TestClient(appmod.app)


def _project(client, target="http://127.0.0.1:8010"):
    return client.post("/api/projects", json={"name": "Shop", "target_url": target}).json()["project_id"]


def test_read_finds_the_project_sites_description_and_composes_the_sale(client, monkeypatch):
    asked = []

    def fake_fetch(origin):
        asked.append(origin)
        return discover.Discovery(
            origin=origin, url=origin + "/openapi.json", content=json.dumps(practice_app.openapi())
        )

    monkeypatch.setattr(discover, "fetch_description", fake_fetch)
    project = _project(client)
    reply = client.post(f"/api/projects/{project}/describe/read", data={"notes": SALE})
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert asked == ["http://127.0.0.1:8010"]
    assert body["target"] == "http://127.0.0.1:8010"
    assert body["source"] == {"kind": "openapi", "url": "http://127.0.0.1:8010/openapi.json", "operations": 18}
    assert [(s["method"], s["path"]) for s in body["steps"]] == JOURNEY
    assert body["needs"][0]["kind"] == "account"
    assert "REDACTED" not in reply.text and "Practice-123" not in reply.text


def test_an_address_on_another_site_is_the_target_but_is_never_searched(client, monkeypatch):
    monkeypatch.setattr(discover, "fetch_description", lambda origin: pytest.fail("must not fetch"))
    project = _project(client)
    reply = client.post(f"/api/projects/{project}/describe/read", data={"notes": "Load https://elsewhere.test/shop"})
    assert reply.status_code == 200, reply.text
    assert reply.json()["target"] == "https://elsewhere.test"
    # The page says it looked only on the project's site, not that there is no description.
    assert reply.json()["source"] == {"kind": "none", "project_site": "http://127.0.0.1:8010"}


def test_read_with_a_file_uses_the_file_and_fetches_nothing(client, monkeypatch):
    monkeypatch.setattr(discover, "fetch_description", lambda origin: pytest.fail("must not fetch"))
    project = _project(client)
    spec = json.dumps(practice_app.openapi()).encode()
    reply = client.post(
        f"/api/projects/{project}/describe/read",
        data={"notes": SALE},
        files={"file": ("openapi.json", spec, "application/json")},
    )
    assert reply.status_code == 200, reply.text
    assert [(s["method"], s["path"]) for s in reply.json()["steps"]] == JOURNEY


def test_the_composed_journey_drafts_a_plan_that_captures_every_value(client, shop):
    composed = compose(shop, SALE)
    endpoints = [
        {
            "method": s["method"],
            "path": s["path"],
            "example_body": s["body"],
            "headers": s["headers"],
            "response_fields": s["response_fields"] or None,
            "expected_statuses": s["expected_statuses"] or None,
        }
        for s in composed.steps
    ]
    reply = client.post(
        "/api/plan",
        json={
            "goal": SALE,
            "test_name": "Sale",
            "target_base_url": "http://127.0.0.1:8010",
            "endpoints": endpoints,
            "max_users": 5,
            "duration_seconds": 30,
        },
    )
    assert reply.status_code == 200, reply.text
    model = reply.json()["load_model"]
    steps = [st for sc in model["scenarios"] for st in sc["steps"]]
    captured = {e["var"] for st in steps for e in st.get("extract") or []}
    assert {"token", "cart_id", "product_id"} <= captured
    assert model["headers"]["Authorization"] == "Bearer ${token}"


def test_an_uploaded_account_file_never_shows_the_password_back(client):
    reply = client.post(
        "/api/data", files={"file": ("test-account.csv", b"email,password\nqa@shop.test,Secret-123\n", "text/csv")}
    )
    assert reply.status_code == 200, reply.text
    assert reply.json()["sample_rows"] == [{"email": "qa@shop.test", "password": "•••"}]
    assert "Secret-123" not in reply.text


def test_the_account_file_chosen_while_describing_is_saved_with_the_test(client):
    data = client.post(
        "/api/data", files={"file": ("test-account.csv", b"email,password\nqa@shop.test,Secret-123\n", "text/csv")}
    ).json()
    body = {
        "test_name": "Signed in",
        "target_base_url": "http://127.0.0.1:8010",
        "endpoints": [
            {"method": "POST", "path": "/auth/login", "example_body": {"email": "${email}", "password": "${password}"}}
        ],
        "max_users": 1,
        "duration_seconds": 10,
    }
    reply = client.post("/api/plan", json={**body, "data_file_id": data["data_file_id"], "data_row_mode": "unique"})
    assert reply.status_code == 200, reply.text
    saved = client.get(f"/api/plans/{reply.json()['plan_id']}").json()["load_model"]["data_file"]
    assert saved["data_file_id"] == data["data_file_id"]
    assert saved["fields"] == ["email", "password"] and saved["row_mode"] == "unique"
    missing = client.post("/api/plan", json={**body, "test_name": "Other", "data_file_id": "nope"})
    assert missing.status_code == 404


@pytest.mark.parametrize(
    ("typed", "planned"),
    [
        ("/carts/{cart_id}/items", "/carts/${cart_id}/items"),
        ("/products/{id}", "/products/${product_id}"),
        ("/carts/${cart_id}", "/carts/${cart_id}"),
    ],
)
def test_a_path_parameter_typed_as_in_an_api_description_becomes_a_saved_value(typed, planned):
    from perfagent.planner.spec import EndpointSpec

    assert EndpointSpec(method="POST", path=typed).path == planned


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("http://localhost:8010", "http://127.0.0.1:8010", True),
        ("http://[::1]:8010", "http://localhost:8010", True),
        ("http://LOCALHOST:8010/shop", "http://127.0.0.1:8010", True),
        ("https://shop.test", "https://shop.test:443", True),
        ("http://localhost:8010", "http://127.0.0.1:8011", False),
        ("http://localhost:8010", "https://127.0.0.1:8010", False),
        ("http://shop.test", "http://localhost", False),
    ],
)
def test_localhost_and_127_0_0_1_are_the_same_site(a, b, same):
    assert discover.same_site(a, b) is same


def test_a_localhost_address_reads_a_127_0_0_1_projects_description(client, monkeypatch):
    asked = []

    def fake_fetch(origin):
        asked.append(origin)
        return discover.Discovery(origin=origin, tried=[("/openapi.json", 404)])

    monkeypatch.setattr(discover, "fetch_description", fake_fetch)
    project = _project(client)
    reply = client.post(
        f"/api/projects/{project}/describe/read", data={"notes": "Target: http://localhost:8010 shoppers"}
    )
    assert reply.status_code == 200, reply.text
    assert asked == ["http://localhost:8010"]
    assert reply.json()["source"] == {"kind": "none", "looked_on": "http://localhost:8010"}


def test_a_plan_keeps_the_ramp_stages_and_pause_from_the_notes(client):
    reply = client.post(
        "/api/plan",
        json={
            "goal": "Catalogue Browse",
            "test_name": "Catalogue Browse",
            "target_base_url": "http://127.0.0.1:8010",
            "endpoints": [
                {"method": "GET", "path": "/products", "query_params": {"page": "${randomInt(1,10)}", "size": "20"}},
                {"method": "GET", "path": "/products/${randomInt(1,50)}"},
            ],
            "test_intent": "release",
            "profile_type": "ramp",
            "max_users": 10,
            "duration_seconds": 60,
            "stages": [
                {"duration_seconds": 20, "target_users": 10},
                {"duration_seconds": 20, "target_users": 10},
                {"duration_seconds": 20, "target_users": 0},
            ],
            "think_time": {"min_seconds": 1, "max_seconds": 3},
        },
    )
    assert reply.status_code == 200, reply.text
    model = reply.json()["load_model"]
    assert [(s["duration_seconds"], s["target_users"]) for s in model["load_profile"]["stages"]] == [
        (20, 10),
        (20, 10),
        (20, 0),
    ]
    assert all(sc["think_time"] == {"min_seconds": 1.0, "max_seconds": 3.0} for sc in model["scenarios"])
    steps = model["scenarios"][0]["steps"]
    assert steps[0]["query_params"]["page"] == "${randomInt(1,10)}"
    assert steps[1]["path"] == "/products/${randomInt(1,50)}"


def test_a_plan_pause_from_the_notes_replaces_the_default(client):
    base = {
        "goal": "g",
        "test_name": "Pause",
        "target_base_url": "http://127.0.0.1:8010",
        "endpoints": [{"method": "GET", "path": "/products"}],
        "max_users": 2,
        "duration_seconds": 10,
    }
    reply = client.post("/api/plan", json={**base, "think_time": {"min_seconds": 0.5, "max_seconds": 0.5}})
    assert reply.status_code == 200, reply.text
    assert reply.json()["load_model"]["scenarios"][0]["think_time"] == {"min_seconds": 0.5, "max_seconds": 0.5}
    bad = client.post(
        "/api/plan", json={**base, "test_name": "Bad", "think_time": {"min_seconds": 3, "max_seconds": 1}}
    )
    assert bad.status_code == 422
