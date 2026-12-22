"""F6 batch 4: readiness rows for sign-in and access, load addresses, the project bypass default."""

from __future__ import annotations

import httpx
import pytest

from perfagent.contracts.load_model import LoadModel
from perfagent.runner import load_addresses as addresses
from perfagent.runner.access_readiness import access_values_check, bot_check, is_base32, sign_in_check
from perfagent.runner.process_environment import browser_fill_environment, wanted_names

SEED = "JBSWY3DPEHPK3PXP"


def _model(**extra) -> LoadModel:
    return LoadModel.model_validate(
        {
            "target_base_url": "http://127.0.0.1:8010",
            "scenarios": [{"name": "Shop", "steps": [{"name": "Products", "path": "/products"}]}],
            "load_profile": {"stages": [{"duration_seconds": 60, "target_users": 10}]},
            **extra,
        }
    )


SIGN_IN = {
    "kind": "sign_in",
    "url": "/auth/login",
    "fields": {"email": "${email}", "password": "${env:PERF_FILL_SHOP_PASSWORD}"},
    "mfa": {"url": "/auth/mfa", "seed": "${env:PERF_FILL_TOTP_SEED}"},
}
DATA = {"filename": "users.csv", "fields": ["email"], "row_count": 4}


def test_access_values_names_every_hidden_value_and_checks_seeds():
    model = _model(
        auth=SIGN_IN,
        data_file=DATA,
        access={"bypass_header": {"name": "X-Load-Test", "env": "PERF_FILL_BOT_BYPASS"}},
    )
    assert wanted_names(model) == ["PERF_FILL_BOT_BYPASS", "PERF_FILL_SHOP_PASSWORD", "PERF_FILL_TOTP_SEED"]
    missing = access_values_check(model, {"PERF_FILL_BOT_BYPASS": "x"})
    assert not missing["ok"] and "PERF_FILL_SHOP_PASSWORD, PERF_FILL_TOTP_SEED" in missing["detail"]
    bad = access_values_check(
        model, {"PERF_FILL_BOT_BYPASS": "x", "PERF_FILL_SHOP_PASSWORD": "p", "PERF_FILL_TOTP_SEED": "not-a-seed!"}
    )
    assert not bad["ok"] and "PERF_FILL_TOTP_SEED is not a base32" in bad["detail"]
    good = access_values_check(
        model, {"PERF_FILL_BOT_BYPASS": "secret-x", "PERF_FILL_SHOP_PASSWORD": "p", "PERF_FILL_TOTP_SEED": SEED}
    )
    assert good["ok"] and "secret-x" not in good["detail"]
    assert access_values_check(_model(), {}) is None
    assert is_base32("jbsw y3dp ehpk 3pxp") and not is_base32("")


def test_browser_sign_in_values_reach_the_capture(monkeypatch):
    model = _model(
        data_file={"filename": "a.csv", "fields": ["email"], "row_count": 2},
        auth={
            "kind": "browser_capture",
            "steps": [
                {"kind": "goto", "path": "/shop/sso"},
                {"kind": "fill", "selector": "#password", "value": "${env:PERF_FILL_SSO_PASSWORD}"},
                {"kind": "fill", "selector": "#code", "value": "${totp:PERF_FILL_SSO_SEED}"},
            ],
            "key": "token",
        },
    )
    monkeypatch.setenv("PERF_FILL_SSO_PASSWORD", "pw")
    monkeypatch.setenv("PERF_FILL_SSO_SEED", "1111")
    assert browser_fill_environment(model) == {"PERF_FILL_SSO_PASSWORD": "pw", "PERF_FILL_SSO_SEED": "1111"}
    check = access_values_check(model)
    assert not check["ok"] and "PERF_FILL_SSO_SEED is not a base32" in check["detail"]


def test_sign_in_plan_rules():
    ok = sign_in_check(_model(auth=SIGN_IN, data_file={**DATA, "row_count": 20}), rows=20)
    assert ok["ok"] and not ok.get("warn") and "each user signs in once" in ok["detail"]
    shared = sign_in_check(
        _model(auth={**SIGN_IN, "session": "shared", "default_lifetime_seconds": 30}, data_file=DATA)
    )
    assert not shared["ok"] and "shared session lasts 30 s" in shared["detail"]
    replay = sign_in_check(_model(auth=SIGN_IN, data_file=DATA), rows=4)
    assert replay["ok"] and replay["warn"] and "10 users share 4 MFA accounts" in replay["detail"]
    login_step = _model(
        auth=SIGN_IN,
        data_file=DATA,
        scenarios=[{"name": "Shop", "steps": [{"name": "Login", "method": "POST", "path": "/auth/login"}]}],
    )
    looped = sign_in_check(login_step, rows=20)
    assert not looped["ok"] and "/auth/login signs in on every pass" in looped["detail"]
    slow = sign_in_check(
        _model(auth={**SIGN_IN, "session": "pool", "pool_size": 500, "rate_per_second": 1}, data_file=DATA), rows=500
    )
    assert slow["warn"] and "minutes before the load starts" in slow["detail"]
    capture = sign_in_check(
        _model(
            auth={
                "kind": "browser_capture",
                "steps": [{"kind": "goto", "path": "/"}],
                "key": "t",
                "lifetime_seconds": 60,
            },
            load_profile={"stages": [{"duration_seconds": 600, "target_users": 5}]},
        )
    )
    assert not capture["ok"] and "Browser sessions last 1 minutes" in capture["detail"]
    assert sign_in_check(_model()) is None


def test_bot_protection_row_follows_the_last_run_of_this_version():
    plain, bypassed = _model(), _model(access={"bypass_header": {"name": "X-Load-Test", "env": "PERF_FILL_BOT_BYPASS"}})
    stopped = {
        "execution": {"stopped_reason": "bot_protection"},
        "snapshot": {"bot_blocked": [{"vendor": "cloudflare", "name": "Products", "requests": 40}]},
    }
    row = bot_check(plain, stopped)
    assert not row["ok"] and "(Cloudflare)" in row["detail"] and "Add the client's bypass header" in row["detail"]
    assert "Check the bypass value" in bot_check(bypassed, stopped)["detail"]
    warned = bot_check(plain, {"snapshot": stopped["snapshot"]})
    assert warned["ok"] and warned["warn"] and "Cloudflare blocked 40 requests" in warned["detail"]
    assert bot_check(bypassed, None)["detail"] == "Sends the bypass header X-Load-Test"
    assert bot_check(plain, None) is None


def test_load_addresses_look_up_only_when_asked(monkeypatch):
    calls = []
    monkeypatch.setattr(addresses, "lookup_public_address", lambda: calls.append(1) or "203.0.113.7")
    quiet = addresses.load_addresses(hosted=False, configured="")
    assert quiet["addresses"] == [] and not calls and addresses.ECHO_SERVICE in quiet["message"]
    found = addresses.load_addresses(hosted=False, configured="", lookup=True)
    assert found["addresses"] == ["203.0.113.7"] and found["looked_up"] and calls == [1]
    hosted = addresses.load_addresses(hosted=True, configured="198.51.100.4, 198.51.100.0/28, bad", lookup=True)
    assert hosted["addresses"] == ["198.51.100.4", "198.51.100.0/28"] and calls == [1]  # hosted never looks up
    assert "self-hosted runners" in hosted["ci_note"]


def test_a_failed_lookup_returns_nothing(monkeypatch):
    def refuse(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(addresses.httpx, "get", refuse)
    assert addresses.lookup_public_address() == ""


@pytest.fixture
def client():
    # The conftest safety net gives this test its own throw-away database.
    from fastapi.testclient import TestClient

    from perfagent.api.app import app

    with TestClient(app) as test_client:
        yield test_client


def test_project_keeps_a_bypass_header_name_never_a_value(client, monkeypatch):
    from perfagent.api import access

    monkeypatch.setattr(access, "managed_execution_blocked", lambda: False)
    created = client.post(
        "/api/projects",
        json={"name": "F6 shop", "bot_bypass": {"name": "X-Load-Test", "env": "PERF_FILL_BOT_BYPASS"}},
    )
    assert created.status_code == 200, created.text
    project = created.json()
    assert project["bot_bypass"] == {"name": "X-Load-Test", "env": "PERF_FILL_BOT_BYPASS"}
    refused = client.post("/api/projects", json={"name": "F6 bad", "bot_bypass": {"name": "X-A", "env": "secret"}})
    assert refused.status_code == 422
    plain = client.post("/api/projects", json={"name": "F6 plain"}).json()
    assert "bot_bypass" not in plain
    reply = client.get(f"/api/projects/{project['project_id']}/load-addresses")
    assert reply.status_code == 200 and reply.json()["mode"] == "local" and reply.json()["addresses"] == []
