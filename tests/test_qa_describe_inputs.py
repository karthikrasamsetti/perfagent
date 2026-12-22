"""QA 2026-12-22, area B: Describe accepts what testers already have.

Browser "Copy as cURL" (B-1), Postman collections with {{base}} (B-2), the request preview's
secret columns (B-3), an OpenAPI file on its own (B-7), a cURL sign-in body (B-8), dropped
sign-in headers said out loud (B-14), OpenAPI placeholder text (B-17) and the sign-in token
field guessed without Try.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest

from perfagent.describe.compose import compose, from_recorded
from perfagent.importers.endpoints import import_endpoints, parse_openapi
from perfagent.practice_api.app import app as practice_app

FIXTURES = Path(__file__).parent / "fixtures" / "describe"
SHOP = "http://127.0.0.1:8010"
DEVTOOLS_CURL = (
    "curl 'http://127.0.0.1:8010/search?q=mug&limit=5' \\\n"
    "  -H 'Accept: application/json' \\\n"
    "  -H 'Accept-Language: en-GB,en;q=0.9' \\\n"
    "  -H 'Cookie: session=COOKIE-SECRET-1' \\\n"
    "  -H 'Referer: http://127.0.0.1:8010/' \\\n"
    '  -H \'sec-ch-ua: "Chromium";v="131"\' \\\n'
    "  -H 'User-Agent: Mozilla/5.0'"
)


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
    from perfagent.describe import discover

    monkeypatch.setattr(discover, "fetch_description", lambda origin: pytest.fail("must not fetch"))
    from fastapi.testclient import TestClient

    return TestClient(appmod.app)


def _project(client):
    return client.post("/api/projects", json={"name": "Shop", "target_url": SHOP}).json()["project_id"]


def _read(client, filename, content, notes=""):
    project = _project(client)
    return client.post(
        f"/api/projects/{project}/describe/read",
        data={"notes": notes},
        files={"file": (filename, content.encode() if isinstance(content, str) else content, "text/plain")},
    )


# ---------------------------------------------------------------- B-1 cURL with a credential


def test_a_curl_with_an_authorization_header_is_read_and_the_header_is_named(client):
    reply = _read(client, "request.curl", (FIXTURES / "browser-copy.curl").read_text())
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["target"] == SHOP
    [step] = body["steps"]
    assert (step["method"], step["path"]) == ("GET", "/search")
    assert step["query_params"] == {"q": "mug", "limit": "5", "sort": "price asc"}
    assert step["headers"] == {"Accept": "application/json"}
    assert "CURLSECRET-777" not in reply.text
    assert any("Authorization" in notice for notice in body["notices"])


def test_a_browser_copy_as_curl_with_a_cookie_is_read(client):
    reply = _read(client, "request.curl", DEVTOOLS_CURL)
    assert reply.status_code == 200, reply.text
    body = reply.json()
    [step] = body["steps"]
    assert step["path"] == "/search" and step["query_params"] == {"q": "mug", "limit": "5"}
    assert "COOKIE-SECRET-1" not in reply.text
    assert not {k.lower() for k in step["headers"]} & {"cookie", "referer", "sec-ch-ua", "accept-language"}
    assert any("Cookie" in notice for notice in body["notices"])


def test_quick_import_keeps_a_curl_with_a_credential_and_says_what_was_left_out(client):
    reply = client.post(
        "/api/describe/import",
        files={"file": ("request.curl", (FIXTURES / "browser-copy.curl").read_bytes())},
    )
    assert reply.status_code == 200, reply.text
    body = reply.json()
    [request] = body["requests"]
    assert request["path"] == "/search?q=mug&limit=5&sort=price+asc"
    assert "CURLSECRET-777" not in reply.text
    assert any("Authorization" in notice for notice in body["notices"])
    assert "advanced editor" not in reply.text


# ---------------------------------------------------------------- B-2 Postman {{base}}


def test_postman_base_variable_query_and_headers_are_read():
    result = import_endpoints("shop.postman.json", (FIXTURES / "shop.postman.json").read_text())
    assert result.base_url == SHOP
    assert [(e.method, e.path) for e in result.endpoints] == [
        ("GET", "/products"),
        ("POST", "/carts"),
        ("POST", "/auth/login"),
    ]
    products = result.endpoints[0]
    assert products.query_params == {"page": "2"}
    assert products.headers == {"Accept": "application/json"}


def test_postman_url_strings_with_an_unknown_variable_keep_the_path():
    collection = {
        "info": {"name": "C", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
        "item": [{"name": "A", "request": {"method": "GET", "url": "{{host}}/orders?status=open"}}],
    }
    [endpoint] = import_endpoints("c.json", json.dumps(collection)).endpoints
    assert endpoint.path == "/orders" and endpoint.query_params == {"status": "open"}


def test_a_postman_collection_reads_into_describe_with_sign_in_wired(client):
    reply = _read(client, "shop.postman.json", (FIXTURES / "shop.postman.json").read_text())
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["target"] == SHOP
    assert [(s["method"], s["path"]) for s in body["steps"]] == [
        ("GET", "/products"),
        ("POST", "/carts"),
        ("POST", "/auth/login"),
    ]
    assert body["steps"][0]["query_params"] == {"page": "2"}
    assert body["steps"][2]["body"] == {"email": "${email}", "password": "${password}"}
    assert "pm-secret-token-999" not in reply.text and "Practice-123" not in reply.text
    assert any("Authorization" in notice for notice in body["notices"])


# ---------------------------------------------------------------- B-3 preview masks secret columns


def test_the_request_preview_never_shows_a_password_from_the_data_file(client):
    up = client.post(
        "/api/data",
        files={"file": ("test-account.csv", b"email,password\nuser001@practice.test,Practice-123\n", "text/csv")},
    ).json()
    plan = {
        "target_base_url": SHOP,
        "scenarios": [
            {
                "name": "Sign in",
                "steps": [
                    {
                        "name": "login",
                        "method": "POST",
                        "path": "/auth/login",
                        "body": {"email": "${email}", "password": "${password}"},
                    }
                ],
            }
        ],
        "load_profile": {"type": "ramp", "stages": [{"duration_seconds": 10, "target_users": 1}]},
        "data_file": {"filename": "test-account.csv", "fields": ["email", "password"], "row_count": 1},
    }
    reply = client.post(
        "/api/request-preview", json={"load_model": plan, "data_file_id": up["data_file_id"], "samples": 2}
    )
    assert reply.status_code == 200, reply.text
    assert "Practice-123" not in reply.text
    request = reply.json()["steps"][0]["requests"][0]
    assert request["body"]["email"] == "user001@practice.test"
    assert request["body"]["password"] == "•••"


# ---------------------------------------------------------------- B-7 an OpenAPI file alone


def test_an_api_description_without_notes_starts_with_reads():
    shop = parse_openapi(json.dumps(practice_app.openapi())).endpoints
    composed = compose(shop, "")
    shape = [(s["method"], s["path"]) for s in composed.steps]
    assert ("GET", "/products") in shape
    assert ("GET", "/search") not in shape  # it needs a query value the description cannot give
    assert all(method == "GET" or path == "/auth/login" for method, path in shape)
    assert composed.chosen_by == "start"


def test_reading_only_an_api_description_gives_requests(client):
    reply = _read(client, "openapi.json", json.dumps(practice_app.openapi()))
    assert reply.status_code == 200, reply.text
    assert reply.json()["steps"] and reply.json()["chosen_by"] == "start"


# ---------------------------------------------------------------- B-8 cURL sign-in body


def test_a_curl_sign_in_body_becomes_account_values_not_hidden_text(client):
    curl = (
        "curl -X POST 'http://127.0.0.1:8010/auth/login' -H 'Content-Type: application/json' "
        """--data-raw '{"email":"user001@practice.test","password":"Practice-123"}'"""
    )
    reply = _read(client, "request.curl", curl)
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["steps"][0]["body"] == {"email": "${email}", "password": "${password}"}
    assert body["needs"] == [{"kind": "account", "columns": ["email", "password"]}]
    assert "REDACTED" not in reply.text and "Practice-123" not in reply.text


# ---------------------------------------------------------------- B-14 dropped HAR cookie


def test_a_har_says_which_sign_in_headers_were_left_out(client):
    reply = _read(client, "shop.har", (FIXTURES / "shop.har").read_text())
    assert reply.status_code == 200, reply.text
    body = reply.json()
    notices = " ".join(body["notices"])
    assert "Cookie" in notices and "Authorization" in notices
    assert "REALTOKEN" not in reply.text and "session=abc" not in reply.text


def test_recorded_requests_without_sign_in_headers_have_no_notice():
    har = {"log": {"entries": [{"request": {"method": "GET", "url": "https://shop.test/products", "headers": []}}]}}
    assert from_recorded(import_endpoints("t.har", json.dumps(har)).endpoints).notices == []


# ---------------------------------------------------------------- B-17 placeholder text


def test_optional_fields_without_an_example_are_left_out_of_sample_bodies():
    shop = parse_openapi(json.dumps(practice_app.openapi())).endpoints
    order = next(e for e in shop if (e.method, e.path) == ("POST", "/orders"))
    assert "note" not in order.example_body
    assert order.example_body["cart_id"] == "c0123456789ab"
    assert "string" not in json.dumps(order.example_body)


# ---------------------------------------------------------------- sign-in token field


def test_a_guessed_sign_in_token_is_read_from_access_token(client):
    shop = parse_openapi(json.dumps(practice_app.openapi())).endpoints
    composed = compose(shop, "Check the shop holds up during a sale: people browse products, add to cart and order.")
    endpoints = [
        {"method": s["method"], "path": s["path"], "example_body": s["body"], "headers": s["headers"]}
        for s in composed.steps
    ]
    reply = client.post(
        "/api/plan",
        json={
            "goal": "Sale",
            "test_name": "Sale",
            "target_base_url": SHOP,
            "endpoints": endpoints,
            "max_users": 5,
            "duration_seconds": 30,
        },
    )
    assert reply.status_code == 200, reply.text
    login = reply.json()["load_model"]["scenarios"][0]["steps"][0]
    [token] = [e for e in login["extract"] if e["var"] == "token"]
    assert token["path"] == "access_token"
