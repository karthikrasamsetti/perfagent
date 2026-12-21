"""Signing test accounts in (F6 batch 3): TOTP codes, sessions reused per user or from a pool."""

from __future__ import annotations

import base64
import subprocess

import httpx
import pytest

from perfagent.contracts.load_model import LoadModel, header_env_names
from perfagent.generator import render
from perfagent.generator.k6_signin import TOTP_HELPER, setup_timeout_seconds
from perfagent.practice_api import app as practice
from perfagent.practice_api.idp import PRACTICE_TOTP_SEED, totp
from perfagent.runner.k6_binary import find_k6
from tests.test_practice_api_acceptance import shop  # noqa: F401
from tests.test_run_reliability import setup  # noqa: F401

BASE = {
    "target_base_url": "https://shop.example.test",
    "scenarios": [{"name": "me", "steps": [{"name": "Who am I", "method": "GET", "path": "/me"}]}],
    "load_profile": {"start_users": 1, "stages": [{"duration_seconds": 10, "target_users": 1}]},
}
SIGN_IN = {
    "kind": "sign_in",
    "url": "/auth/login",
    "fields": {"email": "${env:PERF_FILL_EMAIL}", "password": "${env:PERF_FILL_PASSWORD}"},
    "mfa": {"url": "/auth/mfa", "seed": "${env:PERF_FILL_TOTP_SEED}"},
}
needs_k6 = pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary")


def test_old_plans_without_kind_still_load_as_client_credentials():
    model = LoadModel.model_validate(
        BASE | {"auth": {"token_url": "/oauth/token", "client_id": "c", "client_secret": "s"}}
    )
    assert model.auth.kind == "client_credentials"


def test_sign_in_keeps_secrets_out_of_the_plan_and_the_script():
    with pytest.raises(ValueError, match="never sits in the plan"):
        LoadModel.model_validate(BASE | {"auth": {**SIGN_IN, "fields": {"email": "a@b.c", "password": "hunter22"}}})
    with pytest.raises(ValueError, match="never as plain text"):
        LoadModel.model_validate(BASE | {"auth": {**SIGN_IN, "mfa": {"url": "/auth/mfa", "seed": PRACTICE_TOTP_SEED}}})
    with pytest.raises(ValueError, match="data column 'email'"):
        LoadModel.model_validate(
            BASE | {"auth": {**SIGN_IN, "fields": {"email": "${email}", "password": "${env:PERF_FILL_P}"}}}
        )
    model = LoadModel.model_validate(BASE | {"auth": SIGN_IN})
    assert header_env_names(model) == {"PERF_FILL_EMAIL", "PERF_FILL_PASSWORD", "PERF_FILL_TOTP_SEED"}
    script = render(model, "k6")[1]
    assert "(__ENV.PERF_FILL_PASSWORD || '')" in script and "perfagentTotpFresh(seed)" in script
    assert "setupTimeout" not in script and "perfagentSignInPool" not in script
    with pytest.raises(ValueError, match="k6 only"):
        render(model, "locust")


def test_a_pool_signs_in_before_the_test_with_time_for_the_rate_cap():
    model = LoadModel.model_validate(
        BASE | {"auth": {**SIGN_IN, "session": "pool", "pool_size": 40, "rate_per_second": 4}}
    )
    assert setup_timeout_seconds(model.auth) == 40
    script = render(model, "k6")[1]
    assert "setupTimeout: '40s'" in script
    assert "shared.perfagentSessions = perfagentSignInPool();" in script
    assert "perfagentSessionFrom(data);" in script and "(perfagentVuIndex() % 40)" in script
    shared = LoadModel.model_validate(BASE | {"auth": {**SIGN_IN, "session": "shared"}})
    assert "(perfagentVuIndex() % 1)" in render(shared, "k6")[1]


@needs_k6
def test_k6_totp_matches_rfc_6238_and_python(tmp_path):
    seed = base64.b32encode(b"12345678901234567890").decode()
    script = tmp_path / "totp.js"
    script.write_text(
        TOTP_HELPER.replace("import perfagentCrypto", "import { sleep } from 'k6';\nimport perfagentCrypto")
        + f"""
export const options = {{ iterations: 1, vus: 1 }};
export default function () {{
  const codes = [perfagentTotp('{seed}', 59000), perfagentTotp('{seed}', 1111111109000), perfagentTotp('{PRACTICE_TOTP_SEED}', 1000000)];
  console.log('CODES ' + codes.join(','));
}}
""",
        encoding="utf-8",
    )
    out = subprocess.run([find_k6(), "run", "--quiet", str(script)], capture_output=True, text=True, timeout=60)
    line = next(ln for ln in (out.stdout + out.stderr).splitlines() if "CODES " in ln)
    codes = line.split("CODES ", 1)[1].split('"')[0].split(",")
    # RFC 6238 appendix B (8-digit values 94287082 and 07081804) end in these 6 digits.
    assert codes[:2] == ["287082", "081804"]
    assert codes[2] == totp(PRACTICE_TOTP_SEED, 1000)


@pytest.mark.k6
@needs_k6
def test_real_k6_mfa_accounts_sign_in_once_per_user(setup, shop, monkeypatch):  # noqa: F811
    from tests.test_practice_api_acceptance import _run

    client, engine, *_ = setup
    auth = {
        **SIGN_IN,
        "fields": {"email": "${email}", "password": "${password}"},
        "mfa": {"url": "/auth/mfa", "seed": "${totp_seed}"},
    }
    result = _run(
        client,
        engine,
        shop,
        steps=BASE["scenarios"][0]["steps"],
        extra={"auth": auth},
        accounts_path="/practice/mfa-users.csv",
    )
    stats, report = result["stats"], result["report"]
    assert stats["mfa_logins"] == 5, stats  # 5 users, each signs in once with its own MFA account
    assert stats["responses"].get("GET /me 200", 0) > 20 and not stats["responses"].get("GET /me 401"), stats[
        "responses"
    ]
    assert report["verdict"]["overall_passed"] is True, report["verdict"]
    assert PRACTICE_TOTP_SEED not in result["script"] and "Practice-123" not in result["script"]


@pytest.mark.k6
@needs_k6
def test_real_k6_pool_shares_sessions_and_refreshes(setup, shop):  # noqa: F811
    from tests.test_practice_api_acceptance import _run

    client, engine, *_ = setup
    auth = {
        "kind": "sign_in",
        "url": "/auth/login",
        "fields": {"email": "${email}", "password": "${password}"},
        "refresh_url": "/auth/refresh",
        "refresh_before_seconds": 1,
        "session": "pool",
        "pool_size": 2,
    }
    practice.STATE.settings.token_seconds = 4
    try:
        result = _run(client, engine, shop, steps=BASE["scenarios"][0]["steps"], extra={"auth": auth})
    finally:
        practice.STATE.settings.token_seconds = 900
    stats = result["stats"]
    me = stats["responses"].get("GET /me 200", 0)
    # 2 accounts signed in before the test; later sign-ins only when a shared refresh token was used up.
    assert stats["logins"] >= 2 and stats["logins"] < me / 3, stats
    assert stats["accounts_signed_in"] <= 2, stats
    assert stats["responses"].get("POST /auth/refresh 200", 0) >= 2, stats["responses"]
    assert stats["responses"].get("GET /me 401", 0) <= 5, stats["responses"]


@pytest.mark.k6
@needs_k6
def test_real_k6_oidc_password_grant(setup, shop, monkeypatch):  # noqa: F811
    from tests.test_practice_api_acceptance import _run

    client, engine, *_ = setup
    auth = {
        "kind": "sign_in",
        "url": "/oauth/token",
        "body_format": "form",
        "fields": {
            "grant_type": "password",
            "client_id": "practice-spa",
            "username": "${email}",
            "password": "${password}",
        },
    }
    result = _run(client, engine, shop, steps=BASE["scenarios"][0]["steps"], extra={"auth": auth})
    assert result["stats"]["idp_logins"] == 5, result["stats"]
    assert result["report"]["verdict"]["overall_passed"] is True
