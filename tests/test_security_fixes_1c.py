"""Security review batch 1c: hosted-mode hardening.

See docs/security/review-2026-12.md (findings 5, 6, 13, 14, 15, 17, 18, 19, 20, 21, 26, 27).
"""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.conftest import GATEWAY_SECRET

# ---- findings 5 and 14: execution routes stay closed in hosted mode ----


@pytest.mark.parametrize(
    "path",
    [
        "/api/preflight",
        "/api/explore",
        "/api/jenkins/trigger",
        "/api/jenkins/status",
        "/api/jenkins/stop",
        "/api/jenkins/setup-job",
        "/api/scripts/any-script/run",
    ],
)
def test_execution_routes_are_refused_in_hosted_mode(hosted, path):
    response = hosted("POST", path, "founder", json={})
    assert response.status_code == 403
    assert "isolated runner" in response.json()["detail"]


# ---- finding 15: invitations ----


def _invite(hosted, email="dana@example.com"):
    org = hosted("POST", "/api/organizations", "founder", json={"name": "Acme", "slug": "acme"}).json()["id"]
    invited = hosted("POST", "/api/organization/invitations", "founder", org, json={"email": email, "role": "member"})
    return invited.json()


def _accept(client_call, token, who, email=None):
    from perfagent.api.app import app

    headers = {
        "X-PerfAgent-Gateway-Secret": GATEWAY_SECRET,
        "X-PerfAgent-Subject": who,
        "X-PerfAgent-Assurance": "mfa",
    }
    if email:
        headers["X-PerfAgent-Email"] = email
    with TestClient(app) as client:
        return client.post("/api/invitations/accept", headers=headers, json={"token": token})


def test_invitation_link_keeps_the_token_out_of_the_query_string(hosted):
    invited = _invite(hosted)
    assert invited["accept_path"] == "/sign-in#invitation=" + invited["token"]


def test_invitation_works_only_for_the_verified_email_it_was_sent_to(hosted):
    invited = _invite(hosted)
    refused = _accept(hosted, invited["token"], "eve", email="eve@example.com")
    assert refused.status_code == 403
    assert refused.json()["detail"] == "This invitation was sent to a different email address."
    accepted = _accept(hosted, invited["token"], "dana", email="Dana@Example.com")
    assert accepted.status_code == 200


def test_invitations_require_a_verified_email_by_default(hosted):
    # QA E-1: without the gateway's email, a forwarded or leaked link must not work.
    invited = _invite(hosted)
    refused = _accept(hosted, invited["token"], "eve")
    assert refused.status_code == 403
    assert refused.json()["detail"] == "Invitations need a verified email address from the sign-in gateway."
    # The refused attempt does not use up the invitation.
    assert _accept(hosted, invited["token"], "dana", email="dana@example.com").status_code == 200


def test_owners_can_turn_the_email_requirement_off(hosted, monkeypatch):
    from perfagent.api import access

    invited = _invite(hosted)
    monkeypatch.setattr(access.get_settings(), "perfagent_invitations_require_email", False)
    assert _accept(hosted, invited["token"], "dana").status_code == 200


# ---- finding 19: health does not describe the database to hosted members ----


def test_health_hides_database_location_in_hosted_mode(hosted):
    database = hosted("GET", "/api/health", "founder").json()["database"]
    assert set(database) == {"backend", "schema_up_to_date"}


def test_health_shows_database_details_locally():
    from perfagent.api.app import app

    with TestClient(app) as client:
        assert {"host", "name", "schema_revision"} <= set(client.get("/api/health").json()["database"])


# ---- finding 21: list limits are bounded ----


@pytest.mark.parametrize("path", ["/api/audit?limit=100000", "/api/traces?limit=0", "/api/runs?limit=501"])
def test_list_limits_are_bounded(path):
    from perfagent.api.app import app

    with TestClient(app) as client:
        assert client.get(path).status_code == 422


# ---- finding 18: security headers ----


def test_pages_carry_a_content_security_policy():
    from perfagent.api.app import app

    with TestClient(app) as client:
        page = client.get("/legacy")
    policy = page.headers["content-security-policy"]
    for part in ("object-src 'none'", "frame-ancestors 'none'", "base-uri 'self'", "form-action 'self'"):
        assert part in policy
    assert "strict-transport-security" not in page.headers  # plain http


def test_hosted_https_responses_carry_hsts(monkeypatch):
    from perfagent.api import browser_security
    from perfagent.config import Settings

    settings = Settings(_env_file=None, perfagent_access_mode="managed")
    monkeypatch.setattr(browser_security, "get_settings", lambda: settings)
    from fastapi import FastAPI

    app = FastAPI()
    app.add_middleware(browser_security.BrowserWriteProtection)
    app.get("/ping")(lambda: {"ok": True})
    with TestClient(app, base_url="https://testserver") as client:
        assert client.get("/ping").headers["strict-transport-security"].startswith("max-age=")


# ---- finding 6: Git in hosted mode ----


def test_git_in_hosted_mode_needs_an_allow_list_and_a_public_host(monkeypatch):
    from perfagent.config import Settings
    from perfagent.gitexport import publisher
    from perfagent.gitexport.framework import ExportError

    settings = Settings(_env_file=None, perfagent_access_mode="managed")
    monkeypatch.setattr("perfagent.config.get_settings", lambda: settings)
    target = publisher.GitTarget(repo_url="https://git.internal.example/org/repo.git")
    with pytest.raises(ExportError, match="GIT_ALLOWED_HOSTS"):
        publisher.validate_target(target)

    allowed = publisher.GitTarget(
        repo_url="https://git.internal.example/org/repo.git", allowed_hosts=["git.internal.example"]
    )
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.1.2.3", 443))])
    with pytest.raises(ExportError, match="private or reserved"):
        publisher.validate_target(allowed)


def test_git_calls_allow_only_https_and_ssh(tmp_path):
    from perfagent.gitexport import publisher

    git = publisher._Git(publisher.GitTarget(repo_url="https://github.com/o/r.git"), tmp_path)
    options = git._safety()
    assert ["-c", "protocol.allow=never"] == options[:2]
    assert "protocol.file.allow=always" not in options
    assert publisher._git_env(publisher.GitTarget(repo_url="https://github.com/o/r.git"))["GIT_LFS_SKIP_SMUDGE"] == "1"


# ---- finding 17: site verification connects to the address it checked ----


def test_site_verification_connects_to_the_checked_address(monkeypatch):
    from perfagent.api import targets

    monkeypatch.setattr(targets.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["host"] = request.headers["host"]
        seen["sni"] = request.extensions.get("sni_hostname")
        return httpx.Response(200, content=iter([b"perfagent-verification=abc", b"x" * 10_000]))

    real_client = httpx.Client
    monkeypatch.setattr(targets.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    text = targets.fetch_proof("https://shop.example")
    assert seen == {
        "url": "https://93.184.216.34/.well-known/perfagent-verification.txt",
        "host": "shop.example",
        "sni": "shop.example",
    }
    assert len(text) == targets.MAX_PROOF_BYTES


def test_site_verification_refuses_a_private_address(monkeypatch):
    from fastapi import HTTPException

    from perfagent.api import targets

    monkeypatch.setattr(targets.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("127.0.0.1", 443))])
    with pytest.raises(HTTPException) as caught:
        targets.fetch_proof("https://shop.example")
    assert caught.value.status_code == 422


# ---- finding 13 is covered in tests/test_managed_egress.py ----


# ---- findings 26 and 27: no prompt text in debug logs, AI keys are secrets ----


def test_ai_keys_never_show_in_settings_repr():
    from pydantic import SecretStr

    from perfagent.config import Settings

    settings = Settings(_env_file=None, anthropic_api_key=SecretStr("sk-ant-very-secret"))
    assert "very-secret" not in repr(settings)
    assert settings.anthropic_api_key.get_secret_value() == "sk-ant-very-secret"


def test_guardrail_debug_log_holds_no_prompt_text(monkeypatch):
    from pydantic import BaseModel

    import perfagent.guardrails as guardrails

    class Reply(BaseModel):
        text: str

    class Echo:
        name = model = "fake"

        def structured(self, *, response_model, system, user):
            return response_model(text="ok")

    logged = []
    monkeypatch.setattr(guardrails, "_debug_on", lambda: True)
    monkeypatch.setattr(guardrails.tracing, "record", lambda **_: None)
    monkeypatch.setattr(guardrails._log, "info", lambda event, **kw: logged.append((event, kw)))
    guardrails.GuardedProvider(Echo()).structured(response_model=Reply, system="s", user="checkout for Jane Doe")
    sent = dict(logged)["guardrail.debug.sent_to_llm"]
    assert "Jane" not in repr(sent)
    assert set(sent) == {"redaction_counts", "injections", "user_chars", "user_sha256"}


# ---- follow-ups from the second review ----


def test_a_repeated_email_header_is_refused(hosted):
    from perfagent.api.app import app

    with TestClient(app) as client:
        response = client.get(
            "/api/me",
            headers=[
                ("X-PerfAgent-Gateway-Secret", GATEWAY_SECRET),
                ("X-PerfAgent-Subject", "founder"),
                ("X-PerfAgent-Assurance", "mfa"),
                ("X-PerfAgent-Email", "founder@example.com"),
                ("X-PerfAgent-Email", "victim@example.com"),
            ],
        )
    assert response.status_code == 401


def test_hsts_is_not_sent_by_a_local_workspace():
    from perfagent.api.app import app

    with TestClient(app, base_url="https://testserver") as client:
        assert "strict-transport-security" not in client.get("/api/tools").headers


def test_hosted_git_is_pinned_to_the_checked_address(monkeypatch, tmp_path):
    from perfagent.config import Settings
    from perfagent.gitexport import publisher
    from perfagent.gitexport.framework import ExportError

    settings = Settings(_env_file=None, perfagent_access_mode="managed")
    monkeypatch.setattr("perfagent.config.get_settings", lambda: settings)
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("140.82.112.3", 443))])
    git = publisher._Git(publisher.GitTarget(repo_url="https://github.com/o/r.git"), tmp_path)
    assert "http.curloptResolve=github.com:443:140.82.112.3" in git._safety()
    assert "http.followRedirects=false" in git._safety()
    with pytest.raises(ExportError, match="https://"):
        publisher.validate_target(
            publisher.GitTarget(
                repo_url="git@github.com:o/r.git", allowed_hosts=["github.com"], use_machine_credentials=True
            )
        )


@pytest.mark.parametrize("address", ["64:ff9b::a00:1", "2002:a00:1::1"])
def test_git_refuses_addresses_that_translate_to_private_ipv4(monkeypatch, address):
    from perfagent.gitexport import publisher
    from perfagent.gitexport.framework import ExportError

    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(10, 1, 6, "", (address, 443, 0, 0))])
    with pytest.raises(ExportError, match="private or reserved"):
        publisher.public_address("git.example")
