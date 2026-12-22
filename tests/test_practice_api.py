"""The practice shop API behaves like a real backend (G1)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from perfagent.practice_api import app as practice

ORDER = {
    "shipping": {
        "name": "Asha",
        "address": {
            "line1": "12 MG Road",
            "city": "Bengaluru",
            "postcode": "560001",
            "country": "IN",
        },
    },
    "payment": {"method": "upi"},
}


@pytest.fixture
def api(monkeypatch):
    with TestClient(practice.app) as client:
        client.post("/practice/reset")
        monkeypatch.setattr(practice.STATE.settings, "base_ms", 0)
        monkeypatch.setattr(practice.STATE.settings, "order_ms", 0)
        yield client


def _signed_in(api, n=1):
    token = api.post("/auth/login", json={"email": f"user{n:03d}@practice.test", "password": "Practice-123"})
    assert token.status_code == 200, token.text
    return {"Authorization": "Bearer " + token.json()["access_token"]}


def _cart_with_item(api, auth):
    cart = api.post("/carts", headers=auth)
    assert cart.status_code == 201
    added = api.post(f"/carts/{cart.json()['id']}/items", headers=auth, json={"product_id": 3, "quantity": 2})
    assert added.status_code == 201, added.text
    return cart.json()["id"]


def test_signup_validates_fields_and_rejects_duplicates(api):
    new = {"email": "New.Person@practice.test", "password": "long-enough", "name": "New"}
    assert api.post("/auth/signup", json=new).status_code == 201
    assert api.post("/auth/signup", json=new).status_code == 409
    bad = api.post("/auth/signup", json={"email": "not-an-email", "password": "short", "name": ""})
    assert bad.status_code == 422
    assert {e["loc"][-1] for e in bad.json()["detail"]} == {"email", "password", "name"}


def test_sign_in_tokens_expire_and_refresh_once(api, monkeypatch):
    assert api.post("/auth/login", json={"email": "user001@practice.test", "password": "wrong"}).status_code == 401
    tokens = api.post("/auth/login", json={"email": "user001@practice.test", "password": "Practice-123"}).json()
    auth = {"Authorization": "Bearer " + tokens["access_token"]}
    assert api.get("/me", headers=auth).json()["email"] == "user001@practice.test"
    assert api.get("/me").status_code == 401
    monkeypatch.setattr(practice.time, "time", lambda: time.time_ns() / 1e9 + 10_000)
    assert "expired" in api.get("/me", headers=auth).json()["detail"]
    monkeypatch.undo()
    fresh = api.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert fresh.status_code == 200
    assert api.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401


def test_catalogue_pages_and_unknown_products(api):
    first = api.get("/products", params={"size": 20}).json()
    assert first["total"] == 50 and len(first["items"]) == 20 and first["next_page"] == 2
    assert api.get("/products", params={"page": 3, "size": 20}).json()["next_page"] is None
    assert api.get("/products/999").status_code == 404


def test_search_is_rate_limited_per_user(api, monkeypatch):
    monkeypatch.setattr(practice.STATE.settings, "search_per_second", 3)
    auth = _signed_in(api)
    codes = [api.get("/search", params={"q": "item"}, headers=auth).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429
    assert api.get("/search", params={"q": "item"}, headers=_signed_in(api, 2)).status_code == 200


def test_cart_ids_carry_between_requests_and_are_private(api):
    auth = _signed_in(api)
    cart_id = _cart_with_item(api, auth)
    assert api.get(f"/carts/{cart_id}", headers=auth).json()["items"][0]["quantity"] == 2
    assert api.get(f"/carts/{cart_id}", headers=_signed_in(api, 2)).status_code == 404
    for body in (
        {"product_id": 3, "quantity": 0},
        {"product_id": 3, "quantity": 11},
        {"product_id": 999, "quantity": 1},
        {"product_id": 17, "quantity": 1},
    ):
        assert api.post(f"/carts/{cart_id}/items", headers=auth, json=body).status_code == 422, body


def test_orders_need_a_valid_nested_body_and_an_idempotency_key(api):
    auth = _signed_in(api)
    cart_id = _cart_with_item(api, auth)
    body = ORDER | {"cart_id": cart_id}
    assert api.post("/orders", headers=auth, json=body).status_code == 400  # no key
    keyed = auth | {"Idempotency-Key": "order-key-0001"}
    placed = api.post("/orders", headers=keyed, json=body)
    assert placed.status_code == 201 and placed.json()["status"] == "pending"
    again = api.post("/orders", headers=keyed, json=body)
    assert again.status_code == 200 and again.json()["id"] == placed.json()["id"]
    assert api.post("/orders", headers=keyed, json=body | {"note": "changed"}).status_code == 409
    card_without_digits = body | {"payment": {"method": "card"}}
    assert (
        api.post(
            "/orders",
            headers=auth | {"Idempotency-Key": "order-key-0002"},
            json=card_without_digits,
        ).status_code
        == 422
    )
    bad_postcode = body | {"shipping": {"name": "A", "address": ORDER["shipping"]["address"] | {"postcode": "12"}}}
    assert (
        api.post("/orders", headers=auth | {"Idempotency-Key": "order-key-0003"}, json=bad_postcode).status_code == 422
    )
    empty = api.post("/carts", headers=auth).json()["id"]
    assert (
        api.post(
            "/orders",
            headers=auth | {"Idempotency-Key": "order-key-0004"},
            json=ORDER | {"cart_id": empty},
        ).status_code
        == 409
    )
    assert api.get("/practice/stats").json()["created"]["orders"] == 1


def test_orders_finish_in_the_background(api, monkeypatch):
    auth = _signed_in(api)
    placed = api.post(
        "/orders",
        headers=auth | {"Idempotency-Key": "order-key-0001"},
        json=ORDER | {"cart_id": _cart_with_item(api, auth)},
    ).json()
    later = time.time() + 3
    monkeypatch.setattr(practice.time, "time", lambda: later)
    assert api.get(f"/orders/{placed['id']}", headers=auth).json()["status"] == "completed"


def test_receipts_accept_small_images_and_pdfs_only(api):
    auth = _signed_in(api)
    order = api.post(
        "/orders",
        headers=auth | {"Idempotency-Key": "order-key-0001"},
        json=ORDER | {"cart_id": _cart_with_item(api, auth)},
    ).json()["id"]
    url = f"/orders/{order}/receipt"
    assert api.post(url, headers=auth, files={"file": ("r.pdf", b"%PDF-1.4", "application/pdf")}).status_code == 201
    assert api.post(url, headers=auth, files={"file": ("r.txt", b"hi", "text/plain")}).status_code == 415
    big = b"0" * 1_048_577
    assert api.post(url, headers=auth, files={"file": ("r.png", big, "image/png")}).status_code == 413


def test_waiting_time_grows_past_capacity():
    state = practice.State(settings=practice.Settings(capacity=2, base_ms=15, order_ms=45, queue_ms_per_request=10))
    state.in_flight = 2
    assert practice.wait_ms(state, "GET", "/products") == 15
    assert practice.wait_ms(state, "POST", "/orders") == 45
    state.in_flight = 7
    assert practice.wait_ms(state, "GET", "/products") == 65
    assert practice.wait_ms(state, "GET", "/practice/stats") == 0


def test_helpers_give_accounts_and_honest_counts(api):
    rows = api.get("/practice/users.csv").text.strip().splitlines()
    assert rows[0] == "email,password" and len(rows) == 201
    api.get("/products/999")
    assert api.get("/practice/stats").json()["responses"]["GET /products/{product_id} 404"] == 1


def test_bodies_imported_from_its_own_spec_are_accepted(api):
    import json

    from perfagent.importers.endpoints import parse_openapi

    bodies = {(e.method, e.path): e.example_body for e in parse_openapi(json.dumps(practice.app.openapi())).endpoints}
    assert api.post("/auth/signup", json=bodies[("POST", "/auth/signup")]).status_code == 201
    login = api.post("/auth/login", json=bodies[("POST", "/auth/login")])
    assert login.status_code == 200
    auth = {"Authorization": "Bearer " + login.json()["access_token"]}
    cart = api.post("/carts", headers=auth).json()["id"]
    assert (
        api.post(f"/carts/{cart}/items", headers=auth, json=bodies[("POST", "/carts/{cart_id}/items")]).status_code
        == 201
    )
    order = bodies[("POST", "/orders")] | {"cart_id": cart}  # the cart ID must come from the earlier response (G2)
    assert api.post("/orders", headers=auth | {"Idempotency-Key": "imported-0001"}, json=order).status_code == 201


def test_client_credentials_tokens_expire(api, monkeypatch):
    import base64

    form = {
        "grant_type": "client_credentials",
        "client_id": practice.CLIENT_ID,
        "client_secret": practice.CLIENT_SECRET,
    }
    token = api.post("/oauth/token", data=form)
    assert token.status_code == 200 and token.json()["expires_in"] == 900
    auth = {"Authorization": "Bearer " + token.json()["access_token"]}
    assert api.get("/me", headers=auth).json()["email"] == practice.SERVICE_EMAIL
    basic = base64.b64encode(f"{practice.CLIENT_ID}:{practice.CLIENT_SECRET}".encode()).decode()
    assert (
        api.post(
            "/oauth/token", data={"grant_type": "client_credentials"}, headers={"Authorization": "Basic " + basic}
        ).status_code
        == 200
    )
    assert api.post("/oauth/token", data=form | {"client_secret": "wrong"}).status_code == 401
    assert api.post("/oauth/token", data=form | {"grant_type": "device_code"}).status_code == 400
    monkeypatch.setattr(practice.time, "time", lambda: time.time_ns() / 1e9 + 10_000)
    assert "expired" in api.get("/me", headers=auth).json()["detail"]
    monkeypatch.undo()
    assert api.get("/practice/stats").json()["created"]["client_tokens"] == 2


def test_shop_pages_serve_html_for_page_speed(api):
    listing = api.get("/shop")
    assert listing.status_code == 200 and listing.headers["content-type"].startswith("text/html")
    assert "<h1>Products</h1>" in listing.text and "href='/shop/1'" in listing.text
    product = api.get("/shop/1")
    assert product.status_code == 200 and "<h1>Practice item 1</h1>" in product.text
    assert api.get("/shop/999999").status_code == 404
