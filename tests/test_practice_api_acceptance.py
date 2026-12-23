"""Real-k6 acceptance on the practice shop API (G1).

Runs a whole shopping journey through PerfAgent's own API: upload test accounts,
draft, generate, run with the real k6 binary, and read the report. Then asks the
practice server what it actually received, so the proof does not rest on PerfAgent's
own numbers. Runs only when a k6 binary is installed.
"""

from __future__ import annotations

import json
import socket
import threading
from html import unescape
from pathlib import Path
from time import monotonic, sleep

import httpx
import pytest
import uvicorn
from sqlalchemy.orm import Session

from perfagent.contracts.secret_refs import KEPT_CLIENT_SECRET
from perfagent.db.models import PlanRow, RunResultRow
from perfagent.practice_api import app as practice
from perfagent.runner.k6_binary import find_k6
from tests.test_run_reliability import setup  # noqa: F401  (isolated SQLite app fixture)

pytestmark = [
    pytest.mark.k6,
    pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary"),
]

AUTH = {"Authorization": "Bearer ${token}"}


@pytest.fixture(scope="module")
def shop():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(practice.app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if httpx.get(base + "/health").status_code == 200:
                break
        except httpx.HTTPError:
            sleep(0.05)
    yield base
    server.should_exit = True
    thread.join(5)


def test_guided_signup_from_describe_to_passing_and_failing_report(setup, shop):
    client, _, _, _, _ = setup
    assert httpx.post(shop + "/practice/reset").is_success
    project = client.post(
        "/api/projects",
        json={
            "name": "Practice signup",
            "target_url": shop,
            "environment": "local",
        },
    ).json()
    route = f"/api/projects/{project['project_id']}/guided-post"
    design = {
        "method": "POST",
        "target": shop,
        "path": "/auth/signup",
        "body": {"email": "", "password": "Practice-123", "name": "Practice User"},
        "bindings": [{"path": ["email"], "source": "generated", "value": "randomEmail"}],
        "expected_status": 201,
        "response_field": "id",
        "rate": 3,
        "users": 5,
        "ramp_up": 2,
        "hold": 6,
        "ramp_down": 2,
        "p95_ms": 500,
        "error_percent": 1,
    }
    form = {"test_name": "Practice signup checks", "design": json.dumps(design)}
    sample = client.post(
        f"/api/projects/{project['project_id']}/describe/sample",
        data={
            "confirmed": True,
            "design": form["design"],
        },
    )
    assert sample.is_success, sample.text
    assert "id" in sample.json()["response_fields"]
    draft = client.post(route, data=form)
    assert draft.is_success, draft.text
    plan_id = draft.json()["plan_id"]
    plan_url = f"/api/plans/{plan_id}"

    def run(*, verify=False):
        generated = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6"})
        assert generated.is_success, generated.text
        script_id = generated.json()["script_id"]
        approved = client.get(plan_url).json()
        assert not approved["approval_pending"]
        if verify:
            preflight = client.post("/api/preflight", json={"script_id": script_id})
            assert preflight.is_success and preflight.json()["all_ok"], preflight.text
        assert httpx.post(shop + "/practice/reset").is_success
        started = client.post(
            f"/api/scripts/{script_id}/run",
            json={
                "expected_plan_revision": approved["load_model"]["guided_post_revision"],
            },
        )
        assert started.is_success, started.text
        run_id = started.json()["run_id"]
        scoped_runs = f"/api/runs?include_active=true&project_id={project['project_id']}"
        live = client.get(scoped_runs).json()
        active = next(item for item in live["active_runs"] if item["run_id"] == run_id)
        assert active["plan_id"] == plan_id and active["stage"] in {"queued", "running"}
        assert all(item["run_id"] != run_id for item in live["runs"])
        deadline = monotonic() + 40
        while monotonic() < deadline:
            activity = client.get(scoped_runs).json()
            if any(item["run_id"] == run_id and item["has_report"] for item in activity["runs"]):
                break
            sleep(0.2)
        else:
            pytest.fail("Practice signup did not publish a saved report.")
        assert all(item["run_id"] != run_id for item in activity["active_runs"])
        report_url = f"/api/runs/{run_id}/report"
        result = client.get(report_url)
        assert result.is_success, result.text
        report = result.json()
        assert report["status"] == "finished", report
        total = report["snapshot"]["requests"]
        assert total > 10
        assert httpx.get(shop + "/practice/stats").json()["created"]["signups"] == total
        assert report["evidence"]["http_statuses"] == [{"status": "201", "count": total, "percent": 100}]
        delivery = report["evidence"]["traffic_delivery"]
        rate = delivery["rates"][0]
        assert rate["target"] == 3
        assert rate["achieved"] == report["snapshot"]["steady_requests"] / 6
        assert delivery["consistency"]["covered"] == 6
        html = client.get(report_url + "/download")
        assert html.is_success, html.text
        reasons = report["evidence"]["stakeholder_summary"]["reasons"]
        assert any("goal 3 req/s during the 6 s steady state" in reason for reason in reasons)
        assert any("of 6 hold seconds" in reason for reason in reasons)
        headline_section = unescape(html.text.split("<h2>What happened</h2>")[0])
        assert all(reason in headline_section for reason in reasons)
        return script_id, report, html.text

    first_script, passing, _ = run(verify=True)
    assert passing["verdict"]["overall_passed"] is True
    saved = client.get(plan_url).json()["load_model"]
    revised = client.post(
        route,
        data={
            **form,
            "draft_id": plan_id,
            "base_revision": saved["guided_post_revision"],
            "design": json.dumps({**design, "response_field": "missing_signup_id"}),
        },
    )
    assert revised.is_success and revised.json()["plan_id"] == plan_id, revised.text
    pending = client.get(plan_url).json()
    assert pending["approval_pending"]
    assert [script["script_id"] for script in pending["scripts"]] == [first_script]
    assert client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": saved}).status_code == 409
    assert (
        client.post(
            f"/api/scripts/{first_script}/run",
            json={
                "expected_plan_revision": pending["load_model"]["guided_post_revision"],
            },
        ).status_code
        == 409
    )
    new_script, failing, html = run()
    assert first_script != new_script
    assert failing["verdict"]["overall_passed"] is False
    total = failing["snapshot"]["requests"]
    reasons = failing["evidence"]["stakeholder_summary"]["reasons"]
    assert f"0 of {total} requests had HTTP or transport failures." in reasons
    check = next(item for item in failing["snapshot"]["checks"] if "missing_signup_id" in item["name"])
    assert f"“{check['name']}” failed in {total} of {total} evaluations." in reasons
    assert "Investigate failures" in html


def _journey(quantity: str) -> list[dict]:
    return [
        {
            "name": "sign in",
            "method": "POST",
            "path": "/auth/login",
            "once_per_user": True,
            "body": {"email": "${email}", "password": "${password}"},
            "extract": [{"var": "token", "source": "json", "path": "access_token"}],
            "assertions": [{"kind": "status", "value": "200"}],
        },
        {
            "name": "new cart",
            "method": "POST",
            "path": "/carts",
            "headers": AUTH,
            "extract": [{"var": "cart_id", "source": "json", "path": "id"}],
            "assertions": [{"kind": "status", "value": "201"}],
        },
        {
            "name": "add item",
            "method": "POST",
            "path": "/carts/${cart_id}/items",
            "headers": AUTH,
            "body": {"product_id": "${randomInt(1,16)}", "quantity": quantity},
            "assertions": [{"kind": "status", "value": "201"}],
        },
        {
            "name": "place order",
            "method": "POST",
            "path": "/orders",
            "headers": AUTH | {"Idempotency-Key": "${uuid}"},
            "body": {
                "cart_id": "${cart_id}",
                "shipping": {
                    "name": "Load Tester",
                    "address": {
                        "line1": "12 MG Road",
                        "city": "${randomFrom(Pune,Delhi,Chennai)}",
                        "postcode": "560001",
                        "country": "IN",
                    },
                },
                "payment": {"method": "${randomFrom(upi,cod)}"},
            },
            "extract": [{"var": "order_id", "source": "json", "path": "id"}],
            "assertions": [
                {"kind": "status", "value": "201"},
                {"kind": "json_path", "path": "status", "value": "pending"},
            ],
        },
        {
            "name": "check order",
            "method": "GET",
            "path": "/orders/${order_id}",
            "headers": AUTH,
            "assertions": [
                {"kind": "status", "value": "200"},
                {"kind": "json_path", "path": "status", "op": "exists"},
            ],
        },
    ]


def _run(
    client,
    engine,
    shop,
    quantity: str = "",
    steps: list[dict] | None = None,
    scenarios: list[dict] | None = None,
    extra: dict | None = None,
    *,
    verify: bool = False,
    after_reset=None,
    accounts_path: str = "/practice/users.csv",
) -> dict:
    httpx.post(shop + "/practice/reset")
    if after_reset:
        after_reset()
    accounts = httpx.get(shop + accounts_path).text
    uploaded = client.post("/api/data", files={"file": ("users.csv", accounts, "text/csv")})
    assert uploaded.status_code == 200, uploaded.text
    data = uploaded.json()
    drafted = client.post(
        "/api/plan",
        json={
            "target_base_url": shop,
            "goal": "Practice shop journey",
            "max_users": 5,
            "endpoints": [{"method": "GET", "path": "/health"}],
        },
    )
    assert drafted.status_code == 200, drafted.text
    model = (
        drafted.json()["load_model"]
        | {
            "target_base_url": shop,
            "data_file": {
                "data_file_id": data["data_file_id"],
                "filename": data["filename"],
                "fields": data["fields"],
                "row_count": data["row_count"],
                "row_mode": "random",
            },
            "scenarios": scenarios
            or [
                {
                    "name": "shopping",
                    "steps": steps or _journey(quantity),
                    "think_time": {"min_seconds": 0.1, "max_seconds": 0.3},
                }
            ],
            "load_profile": {"start_users": 5, "stages": [{"duration_seconds": 10, "target_users": 5}]},
            "thresholds": [
                {"metric": "error_rate", "op": "<", "value": 0.01},
                {"metric": "p95_ms", "op": "<", "value": 1000},
            ],
        }
        | (extra or {})
    )
    secret = (model.get("auth") or {}).get("client_secret")
    if secret:
        # A plan saved before F8 holds a plain client secret (B-4). Review never sees it: the page
        # sends the kept marker back and approving swaps the saved value in.
        with Session(engine) as session:
            row = session.get(PlanRow, drafted.json()["plan_id"])
            saved = json.loads(row.load_model_json)
            saved["auth"] = {"kind": "client_credentials", **model["auth"]}
            row.load_model_json = json.dumps(saved)
            session.commit()
        model = {**model, "auth": {**model["auth"], "client_secret": KEPT_CLIENT_SECRET}}
    generated = client.post(f"/api/plan/{drafted.json()['plan_id']}/generate", json={"tool": "k6", "load_model": model})
    assert generated.status_code == 200, generated.text
    artifact = generated.json()
    if secret:
        assert secret not in artifact["content"]
    if verify or secret:
        verified = client.post("/api/preflight", json={"script_id": artifact["script_id"]})
        assert verified.is_success and verified.json()["all_ok"], verified.json()
        assert verified.json()["journeys"]
        assert httpx.post(shop + "/practice/reset").is_success
    started = client.post(f"/api/scripts/{generated.json()['script_id']}/run", json={"release_label": "practice"})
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
    return {
        "report": client.get(f"/api/runs/{run_id}/report").json(),
        "stats": httpx.get(shop + "/practice/stats").json(),
        "script": generated.json()["content"],
    }


def _endpoint(report: dict, name: str) -> dict:
    return next(e for e in report["snapshot"]["per_endpoint"] if e["name"] == name)


def test_a_full_shopping_journey_creates_real_orders(setup, shop):  # noqa: F811
    client, engine, *_ = setup
    result = _run(client, engine, shop, "${randomInt(1,3)}", verify=True)
    report, stats, script = result["report"], result["stats"], result["script"]
    assert report["verdict"]["overall_passed"] is True, report["verdict"]
    orders = _endpoint(report, "place order")
    assert orders["requests"] > 0 and orders["failed"] == 0 and orders["status_codes"] == {"201": orders["requests"]}
    # The server's own counts agree with the report: every order PerfAgent counted was
    # really created, with cart and order IDs carried from earlier responses, none rejected.
    assert stats["created"]["orders"] == stats["responses"]["POST /orders 201"] == orders["requests"]
    assert stats["created"]["carts"] == orders["requests"]
    assert (
        stats["responses"]["GET /orders/{order_id} 200"]
        == _endpoint(report, "check order")["requests"]
        == orders["requests"]
    )
    final_check = next(item for item in report["snapshot"]["checks"] if item["name"] == "status exists")
    assert final_check["passed"] == orders["requests"] and final_check["failed"] == 0
    assert not [key for key in stats["responses"] if key.split()[-1][0] in "45"], stats["responses"]
    # Each of the 5 virtual users signed in once, with its own account, and kept its
    # token for the rest of the run.
    assert stats["created"]["logins"] == 5 and stats["accounts_signed_in"] == 5
    assert stats["responses"]["POST /auth/login 200"] == _endpoint(report, "sign in")["requests"] == 5
    assert "crypto.randomUUID()" in script and "jslib.k6.io" not in script  # nothing downloaded at run time


def test_a_wrong_body_is_caught_and_named(setup, shop):  # noqa: F811
    client, engine, *_ = setup
    result = _run(client, engine, shop, "${randomInt(11,12)}")  # the API allows 1 to 10
    report, stats = result["report"], result["stats"]
    assert report["verdict"]["overall_passed"] is False
    added = _endpoint(report, "add item")
    assert added["status_codes"] == {"422": added["requests"]} and added["failed"] == added["requests"]
    assert stats["responses"]["POST /carts/{cart_id}/items 422"] == added["requests"]
    assert "orders" not in stats["created"]  # nothing was bought with an invalid cart
    failed = {e["name"] for e in report["snapshot"]["per_endpoint"] if e["failed"]}
    assert "add item" in failed and "new cart" not in failed


# A 1x1 PNG (68 bytes): the receipt endpoint accepts PNG, JPEG or PDF files.
RECEIPT_PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="


def test_file_uploads_and_xml_bodies_reach_the_server(setup, shop):  # noqa: F811
    """R2: a multipart upload (a text field and a PNG file) and a raw XML body, sent by
    real k6 and counted by the shop itself."""
    client, engine, *_ = setup
    steps = _journey("1")[:4] + [
        {
            "name": "upload receipt",
            "method": "POST",
            "path": "/orders/${order_id}/receipt",
            "headers": AUTH,
            "body_format": "multipart",
            "body": {"note": "paid ${uuid}"},
            "files": [
                {
                    "field": "file",
                    "filename": "receipt.png",
                    "content_type": "image/png",
                    "content": RECEIPT_PNG,
                    "encoding": "base64",
                }
            ],
            "assertions": [
                {"kind": "status", "value": "201"},
                {"kind": "json_path", "path": "filename", "value": "receipt.png"},
                {"kind": "json_path", "path": "bytes", "value": "68"},
            ],
        },
        {
            "name": "shipping quote",
            "method": "POST",
            "path": "/shipping/quote",
            "body_format": "raw",
            "content_type": "application/xml",
            "raw_body": "<quote><postcode>560001</postcode><weight_kg>${randomInt(1,5)}</weight_kg></quote>",
            "extract": [{"var": "price", "source": "regex", "path": "<price>([0-9.]+)</price>"}],
            "assertions": [
                {"kind": "status", "value": "200"},
                {"kind": "body_contains", "value": "<currency>INR</currency>"},
            ],
        },
    ]
    result = _run(client, engine, shop, steps=steps)
    report, stats, script = result["report"], result["stats"], result["script"]
    assert report["verdict"]["overall_passed"] is True, report["verdict"]
    uploads = _endpoint(report, "upload receipt")
    quotes = _endpoint(report, "shipping quote")
    assert uploads["requests"] > 0 and uploads["failed"] == 0
    assert quotes["requests"] > 0 and quotes["failed"] == 0
    # The shop received every file with its text field, and every XML quote.
    assert stats["created"]["receipts"] == stats["created"]["receipt_notes"] == uploads["requests"]
    assert stats["responses"]["POST /orders/{order_id}/receipt 201"] == uploads["requests"]
    assert stats["created"]["shipping_quotes"] == quotes["requests"]
    assert not [key for key in stats["responses"] if key.split()[-1][0] in "45"], stats["responses"]
    assert "http.file(" in script and "'Content-Type': \"application/xml\"" in script


def test_receipt_files_and_xml_are_sent_to_the_practice_shop(setup, shop):  # noqa: F811
    client, engine, *_ = setup
    steps = _journey("1") + [
        {
            "name": "upload receipt",
            "method": "POST",
            "path": "/orders/${order_id}/receipt",
            "headers": AUTH,
            "body_format": "multipart",
            "body": {"note": "Receipt from the acceptance run"},
            "files": [
                {
                    "field": "file",
                    "filename": "receipt.pdf",
                    "content_type": "application/pdf",
                    "content": "JVBERi0xLjQK",
                    "encoding": "base64",
                }
            ],
            "assertions": [
                {"kind": "status", "value": "201"},
                {"kind": "json_path", "path": "filename", "value": "receipt.pdf"},
                {"kind": "json_path", "path": "bytes", "value": "9"},
            ],
        },
        {
            "name": "get a shipping quote",
            "method": "POST",
            "path": "/shipping/quote",
            "body_format": "raw",
            "content_type": "application/xml",
            "raw_body": "<quote><postcode>560001</postcode><weight_kg>2</weight_kg></quote>",
            "assertions": [
                {"kind": "status", "value": "200"},
                {"kind": "body_contains", "value": "<price>65.0</price>"},
            ],
        },
    ]
    result = _run(client, engine, shop, steps=steps)
    assert result["report"]["verdict"]["overall_passed"] is True, result["report"]["verdict"]
    receipts = _endpoint(result["report"], "upload receipt")
    quotes = _endpoint(result["report"], "get a shipping quote")
    assert 0 < receipts["requests"] == result["stats"]["created"]["receipts"]
    assert receipts["requests"] == result["stats"]["created"]["receipt_notes"]
    assert 0 < quotes["requests"] == result["stats"]["created"]["shipping_quotes"]


# ---------------------------------------------------------------- R2 part A
def _check(report: dict, name: str) -> dict:
    return next(c for c in report["snapshot"]["checks"] if c["name"] == name)


def test_wait_until_random_item_and_repeat_on_real_k6(setup, shop):  # noqa: F811
    """Pick a random product from the list, view it twice, buy it, then wait for the
    order's background status change to reach 'completed'."""
    client, engine, *_ = setup
    journey = _journey("1")
    browse = [
        {
            "name": "list shoes",
            "method": "GET",
            "path": "/products",
            "query_params": {"category": "shoes"},  # all in stock
            "extract": [{"var": "product_id", "source": "json", "path": "items", "pick": "random", "item_field": "id"}],
            "assertions": [{"kind": "status", "value": "200"}],
        },
        {
            "name": "view product",
            "method": "GET",
            "path": "/products/${product_id}",
            "repeat": 2,
            "assertions": [{"kind": "json_path", "path": "category", "value": "shoes"}],
        },
    ]
    journey[2]["body"]["product_id"] = "${product_id}"
    journey[4]["wait_until"] = {
        "kind": "json_path",
        "path": "status",
        "value": "completed",
        "max_attempts": 12,
        "interval_seconds": 0.5,
    }
    result = _run(client, engine, shop, steps=[journey[0], *browse, *journey[1:]])
    report, stats, script = result["report"], result["stats"], result["script"]
    assert report["verdict"]["overall_passed"] is True, report["verdict"]
    lists = _endpoint(report, "list shoes")["requests"]
    assert lists > 0 and _endpoint(report, "view product")["requests"] == 2 * lists
    orders = _endpoint(report, "place order")["requests"]
    # Every order was polled until it completed (about 2 s, so several attempts each).
    waited = _check(report, "check order waited until status eq completed")
    assert waited["failed"] == 0 and waited["passed"] == orders
    polls = stats["responses"]["GET /orders/{order_id} 200"]
    assert polls == _endpoint(report, "check order")["requests"] and polls >= 3 * orders
    # Carts hold random shoes, not always the same product.
    bought = {item["product_id"] for cart in practice.STATE.carts.values() for item in cart["items"]}
    assert len(bought) > 1 and all(pid % 5 == 0 for pid in bought)
    assert "for (let attempt = 1; attempt <= 12; attempt++)" in script


def test_client_credentials_token_is_refreshed_before_it_expires(setup, shop):  # noqa: F811
    client, engine, *_ = setup
    practice.STATE.settings.client_token_seconds = 3
    try:
        result = _run(
            client,
            engine,
            shop,
            steps=[
                {
                    "name": "who am I",
                    "method": "GET",
                    "path": "/me",
                    "assertions": [{"kind": "json_path", "path": "email", "value": practice.SERVICE_EMAIL}],
                }
            ],
            extra={
                "auth": {
                    "token_url": "/oauth/token",
                    "client_id": practice.CLIENT_ID,
                    "client_secret": practice.CLIENT_SECRET,
                    "refresh_before_seconds": 1,
                }
            },
        )
    finally:
        practice.STATE.settings.client_token_seconds = 900
    report, stats = result["report"], result["stats"]
    assert report["verdict"]["overall_passed"] is True, report["verdict"]
    me = _endpoint(report, "who am I")
    assert me["failed"] == 0 and stats["responses"]["GET /me 200"] == me["requests"]
    assert not [key for key in stats["responses"] if key.endswith(" 401")], stats["responses"]
    # 5 users over 10 s with 3 s tokens refreshed 1 s early: each user asked several times,
    # and far less often than once per request.
    tokens = stats["created"]["client_tokens"]
    assert 5 * 3 <= tokens < me["requests"] / 2, (tokens, me["requests"])
    assert _endpoint(report, "Get access token")["requests"] == tokens
    assert not any(practice.CLIENT_SECRET in line for line in report.get("logs") or [])


def test_steady_state_requests_pass_for_a_multi_step_journey_with_think_time(setup, shop):  # noqa: F811
    """G4 found the exact steady-state count failing by a few requests for journeys like this."""
    client, engine, *_ = setup
    steps = [
        {"name": name, "method": "GET", "path": path, "assertions": [{"kind": "status", "value": "200"}]}
        for name, path in [("home", "/health"), ("list", "/products"), ("detail", "/products/3")]
    ]
    result = _run(
        client,
        engine,
        shop,
        scenarios=[{"name": "browse", "steps": steps, "think_time": {"min_seconds": 0.5, "max_seconds": 1.5}}],
        extra={
            "load_profile": {
                "target_request_rate": 6,
                "stages": [{"duration_seconds": 20, "target_users": 20}],
                "executor_options": {
                    "executor": "ramping-arrival-rate",
                    "rate_stages": [
                        {"duration_seconds": 4, "target_rate": 6},
                        {"duration_seconds": 12, "target_rate": 6},
                        {"duration_seconds": 4, "target_rate": 0},
                    ],
                },
            }
        },
    )
    report, script = result["report"], result["script"]
    # 6 req/s = 2 journeys/s; 2 pauses of 1 s keep 4 users in flight: 4 x 3 = 12 of 72.
    assert "'steady_http_requests': ['count>=60']" in script
    steady = next(
        c for c in report["verdict"]["checks"] if c["metric"] == "Steady-state requests" and not c.get("journey")
    )
    assert steady["passed"] is True, steady
    assert report["verdict"]["overall_passed"] is True, report["verdict"]


def test_imported_response_shape_in_verify_and_real_k6(setup, shop):
    """Both requests return 200. A documented type mismatch still fails the check."""
    import json

    client, engine, *_ = setup
    contract = Path(__file__).with_name("fixtures") / "practice-catalogue-contract.json"
    imported = client.post("/api/import-endpoints", files={"file": (contract.name, contract.read_bytes())})
    assert imported.is_success, imported.text
    source = imported.json()["endpoints"][0]
    draft = client.post(
        "/api/plan",
        json={
            "target_base_url": shop,
            "goal": "Check the catalogue response",
            "max_users": 1,
            "endpoints": [source],
        },
    )
    assert draft.is_success, draft.text
    model = draft.json()["load_model"]
    good = model["scenarios"][0]["steps"][0]
    assert any(check["kind"] == "json_shape" for check in good["assertions"])
    generated = client.post(f"/api/plan/{draft.json()['plan_id']}/generate", json={"tool": "k6", "load_model": model})
    assert generated.is_success, generated.text
    verification = client.post("/api/preflight", json={"script_id": generated.json()["script_id"]})
    assert verification.is_success and verification.json()["all_ok"], verification.text

    bad_schema = json.loads(good["assertions"][-1]["value"])
    bad_schema["properties"]["items"]["items"]["properties"]["id"] = {"type": "string"}
    wrong = {
        "name": "Catalogue with wrong ID type",
        "method": "GET",
        "path": "/products",
        "assertions": [{"kind": "json_shape", "value": json.dumps(bad_schema)}],
    }
    result = _run(client, engine, shop, steps=[good, wrong])
    report = result["report"]
    assert report["verdict"]["overall_passed"] is False
    assert _endpoint(report, good["name"])["checks_failed"] == 0
    assert _endpoint(report, wrong["name"])["checks_failed"] > 0


def test_account_catalogue_and_cart_reads_on_real_k6(setup, shop):
    """Cover the remaining customer routes through a generated practice workload."""
    client, engine, *_ = setup
    steps = [
        {
            "name": "sign up",
            "method": "POST",
            "path": "/auth/signup",
            "once_per_user": True,
            "body": {
                "email": "walkthrough-${vu}@practice.test",
                "password": "Practice-123",
                "name": "Walkthrough User",
            },
            "assertions": [{"kind": "status", "value": "201"}],
        },
        {
            "name": "sign in new account",
            "method": "POST",
            "path": "/auth/login",
            "once_per_user": True,
            "body": {"email": "walkthrough-${vu}@practice.test", "password": "Practice-123"},
            "extract": [{"var": "refresh", "source": "json", "path": "refresh_token"}],
        },
        {
            "name": "refresh session",
            "method": "POST",
            "path": "/auth/refresh",
            "once_per_user": True,
            "body": {"refresh_token": "${refresh}"},
            "extract": [{"var": "token", "source": "json", "path": "access_token"}],
        },
        {"name": "current account", "method": "GET", "path": "/me", "headers": AUTH},
        {
            "name": "catalogue page",
            "method": "GET",
            "path": "/products",
            "query_params": {"size": "5"},
            "extract": [{"var": "item", "source": "json", "path": "items.0.id"}],
        },
        {"name": "product detail", "method": "GET", "path": "/products/${item}"},
        {
            "name": "search catalogue",
            "method": "GET",
            "path": "/search",
            "headers": AUTH,
            "query_params": {"q": "item"},
        },
        *_journey("1")[1:3],
        {"name": "read cart", "method": "GET", "path": "/carts/${cart_id}", "headers": AUTH},
        {"name": "shop health", "method": "GET", "path": "/health"},
    ]
    result = _run(
        client,
        engine,
        shop,
        steps=steps,
        extra={
            "load_profile": {"start_users": 1, "stages": [{"duration_seconds": 6, "target_users": 1}]},
        },
    )
    report = result["report"]
    assert report["verdict"]["overall_passed"] is True, report["verdict"]
    for step in steps:
        endpoint = _endpoint(report, step["name"])
        assert endpoint["requests"] > 0 and endpoint["failed"] == 0
    assert result["stats"]["created"]["signups"] == result["stats"]["created"]["logins"] == 1


def test_authenticated_search_reports_throttling_on_practice_shop(setup, shop):
    client, engine, *_ = setup
    login = _journey("1")[0]
    login["body"] = {"email": "user001@practice.test", "password": "Practice-123"}
    search = {"name": "search catalogue", "path": "/search", "headers": AUTH, "query_params": {"q": "item"}}
    result = _run(
        client,
        engine,
        shop,
        scenarios=[{"name": "search", "steps": [login, search], "think_time": {"min_seconds": 0, "max_seconds": 0}}],
        extra={
            "test_intent": "rate_limit",
            "load_profile": {
                "pre_allocated_vus": 25,
                "stages": [{"duration_seconds": 15, "target_users": 25}],
                "executor_options": {
                    "executor": "ramping-arrival-rate",
                    "start_rate": 8,
                    "rate_stages": [{"duration_seconds": 5, "target_rate": rate} for rate in (8, 35, 35)],
                },
            },
        },
    )
    report = result["report"]
    codes = _endpoint(report, "search catalogue")["status_codes"]
    assert codes["200"] > 0 and codes["429"] > 0
    assert report["evidence"]["throttling"]["count"] == codes["429"]
    assert result["stats"]["responses"]["GET /search 429"] == codes["429"]
