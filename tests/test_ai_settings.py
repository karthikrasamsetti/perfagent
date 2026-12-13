"""AI settings screen and connection tests (security plan, batch 3c)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from perfagent.api import ai_settings
from perfagent.api.app import app
from perfagent.config import Settings
from perfagent.usage import Usage

KEY = "sk-test-0123456789abcdefSECRET"


def configure(monkeypatch, **values) -> Settings:
    settings = Settings(_env_file=None, **values)
    monkeypatch.setattr(ai_settings, "get_settings", lambda: settings)
    return settings


def test_settings_list_jobs_and_providers_without_keys(monkeypatch):
    configure(
        monkeypatch,
        openai_api_key=KEY,
        perfagent_ai_model="openai:gpt-4o",
        perfagent_ai_models={"reports": "ollama:llama3.1:8b"},
        perfagent_ai_fallbacks={"default": "gemini:gemini-2.5-flash"},
    )
    response = TestClient(app).get("/api/ai-settings")
    assert response.status_code == 200
    assert KEY not in response.text and "SECRET" not in response.text
    body = response.json()
    jobs = {job["job"]: job for job in body["jobs"]}
    assert jobs["planning"]["model"] == "openai:gpt-4o" and jobs["planning"]["fallback"] == "gemini:gemini-2.5-flash"
    assert jobs["reports"]["model"] == "ollama:llama3.1:8b"
    providers = {item["provider"]: item for item in body["providers"]}
    assert providers["openai"]["used"] and providers["openai"]["ready"]
    assert providers["ollama"]["ready"] and providers["ollama"]["address"] == "http://localhost:11434/v1"
    assert providers["gemini"]["used"] and not providers["gemini"]["ready"]
    assert "GEMINI_API_KEY" in providers["gemini"]["missing"]
    assert not providers["anthropic"]["used"]
    # Used providers come first.
    assert [item["used"] for item in body["providers"]][:3] == [True, True, True]


def test_a_broken_setting_is_reported_not_raised(monkeypatch):
    configure(monkeypatch, llm_provider="nonsense")
    body = TestClient(app).get("/api/ai-settings").json()
    assert "LLM_PROVIDER" in body["problem"] and body["jobs"][0]["model"] == ""


class Adapter:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.name = self.provider = "openai"
        self.model = "gpt-4o"
        self.last_usage = Usage(prompt_tokens=10, completion_tokens=2, model="gpt-4o", provider="openai")

    def structured(self, *, response_model, system, user):
        if self.error:
            raise self.error
        return response_model(reply="ok")


def test_a_configured_model_can_be_tested(monkeypatch):
    configure(monkeypatch, openai_api_key=KEY)
    monkeypatch.setattr(ai_settings, "make_adapter", lambda text, s: Adapter())
    body = TestClient(app).post("/api/ai-settings/test", json={"model": "openai:gpt-4o-2024-11-20"}).json()
    assert body["ok"] is True and body["message"] == "Connected." and body["tokens"] == 12
    assert body["cost_usd"] == pytest.approx(10 / 1e6 * 2.5 + 2 / 1e6 * 10, abs=1e-6)


def test_failures_say_what_to_check_without_the_providers_text(monkeypatch):
    configure(monkeypatch, openai_api_key=KEY)

    class AuthenticationError(Exception):
        pass

    monkeypatch.setattr(
        ai_settings, "make_adapter", lambda text, s: Adapter(AuthenticationError("Incorrect API key sk-test-...SECRET"))
    )
    body = TestClient(app).post("/api/ai-settings/test", json={"model": "openai:gpt-4o-2024-11-20"}).json()
    assert body["ok"] is False and body["message"].startswith("The provider refused the key.")
    assert "SECRET" not in body["message"] and "Incorrect" not in body["message"]


def test_only_configured_models_can_be_tested(monkeypatch):
    configure(monkeypatch, openai_api_key=KEY)
    refused = TestClient(app).post("/api/ai-settings/test", json={"model": "compatible:anything"})
    assert refused.status_code == 422


def test_hosted_members_below_admin_cannot_see_or_test(hosted):
    from tests.test_org_members import _join, _new_org

    acme = _new_org(hosted)
    _join(hosted, acme, "mo@example.com", "member", "mo")
    assert hosted("GET", "/api/ai-settings", "mo").status_code == 403
    assert hosted("POST", "/api/ai-settings/test", "mo", json={"model": "openai:x"}).status_code == 403
    assert hosted("GET", "/api/ai-settings", "founder", acme).status_code == 200


def test_wrapped_provider_status_reports_a_refused_key_without_leaking_it(monkeypatch):
    configure(monkeypatch, openai_api_key=KEY)

    class UpstreamError(Exception):
        status_code = 401

    wrapped = RuntimeError("Retry failed")
    wrapped.__cause__ = RuntimeError("Provider error wrapper")
    wrapped.__cause__.__cause__ = UpstreamError("Incorrect token SECRET")
    monkeypatch.setattr(ai_settings, "make_adapter", lambda text, s: Adapter(wrapped))
    body = TestClient(app).post("/api/ai-settings/test", json={"model": "openai:gpt-4o-2024-11-20"}).json()
    assert body["ok"] is False and body["message"].startswith("The provider refused the key.")
    assert "SECRET" not in body["message"]
