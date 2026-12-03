"""Real-k6 acceptance on the practice shop API (G1).

Runs a whole shopping journey through PerfAgent's own API: upload test accounts,
draft, generate, run with the real k6 binary, and read the report. Then asks the
practice server what it actually received, so the proof does not rest on PerfAgent's
own numbers. Runs only when a k6 binary is installed.
"""

from __future__ import annotations

import socket
import threading
from time import monotonic, sleep

import httpx
import pytest
import uvicorn
from sqlalchemy.orm import Session

from perfagent.db.models import RunResultRow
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
    server = uvicorn.Server(
        uvicorn.Config(practice.app, host="127.0.0.1", port=port, log_level="warning")
    )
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


def _run(client, engine, shop, quantity: str = "", steps: list[dict] | None = None,
         scenarios: list[dict] | None = None) -> dict:
    httpx.post(shop + "/practice/reset")
    accounts = httpx.get(shop + "/practice/users.csv").text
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
    model = drafted.json()["load_model"] | {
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
    generated = client.post(
        f"/api/plan/{drafted.json()['plan_id']}/generate", json={"tool": "k6", "load_model": model}
    )
    assert generated.status_code == 200, generated.text
    started = client.post(
        f"/api/scripts/{generated.json()['script_id']}/run", json={"release_label": "practice"}
    )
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
    result = _run(client, engine, shop, "${randomInt(1,3)}")
    report, stats, script = result["report"], result["stats"], result["script"]
    assert report["verdict"]["overall_passed"] is True, report["verdict"]
    orders = _endpoint(report, "place order")
    assert (
        orders["requests"] > 0
        and orders["failed"] == 0
        and orders["status_codes"] == {"201": orders["requests"]}
    )
    # The server's own counts agree with the report: every order PerfAgent counted was
    # really created, with cart and order IDs carried from earlier responses, none rejected.
    assert (
        stats["created"]["orders"] == stats["responses"]["POST /orders 201"] == orders["requests"]
    )
    assert stats["created"]["carts"] == orders["requests"]
    assert (
        stats["responses"]["GET /orders/{order_id} 200"]
        == _endpoint(report, "check order")["requests"]
    )
    assert not [key for key in stats["responses"] if key.split()[-1][0] in "45"], stats["responses"]
    # Each of the 5 virtual users signed in once, with its own account, and kept its
    # token for the rest of the run.
    assert stats["created"]["logins"] == 5 and stats["accounts_signed_in"] == 5
    assert (
        stats["responses"]["POST /auth/login 200"] == _endpoint(report, "sign in")["requests"] == 5
    )
    assert (
        "crypto.randomUUID()" in script and "jslib.k6.io" not in script
    )  # nothing downloaded at run time


def test_a_wrong_body_is_caught_and_named(setup, shop):  # noqa: F811
    client, engine, *_ = setup
    result = _run(client, engine, shop, "${randomInt(11,12)}")  # the API allows 1 to 10
    report, stats = result["report"], result["stats"]
    assert report["verdict"]["overall_passed"] is False
    added = _endpoint(report, "add item")
    assert (
        added["status_codes"] == {"422": added["requests"]} and added["failed"] == added["requests"]
    )
    assert stats["responses"]["POST /carts/{cart_id}/items 422"] == added["requests"]
    assert "orders" not in stats["created"]  # nothing was bought with an invalid cart
    failed = {e["name"] for e in report["snapshot"]["per_endpoint"] if e["failed"]}
    assert "add item" in failed and "new cart" not in failed


# A 1x1 PNG (68 bytes): the receipt endpoint accepts PNG, JPEG or PDF files.
RECEIPT_PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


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
            "files": [{"field": "file", "filename": "receipt.png", "content_type": "image/png",
                       "content": RECEIPT_PNG, "encoding": "base64"}],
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
            "files": [{"field": "file", "filename": "receipt.pdf",
                       "content_type": "application/pdf", "content": "JVBERi0xLjQK", "encoding": "base64"}],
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
            "assertions": [{"kind": "status", "value": "200"},
                           {"kind": "body_contains", "value": "<price>65.0</price>"}],
        },
    ]
    result = _run(client, engine, shop, steps=steps)
    assert result["report"]["verdict"]["overall_passed"] is True, result["report"]["verdict"]
    receipts = _endpoint(result["report"], "upload receipt")
    quotes = _endpoint(result["report"], "get a shipping quote")
    assert 0 < receipts["requests"] == result["stats"]["created"]["receipts"]
    assert receipts["requests"] == result["stats"]["created"]["receipt_notes"]
    assert 0 < quotes["requests"] == result["stats"]["created"]["shipping_quotes"]
