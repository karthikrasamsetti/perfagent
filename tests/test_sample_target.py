"""The local sample target behaves predictably so testers can try every scenario."""

import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

from perfagent.sample_target import app as sample


@pytest.fixture()
def port():
    server = ThreadingHTTPServer(("127.0.0.1", 0), sample.Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    sample._recent.clear()
    yield server.server_port
    server.shutdown()


def call(port, method, path, body=None, headers=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request(
        method,
        path,
        json.dumps(body) if body is not None else None,
        {"Content-Type": "application/json", **(headers or {})},
    )
    response = connection.getresponse()
    data = json.loads(response.read() or b"null")
    connection.close()
    return response.status, data


def test_core_journey_endpoints(port):
    assert call(port, "GET", "/health") == (200, {"status": "ok"})
    assert call(port, "GET", "/products/2")[1]["id"] == 2
    assert call(port, "GET", "/products/99")[0] == 404
    assert call(port, "POST", "/login", {"username": "ada", "password": "x"}) == (200, {"token": "demo-token"})
    assert call(port, "GET", "/account")[0] == 401
    assert call(port, "GET", "/account", headers={"Authorization": "Bearer demo-token"})[0] == 200
    assert call(port, "POST", "/checkout", {"sku": "A"})[1]["order_id"] == 1001
    assert call(port, "GET", "/search?q=item-3")[1]["results"][0]["name"] == "item-3"


def test_load_behaviours_are_predictable(port):
    statuses = [call(port, "GET", "/limited")[0] for _ in range(12)]
    assert statuses[:8] == [200] * 8 and 429 in statuses[8:]
    sample._orders = 0
    orders = [call(port, "POST", "/orders", {})[1] for _ in range(10)]
    assert sum("orderId" not in order for order in orders) == 1
