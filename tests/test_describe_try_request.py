"""Describe's Try one request: one confirmed request to the tester's site, both sides shown masked."""

from __future__ import annotations

import http.server
import json
import threading

import pytest
from fastapi.testclient import TestClient

from perfagent.api.app import app


class Site(http.server.BaseHTTPRequestHandler):
    seen: list[dict] = []

    def _record(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode() if length else ""
        Site.seen.append({"method": self.command, "path": self.path, "headers": dict(self.headers), "body": body})
        return body

    def do_GET(self):  # noqa: N802
        self._record()
        if self.path.startswith("/moved"):
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()
            return
        self._send(200, {"items": [{"id": 7, "name": "Lamp", "price": 19.5}], "total": 1, "owner": "ada@shop.test"})

    def do_POST(self):  # noqa: N802
        body = json.loads(self._record() or "{}")
        if body.get("password") != "pa55word!":
            self._send(401, {"detail": "Email or password is wrong."})
            return
        self._send(200, {"access_token": "tok-123456", "user": {"email": body.get("email"), "id": 3}})

    def _send(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


@pytest.fixture
def site():
    Site.seen = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def send(**body):
    return TestClient(app).post("/api/describe/try-request", json={"confirmed": True, **body})


def test_a_sign_in_shows_both_sides_with_secrets_and_data_values_hidden(site):
    response = send(
        target=site,
        method="POST",
        path="/auth/login",
        body={"email": "${email}", "password": "${password}"},
        data_row={"email": "ada@example.com", "password": "pa55word!"},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == 200 and result["elapsed_ms"] >= 0
    # The site got the real values from the data row...
    assert json.loads(Site.seen[0]["body"]) == {"email": "ada@example.com", "password": "pa55word!"}
    # ...and nothing shown back contains them or the token.
    shown = json.dumps(result)
    assert "pa55word!" not in shown and "ada@example.com" not in shown and "tok-123456" not in shown
    assert result["request"]["method"] == "POST" and result["request"]["url"].endswith("/auth/login")
    # Secret-named fields are listed by name (for "exists" checks); their values stay hidden.
    assert {"user.id", "access_token"} <= set(result["fields"])


def test_a_read_shows_the_reply_values_with_query_and_secret_headers(site):
    result = send(
        target=site,
        method="GET",
        path="/products",
        query={"page": "1", "api_key": "k-999"},
        headers={"Authorization": "Bearer abc", "Accept": "application/json"},
    ).json()
    assert Site.seen[0]["path"] == "/products?page=1&api_key=k-999"
    assert Site.seen[0]["headers"]["Authorization"] == "Bearer abc"
    assert result["request"]["headers"] == {"Authorization": "‹hidden›", "Accept": "application/json"}
    assert "k-999" not in result["request"]["url"] and "page=1" in result["request"]["url"]
    body = result["response"]["body"]
    assert '"Lamp"' in body and "19.5" in body and "ada@shop.test" not in body
    assert {"items.0.id", "items.0.price", "total"} <= set(result["fields"])


def test_a_redirect_is_not_followed_and_values_from_earlier_replies_are_named(site):
    result = send(target=site, method="GET", path="/moved/${order_id}").json()
    assert result["status"] == 302 and result["response"]["redirect"] == "/elsewhere"
    assert result["unresolved"] == ["order_id"] and len(Site.seen) == 1


def test_refusals_say_what_to_do(site):
    assert send(target=site, method="DELETE", path="/x").status_code == 422
    unconfirmed = TestClient(app).post(
        "/api/describe/try-request", json={"target": site, "method": "GET", "path": "/x"}
    )
    assert unconfirmed.status_code == 422 and "Confirm" in unconfirmed.json()["detail"]
    assert "starts with /" in send(target=site, method="GET", path="http://evil.test/").json()["detail"]
    assert "http://" in send(target="ftp://shop.test", method="GET", path="/").json()["detail"]
    assert send(target="http://user:pw@shop.test", method="GET", path="/").status_code == 422
    unreachable = send(target="http://127.0.0.1:1", method="GET", path="/")
    assert unreachable.status_code == 502 and "could not reach" in unreachable.json()["detail"]
    assert not Site.seen
