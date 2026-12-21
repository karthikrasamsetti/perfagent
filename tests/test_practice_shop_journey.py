"""F2 batch 5: the practice shop's browser journey pages (sign in, search, cart, checkout)
and one real k6 browser journey walked through them."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from perfagent.contracts.load_model import LoadModel
from perfagent.generator import render
from perfagent.practice_api import app as practice
from perfagent.runner import browser_binary
from perfagent.runner.process_environment import browser_fill_environment, k6_process_environment

PASSWORD = "Practice-123"


@pytest.fixture
def shop(monkeypatch):
    with TestClient(practice.app) as client:
        client.post("/practice/reset")
        monkeypatch.setattr(practice.STATE.settings, "base_ms", 0)
        yield client


def _sign_in(shop, email="user001@practice.test", password=PASSWORD):
    return shop.post("/shop/login", data={"email": email, "password": password}, follow_redirects=False)


def test_signed_out_pages_send_you_to_sign_in(shop):
    for path in ("/shop/search?q=item", "/shop/cart"):
        reply = shop.get(path, follow_redirects=False)
        assert reply.status_code == 303 and reply.headers["location"] == "/shop/login"
    assert shop.post("/shop/cart", data={"product_id": 1}, follow_redirects=False).headers["location"] == "/shop/login"
    assert shop.post("/shop/checkout", follow_redirects=False).headers["location"] == "/shop/login"
    page = shop.get("/shop/login")
    assert page.status_code == 200 and "id='email'" in page.text and "id='password'" in page.text


def test_a_wrong_password_shows_the_form_again(shop):
    reply = _sign_in(shop, password="nope")
    assert reply.status_code == 401 and "Email or password is wrong." in reply.text
    assert practice.SESSION_COOKIE not in reply.cookies
    assert _sign_in(shop, email="nobody@practice.test").status_code == 401


def test_sign_in_search_add_to_cart_and_check_out(shop):
    signed_in = _sign_in(shop, email=" User001@Practice.test ")
    assert signed_in.status_code == 303 and signed_in.headers["location"] == "/shop/search"
    cookie = signed_in.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/shop" in cookie

    empty = shop.get("/shop/search")
    assert "<h1>Search</h1>" in empty.text and "found" not in empty.text
    found = shop.get("/shop/search", params={"q": "item 1"})
    assert "<h1>Results for item 1</h1>" in found.text and "class='add-to-cart'" in found.text
    quoted = shop.get("/shop/search", params={"q": "<b>'x"})
    assert "<b>" not in quoted.text and "&lt;b&gt;&#39;x" in quoted.text

    assert "Your cart is empty." in shop.get("/shop/cart").text
    assert shop.post("/shop/checkout", follow_redirects=False).headers["location"] == "/shop/cart"
    assert shop.post("/shop/cart", data={"product_id": 999999}).status_code == 404
    added = shop.post("/shop/cart", data={"product_id": 1}, follow_redirects=False)
    assert added.status_code == 303 and added.headers["location"] == "/shop/cart"
    cart = shop.get("/shop/cart")
    assert "Practice item 1 × 1" in cart.text and "id='checkout'" in cart.text and "id='total'" in cart.text

    placed = shop.post("/shop/checkout", follow_redirects=False)
    assert placed.status_code == 303 and placed.headers["location"].startswith("/shop/orders/o")
    order = shop.get(placed.headers["location"])
    assert order.status_code == 200 and "<h1>Order placed</h1>" in order.text
    assert "Your cart is empty." in shop.get("/shop/cart").text

    counts = shop.get("/practice/stats").json()["created"]
    assert counts["browser_logins"] == 1 and counts["browser_orders"] == 1


def test_orders_are_private_to_their_shopper(shop):
    _sign_in(shop)
    shop.post("/shop/cart", data={"product_id": 2})
    order_path = shop.post("/shop/checkout", follow_redirects=False).headers["location"]
    shop.cookies.clear()
    _sign_in(shop, email="user002@practice.test")
    assert shop.get(order_path).status_code == 404
    shop.cookies.clear()
    assert shop.get(order_path).status_code == 404
    assert shop.get("/shop/orders/onothing").status_code == 404


def test_reset_forgets_browser_sessions(shop):
    _sign_in(shop)
    assert shop.get("/shop/cart", follow_redirects=False).status_code == 200
    shop.post("/practice/reset")
    assert shop.get("/shop/cart", follow_redirects=False).status_code == 303


JOURNEY = {
    "name": "Buy",
    "steps": [
        {"kind": "goto", "name": "Open sign in", "path": "/shop/login"},
        {"kind": "fill", "name": "Email", "selector": "#email", "value": "${email}"},
        {"kind": "fill", "name": "Password", "selector": "#password", "value": "${env:PERF_FILL_SHOP_PASSWORD}"},
        {"kind": "click", "name": "Sign in", "selector": "button[type=submit]", "navigates": True},
        {"kind": "fill", "name": "Search term", "selector": "#q", "value": "item"},
        {"kind": "press", "name": "Search", "selector": "#q", "key": "Enter"},
        {"kind": "expect_text", "name": "Results", "selector": "h1", "text": "Results for item"},
        {"kind": "click", "name": "Add to cart", "selector": "li:first-child .add-to-cart", "navigates": True},
        {"kind": "expect_text", "name": "Cart", "selector": "#total", "text": "Total"},
        {"kind": "click", "name": "Place order", "selector": "#checkout", "navigates": True},
        {"kind": "expect_text", "name": "Order placed", "selector": "h1", "text": "Order placed"},
    ],
}


def _walk(tmp_path, journey: dict, rows: str, env_values: dict) -> tuple[list[dict], str, dict]:
    """Run one journey once in a real browser on a fresh practice shop; return its steps, output and stats."""
    browser = browser_binary.find_browser()
    if not browser:
        pytest.skip("no Chrome or Chromium installed")
    uvicorn = pytest.importorskip("uvicorn")
    server = uvicorn.Server(uvicorn.Config(practice.app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        base = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
        assert httpx.post(base + "/practice/reset").is_success
        (tmp_path / "users.csv").write_text(rows)
        model = LoadModel.model_validate(
            {
                "target_base_url": base,
                "scenarios": [{"name": "Health", "steps": [{"name": "Health", "path": "/health"}]}],
                "load_profile": {"stages": [{"duration_seconds": 5, "target_users": 1}]},
                "data_file": {"filename": "users.csv", "fields": rows.split("\n")[0].split(","), "row_count": 1},
                "browser": {"journeys": [journey]},
            }
        )
        script = tmp_path / "journey.js"
        script.write_text(render(model, "k6")[1])
        env = k6_process_environment(tmp_path, browser_path=browser, fill_env=browser_fill_environment(model))
        assert set(env_values) <= set(env)
        env["PERFAGENT_VERIFY"] = "1"
        result = subprocess.run(
            [shutil.which("k6"), "run", "--address=", "--quiet", "--log-format", "raw", str(script)],
            capture_output=True,
            text=True,
            timeout=180,
            cwd=tmp_path,
            env=env,
        )
        output = result.stdout + result.stderr
        steps = [
            json.loads(line.split("PERFAGENT_STEP ", 1)[1]) for line in output.splitlines() if "PERFAGENT_STEP " in line
        ]
        first = steps[: len(journey["steps"])]  # the journey may start again before the test ends
        assert [step["s"] for step in first] == list(range(len(journey["steps"]))), output[-3000:]
        return first, output, httpx.get(base + "/practice/stats").json()
    finally:
        server.should_exit = True
        thread.join(timeout=5)


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_a_real_browser_walks_the_shop_journey(tmp_path, monkeypatch):
    """k6 browser signs in with a data-file email and a PERF_FILL_ password, then buys one item."""
    monkeypatch.setenv("PERF_FILL_SHOP_PASSWORD", PASSWORD)
    first, output, stats = _walk(
        tmp_path, JOURNEY, "email\nuser001@practice.test\n", {"PERF_FILL_SHOP_PASSWORD": PASSWORD}
    )
    assert all(step["ok"] for step in first), first
    assert PASSWORD not in output
    counts = stats["created"]
    assert counts.get("browser_logins", 0) >= 1 and counts.get("browser_orders", 0) >= 1, counts


MFA_JOURNEY = {
    "name": "MFA sign in",
    "steps": [
        {"kind": "goto", "name": "Open sign in", "path": "/shop/login"},
        {"kind": "fill", "name": "Email", "selector": "#email", "value": "${email}"},
        {"kind": "fill", "name": "Password", "selector": "#password", "value": "${env:PERF_FILL_SHOP_PASSWORD}"},
        {"kind": "click", "name": "Sign in", "selector": "button[type=submit]", "navigates": True},
        {"kind": "fill", "name": "Code", "selector": "#code", "value": "${totp:PERF_FILL_SHOP_TOTP}"},
        {"kind": "click", "name": "Verify", "selector": "button[type=submit]", "navigates": True},
        {"kind": "wait_for", "name": "Search box", "selector": "#q"},
    ],
}


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_a_real_browser_types_a_one_time_code(tmp_path, monkeypatch):
    """F6: an MFA account's journey types the current TOTP code, made in the script from a hidden seed."""
    from perfagent.practice_api.idp import PRACTICE_TOTP_SEED

    monkeypatch.setenv("PERF_FILL_SHOP_PASSWORD", PASSWORD)
    monkeypatch.setenv("PERF_FILL_SHOP_TOTP", PRACTICE_TOTP_SEED)
    first, output, stats = _walk(
        tmp_path, MFA_JOURNEY, "email\nmfa003@practice.test\n", {"PERF_FILL_SHOP_TOTP": PRACTICE_TOTP_SEED}
    )
    assert all(step["ok"] for step in first), first
    assert stats["mfa_logins"] >= 1, stats
    assert PRACTICE_TOTP_SEED not in output and PASSWORD not in output
