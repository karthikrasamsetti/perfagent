"""A local mock target to try every PerfAgent scenario safely.

Standard library only. Run it with:
    python -m perfagent.sample_target.app        (serves on http://127.0.0.1:8000)

Endpoints (all JSON):
    GET  /products               list of products
    GET  /products/{id}          one product (404 for unknown IDs)
    POST /login                  {"token": "demo-token"}; send {"username": "...", "password": "..."}
    GET  /account                needs "Authorization: Bearer demo-token", else 401
    POST /cart                   {"ok": true}
    POST /checkout               {"order_id": 1001, "status": "confirmed"}

Behaviour under load, for trying test purposes (rates are requests in the last second,
counted per endpoint):
    GET  /search?q=...           fast until ~15 req/s, then about 250 ms slower  → Breaking point
    GET  /limited                HTTP 429 above ~8 req/s                         → Rate limit
    POST /orders                 omits "orderId" on every 10th order             → a requirement that fails
    GET  /flash-sale             about 300 ms slower while above ~20 req/s       → Sudden spike
    GET  /health                 always fast                                     → Smoke
"""

from __future__ import annotations

import json
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from urllib.parse import parse_qs, urlsplit

_PRODUCTS = [{"id": i, "name": f"item-{i}", "price": round(9.99 + i, 2)} for i in range(1, 6)]
_lock = Lock()
_recent: dict[str, deque] = defaultdict(deque)
_orders = 0


def _rate(endpoint: str) -> int:
    """Requests to this endpoint in the last second, including this one."""
    now = time.monotonic()
    with _lock:
        window = _recent[endpoint]
        window.append(now)
        while window and window[0] < now - 1:
            window.popleft()
        return len(window)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code: int, payload: dict | list) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(length) or b"{}") if length else {}
        except ValueError:
            return {}

    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
        url = urlsplit(self.path)
        path = url.path.rstrip("/") or "/"
        if path == "/health":
            self._send(200, {"status": "ok"})
        elif path == "/products":
            self._send(200, _PRODUCTS)
        elif path.startswith("/products/"):
            product = next((p for p in _PRODUCTS if str(p["id"]) == path.rsplit("/", 1)[1]), None)
            self._send(200, product) if product else self._send(404, {"error": "not found"})
        elif path == "/account":
            if self.headers.get("Authorization") == "Bearer demo-token":
                self._send(200, {"account_id": 42, "name": "Demo shopper"})
            else:
                self._send(401, {"error": "sign in first"})
        elif path == "/search":
            if _rate("search") > 15:
                time.sleep(0.25)
            query = (parse_qs(url.query).get("q") or [""])[0]
            self._send(200, {"query": query, "results": [p for p in _PRODUCTS if query in p["name"]] or _PRODUCTS[:2]})
        elif path == "/limited":
            if _rate("limited") > 8:
                self._send(429, {"error": "rate limited"})
            else:
                self._send(200, {"ok": True})
        elif path == "/flash-sale":
            if _rate("flash-sale") > 20:
                time.sleep(0.3)
            self._send(200, {"deal": "item-1", "price": 4.99})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        global _orders
        body = self._body()
        path = urlsplit(self.path).path.rstrip("/")
        if path == "/login":
            ok = bool(body.get("username")) or not body
            self._send(200, {"token": "demo-token"}) if ok else self._send(401, {"error": "bad credentials"})
        elif path == "/cart":
            self._send(200, {"ok": True})
        elif path == "/checkout":
            self._send(200, {"order_id": 1001, "status": "confirmed"})
        elif path == "/orders":
            with _lock:
                _orders += 1
                number = _orders
            order = {"status": "created"} if number % 10 == 0 else {"orderId": f"o-{number}", "status": "created"}
            self._send(201, order)
        else:
            self._send(404, {"error": "not found"})

    def log_message(self, *args) -> None:  # keep the terminal quiet
        pass


def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"PerfAgent sample target on http://{host}:{port}  (see the module docstring for endpoints)")
    server.serve_forever()


if __name__ == "__main__":
    serve()
