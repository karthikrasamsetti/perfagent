import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from perfagent.api import browser_security
from perfagent.config import Settings


@pytest.fixture
def client(monkeypatch):
    settings = Settings(perfagent_trusted_browser_origins=["https://trusted.example"])
    monkeypatch.setattr(browser_security, "get_settings", lambda: settings)
    app = FastAPI()
    app.add_middleware(browser_security.BrowserWriteProtection)

    @app.post("/api/action")
    def action():
        return {"accepted": True}

    @app.get("/api/action")
    def read():
        return {"accepted": True}

    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://outside.example"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        [("Origin", "http://testserver"), ("Origin", "https://outside.example")],
    ],
)
def test_browser_write_rejects_untrusted_request(client, headers):
    response = client.post("/api/action", headers=headers)
    assert response.status_code == 403
    assert "origin" in response.json()["detail"]


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"},
        {"Origin": "https://trusted.example"},
        {"Sec-Fetch-Site": "same-origin"},
    ],
)
def test_browser_write_preserves_same_origin_proxy_and_cli_requests(client, headers):
    response = client.post("/api/action", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"accepted": True}


def test_origin_guard_does_not_enable_cors(client):
    response = client.get("/api/action", headers={"Origin": "https://outside.example"})
    assert response.status_code == 200
    assert "Access-Control-Allow-Origin" not in response.headers


def test_browser_security_headers_are_present_on_reads_and_rejected_writes(client):
    for response in (
        client.get("/api/action"),
        client.post("/api/action", headers={"Origin": "https://untrusted.example"}),
    ):
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "same-origin"
        assert response.headers["Cache-Control"] == "no-store"


@pytest.fixture
def local_app(monkeypatch):
    settings = Settings(perfagent_allowed_hosts=["perf.lan"])
    monkeypatch.setattr(browser_security, "get_settings", lambda: settings)
    app = FastAPI()
    app.add_middleware(browser_security.BrowserWriteProtection)

    @app.get("/api/action")
    def read():
        return {"accepted": True}

    return app


@pytest.mark.parametrize("host", ["localhost:8080", "127.0.0.1:5173", "[::1]:8080", "LOCALHOST", "perf.lan:8080"])
def test_local_mode_answers_loopback_and_configured_hosts(local_app, host):
    with TestClient(local_app) as client:
        assert client.get("/api/action", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example:8080", "testserver", "localhost.evil.example", "", "127.0.0.2"])
def test_local_mode_refuses_other_hosts_against_dns_rebinding(local_app, host):
    with TestClient(local_app) as client:
        response = client.get("/api/action", headers={"Host": host})
    assert response.status_code == 400
    assert "PERFAGENT_ALLOWED_HOSTS" in response.json()["detail"]


def test_managed_mode_leaves_host_checks_to_the_gateway(monkeypatch):
    settings = Settings(perfagent_access_mode="managed", perfagent_allowed_hosts=[])
    monkeypatch.setattr(browser_security, "get_settings", lambda: settings)
    app = FastAPI()
    app.add_middleware(browser_security.BrowserWriteProtection)

    @app.get("/api/action")
    def read():
        return {"accepted": True}

    with TestClient(app) as client:
        assert client.get("/api/action", headers={"Host": "perfagent.example.com"}).status_code == 200
