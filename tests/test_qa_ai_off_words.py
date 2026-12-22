"""QA 2026-12-22 B-15: with AI off, people read what to do next, not a settings variable name."""

from __future__ import annotations

import importlib

import pytest

from perfagent.chat.service import ChatService, ProviderUnavailable
from perfagent.providers.factory import AIConfigError


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from sqlalchemy import create_engine

    from perfagent.db import models as dbmodels

    dbmodels._engine = None
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    dbmodels.Base.metadata.create_all(engine)
    monkeypatch.setattr(dbmodels, "get_engine", lambda *_a, **_k: engine)
    from perfagent.api import app as appmod

    importlib.reload(appmod)

    def no_ai(*_a, **_k):
        raise AIConfigError("OPENAI_API_KEY is not set; the openai provider needs it (see .env).")

    monkeypatch.setattr(appmod, "build_provider", no_ai)
    from fastapi.testclient import TestClient

    return TestClient(appmod.app)


def test_suggest_checks_without_ai_says_what_to_do(client):
    reply = client.post(
        "/api/suggest-checks",
        json={"method": "GET", "path": "/products", "sample_response": '{"items": []}'},
    )
    assert reply.status_code == 400
    detail = reply.json()["detail"]
    assert "OPENAI_API_KEY" not in detail and ".env" not in detail
    assert detail.startswith("AI is not set up")


def test_conversation_without_ai_says_what_to_do(tmp_path, monkeypatch):
    from perfagent.config import get_settings

    def no_ai():
        raise AIConfigError("OPENAI_API_KEY is not set; the openai provider needs it (see .env).")

    svc = ChatService(no_ai, settings=get_settings())
    with pytest.raises(ProviderUnavailable) as raised:
        svc._require_provider()
    assert "OPENAI_API_KEY" not in str(raised.value)
    assert "Quick start" in str(raised.value)
