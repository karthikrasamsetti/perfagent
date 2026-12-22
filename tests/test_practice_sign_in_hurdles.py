"""Practice shop sign-in hurdles for F6: MFA codes, a practice identity provider, bot protection."""

from __future__ import annotations

import base64
import hashlib
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from perfagent.practice_api import app as practice
from perfagent.practice_api.idp import PRACTICE_TOTP_SEED, hotp, pkce_matches, totp, totp_step

MFA = "mfa001@practice.test"


@pytest.fixture
def api(monkeypatch):
    with TestClient(practice.app) as client:
        client.post("/practice/reset")
        monkeypatch.setattr(practice.STATE.settings, "base_ms", 0)
        monkeypatch.setattr(practice.STATE.settings, "order_ms", 0)
        yield client
        client.post("/practice/reset")


def test_totp_matches_rfc_6238_vectors():
    # RFC 6238 appendix B, SHA-1, 8 digits: the seed is ASCII "12345678901234567890".
    seed = base64.b32encode(b"12345678901234567890").decode()
    assert totp(seed, 59, digits=8) == "94287082"
    assert totp(seed, 1111111109, digits=8) == "07081804"
    assert totp(seed, 2000000000, digits=8) == "69279037"
    assert hotp(b"12345678901234567890", 0) == "755224"  # RFC 4226 appendix D
    assert totp_step(PRACTICE_TOTP_SEED, totp(PRACTICE_TOTP_SEED, 1000), at=1000) == 1000 // 30
    assert totp_step(PRACTICE_TOTP_SEED, totp(PRACTICE_TOTP_SEED, 1000), at=1100) is None  # three steps later


def test_mfa_account_needs_a_code_and_a_code_works_once(api):
    first = api.post("/auth/login", json={"email": MFA, "password": "Practice-123"})
    assert first.status_code == 401 and first.json()["mfa_required"] is True
    code = totp(PRACTICE_TOTP_SEED)
    assert (
        api.post(
            "/auth/mfa",
            json={"mfa_token": first.json()["mfa_token"], "code": "000000" if code != "000000" else "111111"},
        ).status_code
        == 401
    )
    ok = api.post("/auth/mfa", json={"mfa_token": first.json()["mfa_token"], "code": code})
    assert (
        ok.status_code == 200
        and api.get("/me", headers={"Authorization": "Bearer " + ok.json()["access_token"]}).json()["email"] == MFA
    )
    again = api.post("/auth/login", json={"email": MFA, "password": "Practice-123"}).json()["mfa_token"]
    replay = api.post("/auth/mfa", json={"mfa_token": again, "code": code})
    assert replay.status_code == 401 and "already used" in replay.json()["detail"]
    # Ordinary accounts are unchanged, and the shared users.csv has no MFA account.
    assert (
        api.post("/auth/login", json={"email": "user181@practice.test", "password": "Practice-123"}).status_code == 200
    )
    assert "mfa" not in api.get("/practice/users.csv").text
    assert api.get("/practice/mfa-users.csv").text.splitlines()[1] == f"{MFA},Practice-123,{PRACTICE_TOTP_SEED}"
    stats = api.get("/practice/stats").json()
    assert (stats["logins"], stats["mfa_logins"]) == (1, 1) and stats["peak_logins_per_second"] >= 1


def test_browser_mfa_sign_in(api):
    to_code = api.post("/shop/login", data={"email": MFA, "password": "Practice-123"}, follow_redirects=False)
    assert to_code.status_code == 303 and to_code.headers["location"] == "/shop/mfa"
    page = api.get("/shop/mfa")
    assert page.status_code == 200 and "autocomplete='one-time-code'" in page.text
    done = api.post("/shop/mfa", data={"code": totp(PRACTICE_TOTP_SEED)}, follow_redirects=False)
    assert done.status_code == 303 and done.headers["location"] == "/shop/search"
    assert api.get("/shop/search?q=item").status_code == 200
    assert api.get("/practice/stats").json()["mfa_logins"] == 1


def _pkce():
    verifier = "v" * 50
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def test_identity_provider_code_flow_with_pkce(api):
    verifier, challenge = _pkce()
    assert pkce_matches(verifier, challenge) and not pkce_matches("other", challenge)
    query = {
        "response_type": "code",
        "client_id": "practice-spa",
        "redirect_uri": "http://localhost:8010/shop/sso",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": "s1",
    }
    assert "Practice ID" in api.get("/idp/authorize", params=query).text
    assert api.get("/idp/authorize", params={**query, "redirect_uri": "https://evil.test/cb"}).status_code == 400
    assert api.get("/idp/authorize", params={**query, "code_challenge_method": "plain"}).status_code == 400
    login = api.post(
        "/idp/authorize",
        data={**query, "username": "user002@practice.test", "password": "Practice-123"},
        follow_redirects=False,
    )
    assert login.status_code == 303
    back = parse_qs(urlparse(login.headers["location"]).query)
    assert back["state"] == ["s1"]
    swap = {
        "grant_type": "authorization_code",
        "code": back["code"][0],
        "client_id": "practice-spa",
        "redirect_uri": query["redirect_uri"],
    }
    assert api.post("/oauth/token", data={**swap, "code_verifier": "wrong"}).json()["error"] == "invalid_grant"
    login = api.post(
        "/idp/authorize",
        data={**query, "username": "user002@practice.test", "password": "Practice-123"},
        follow_redirects=False,
    )
    code = parse_qs(urlparse(login.headers["location"]).query)["code"][0]
    tokens = api.post(
        "/oauth/token",
        data={**swap, "code": code, "code_verifier": verifier},
        headers={"Origin": "http://localhost:8010"},
    )
    assert tokens.status_code == 200 and tokens.headers["access-control-allow-origin"] == "http://localhost:8010"
    assert (
        api.post("/oauth/token", data={**swap, "code": code, "code_verifier": verifier}).status_code == 400
    )  # used once
    # MFA accounts type a code on the same page.
    mfa = api.post(
        "/idp/authorize", data={**query, "username": MFA, "password": "Practice-123"}, follow_redirects=False
    )
    assert mfa.status_code == 401 and "id='code'" in mfa.text
    mfa = api.post(
        "/idp/authorize",
        data={**query, "username": MFA, "password": "Practice-123", "code": totp(PRACTICE_TOTP_SEED)},
        follow_redirects=False,
    )
    assert mfa.status_code == 303
    assert api.get("/practice/stats").json()["idp_logins"] == 1
    page = api.get("/shop/sso")
    assert (
        "practice-spa" in page.text and '"http://localhost:' in page.text
    )  # testserver host: the IdP is the other name


def test_password_grant_refuses_mfa_accounts(api):
    grant = {
        "grant_type": "password",
        "client_id": "practice-spa",
        "username": "user003@practice.test",
        "password": "Practice-123",
    }
    assert api.post("/oauth/token", data=grant).json()["token_type"] == "Bearer"
    assert api.post("/oauth/token", data={**grant, "password": "nope"}).json()["error"] == "invalid_grant"
    assert "needs MFA" in api.post("/oauth/token", data={**grant, "username": MFA}).json()["error_description"]
    assert api.post("/oauth/token", data={**grant, "client_id": "x"}).status_code == 401
    assert api.post("/oauth/token", data={**grant, "username": "service@practice.test"}).status_code == 400


@pytest.mark.parametrize(
    ("mode", "status", "marker"),
    [("cloudflare", 403, "cf-mitigated"), ("akamai", 403, "server"), ("aws_waf", 405, "x-amzn-waf-action")],
)
def test_bot_mode_blocks_without_the_bypass_header(api, mode, status, marker):
    assert (
        api.post(
            "/practice/bot", json={"mode": mode, "bypass_header": "X-Load-Test", "bypass_value": "letmein"}
        ).status_code
        == 200
    )
    blocked = api.get("/products")
    assert blocked.status_code == status and marker in blocked.headers
    assert blocked.headers["content-type"].startswith("text/html")
    assert api.get("/products", headers={"X-Load-Test": "letmein"}).status_code == 200
    assert api.get("/products", headers={"X-Load-Test": "wrong"}).status_code == status
    # Practice helpers, health and the identity provider are never blocked.
    assert api.get("/health").status_code == 200 and api.get("/practice/stats").json()["bot_blocked"] == 2
    api.post("/practice/reset")
    assert api.get("/products").status_code == 200


def test_bot_rate_mode_and_input_checks(api):
    api.post("/practice/bot", json={"mode": "rate", "per_second": 3})
    codes = [api.get("/products/1").status_code for _ in range(6)]
    assert codes[:3] == [200, 200, 200] and 429 in codes[3:]
    assert api.post("/practice/bot", json={"mode": "cloudflare", "bypass_header": "X-A"}).status_code == 422
    assert api.post("/practice/bot", json={"mode": "nginx"}).status_code == 422
    assert api.post("/practice/bot", json={"mode": "off"}).json()["mode"] == "off"
