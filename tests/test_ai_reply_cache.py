"""AI reply cache and provider prompt caching (security plan, batch 4a)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from perfagent import ai_budget, ai_prices, tracing
from perfagent.api.app import app
from perfagent.config import Settings
from perfagent.db import get_session
from perfagent.db.models import AICacheRow, OrganizationRow, TraceRow
from perfagent.guardrails import GuardedProvider
from perfagent.guardrails import cache as reply_cache
from perfagent.providers.factory import ModelAdapter
from perfagent.tenancy import organization, unscoped
from perfagent.usage import Usage, extract_usage


class Reply(BaseModel):
    text: str


class Inner:
    name = "router"
    provider = "openai"
    model = "gpt-4o"

    def __init__(self):
        self.calls = 0
        self.last_usage = Usage()

    def cache_identity(self):
        return "openai:gpt-4o"

    def structured(self, *, response_model, system, user):
        self.calls += 1
        self.last_usage = Usage(prompt_tokens=1_000_000, completion_tokens=0, model="gpt-4o", provider="openai")
        # Echo the redacted prompt so identifier restore can be checked.
        return response_model(text=f"answer {self.calls} about {user}")


@pytest.fixture
def cache_on(monkeypatch):
    def apply(**values):
        settings = Settings(_env_file=None, **values)
        monkeypatch.setattr(reply_cache, "settings", lambda: settings)

    apply()
    yield apply
    tracing.set_step("")


def ask(provider, user="Explain the run against api.internal.example"):
    return provider.structured(response_model=Reply, system="Explain.", user=user).text


def traces():
    with get_session() as session:
        return [
            (row.status, row.cost_usd, row.saved_usd) for row in session.query(TraceRow).order_by(TraceRow.created_at)
        ]


def test_the_same_request_is_answered_once_then_from_the_cache(cache_on):
    tracing.set_step("explain_script")
    inner = Inner()
    provider = GuardedProvider(inner)
    first = ask(provider)
    second = ask(provider)
    assert inner.calls == 1 and first == second
    # The stored reply went through the same identifier restore as a fresh one.
    assert "api.internal.example" in second
    assert traces() == [("ok", 2.5, None), ("cached", 0.0, 2.5)]
    assert provider.last_usage.total_tokens == 0


def test_the_stored_reply_holds_placeholders_not_restored_values(cache_on):
    tracing.set_step("explain_script")
    ask(GuardedProvider(Inner()))
    with get_session() as session:
        stored = session.query(AICacheRow).one().reply_json
    assert "api.internal.example" not in stored


def test_drafting_and_the_conversation_always_ask_again(cache_on):
    for step in ("plan", "refine", "chat", "connection_test", ""):
        tracing.set_step(step)
        inner = Inner()
        provider = GuardedProvider(inner)
        ask(provider)
        ask(provider)
        assert inner.calls == 2, step


def test_a_different_prompt_or_organization_is_not_served_the_reply(cache_on):
    tracing.set_step("narrate")
    inner = Inner()
    provider = GuardedProvider(inner)
    ask(provider, "Run one")
    ask(provider, "Run two")
    with unscoped(), get_session() as session:
        session.add(OrganizationRow(id="acme", slug="acme", name="Acme"))
        session.commit()
    with organization("acme"):
        ask(provider, "Run one")
    assert inner.calls == 3


def test_expired_replies_and_the_off_switch_ask_again(cache_on):
    tracing.set_step("narrate")
    inner = Inner()
    provider = GuardedProvider(inner)
    ask(provider)
    with get_session() as session:
        session.query(AICacheRow).update({AICacheRow.expires_at: datetime(2000, 1, 1)})
        session.commit()
    ask(provider)
    assert inner.calls == 2
    cache_on(perfagent_ai_cache_enabled=False)
    ask(provider)
    assert inner.calls == 3


def test_a_stored_reply_that_no_longer_fits_the_schema_is_ignored(cache_on):
    tracing.set_step("narrate")
    inner = Inner()
    provider = GuardedProvider(inner)
    ask(provider)
    with get_session() as session:
        session.query(AICacheRow).update({AICacheRow.reply_json: json.dumps({"other": 1})})
        session.commit()
    ask(provider)
    assert inner.calls == 2


def test_cached_replies_are_served_even_when_the_budget_is_used_up(cache_on, monkeypatch):
    tracing.set_step("narrate")
    inner = Inner()
    provider = GuardedProvider(inner)
    ask(provider)
    monkeypatch.setattr(ai_budget, "budget_problem", lambda org_id=None: "Budget used up.")
    assert ask(provider).startswith("answer 1")
    with pytest.raises(ai_budget.AIBudgetReached):
        ask(provider, "Something new")


def test_spend_shows_what_the_cache_saved(cache_on):
    tracing.set_step("narrate")
    provider = GuardedProvider(Inner())
    ask(provider)
    ask(provider)
    ask(provider)
    body = TestClient(app).get("/api/ai-costs").json()
    assert body["cost_usd"] == 2.5 and body["cached_calls"] == 2 and body["saved_usd"] == 5.0
    assert body["unpriced_calls"] == 0 and body["calls"] == 3


def test_admins_see_and_clear_the_cache(cache_on):
    tracing.set_step("narrate")
    provider = GuardedProvider(Inner())
    ask(provider)
    ask(provider)
    client = TestClient(app)
    cache = client.get("/api/ai-settings").json()["cache"]
    assert cache["enabled"] is True and cache["ttl_seconds"] == 86_400
    assert cache["entries"] >= 1 and "narrate" in cache["steps"] and "plan" not in cache["steps"]
    assert client.delete("/api/ai-cache").json() == {"removed": 1}
    with get_session() as session:
        assert session.query(AICacheRow).count() == 0


# ---- provider prompt caching --------------------------------------------------------------


class Completions:
    def __init__(self):
        self.sent = None

    def create(self, **kwargs):
        self.sent = kwargs
        return kwargs["response_model"](text="ok")


def test_anthropic_system_prompts_are_marked_for_the_prompt_cache():
    completions = Completions()
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    ModelAdapter("anthropic", "claude-x", client, prompt_cache=True).structured(
        response_model=Reply, system="S", user="U"
    )
    assert completions.sent["messages"][0]["content"] == [
        {"type": "text", "text": "S", "cache_control": {"type": "ephemeral"}}
    ]
    ModelAdapter("openai", "gpt-4o", client).structured(response_model=Reply, system="S", user="U")
    assert completions.sent["messages"][0]["content"] == "S"


def test_prompt_caching_is_on_for_anthropic_only():
    from perfagent.providers.factory import make_adapter

    settings = Settings(_env_file=None, anthropic_api_key="k", openai_api_key="k")
    assert make_adapter("anthropic:claude-x", settings).prompt_cache is True
    assert make_adapter("openai:gpt-4o", settings).prompt_cache is False
    off = Settings(_env_file=None, anthropic_api_key="k", perfagent_ai_prompt_caching=False)
    assert make_adapter("anthropic:claude-x", off).prompt_cache is False


def test_prompt_cache_tokens_are_counted_and_priced():
    usage = SimpleNamespace(
        input_tokens=1000, output_tokens=100, cache_creation_input_tokens=4000, cache_read_input_tokens=0
    )
    first = extract_usage(SimpleNamespace(usage=usage), "claude-sonnet-4-5")
    first.provider = "anthropic"
    assert first.cache_write_tokens == 4000 and first.total_tokens == 5100
    later = extract_usage(
        SimpleNamespace(usage=SimpleNamespace(input_tokens=1000, output_tokens=100, cache_read_input_tokens=4000)),
        "claude-sonnet-4-5",
    )
    # Writes cost 1.25 times the input price and reads 0.1 times.
    assert first.cost_usd() == pytest.approx((1000 + 5000) / 1e6 * 3 + 100 / 1e6 * 15)
    assert later.cost_usd() == pytest.approx((1000 + 400) / 1e6 * 3 + 100 / 1e6 * 15)
    assert ai_prices.cost_usd(0, 0, "mystery", cache_read_tokens=5) is None


def test_reply_cache_rows_expire_on_the_next_store(cache_on):
    tracing.set_step("narrate")
    provider = GuardedProvider(Inner())
    ask(provider, "old")
    with get_session() as session:
        session.query(AICacheRow).update({AICacheRow.expires_at: datetime.now() - timedelta(days=2)})
        session.commit()
    ask(provider, "new")
    with get_session() as session:
        assert session.query(AICacheRow).count() == 1
