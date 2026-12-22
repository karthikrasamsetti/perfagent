"""Per-person request rate limits (security plan, batch 2)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from perfagent import config
from perfagent.api import rate_limits
from perfagent.api.access import Principal
from perfagent.api.app import app
from perfagent.api.rate_limits import RateLimiter, configured_limits, describe_limits, kinds_for


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def limits(monkeypatch):
    """Turn limits on with the given overrides for one test."""

    def apply(enabled: bool = True, **overrides: int):
        settings = config.get_settings().model_copy(
            update={"perfagent_rate_limits_enabled": enabled, "perfagent_rate_limits": overrides}
        )
        monkeypatch.setattr(rate_limits, "get_settings", lambda: settings)

    rate_limits.limiter.reset()
    yield apply
    rate_limits.limiter.reset()


# ---- which requests count --------------------------------------------------------


def test_reads_and_pages_are_never_limited():
    assert kinds_for("GET", "/api/plans") == []
    assert kinds_for("HEAD", "/api/plan") == []
    assert kinds_for("POST", "/sign-in") == []


def test_each_change_counts_against_its_kind_and_write():
    assert kinds_for("POST", "/api/plan") == ["ai", "write"]
    assert kinds_for("POST", "/api/plan/") == ["ai", "write"]
    assert kinds_for("POST", "/api/projects/p1/describe/read") == ["ai", "fetch", "write"]
    assert kinds_for("POST", "/api/scripts/s1/run") == ["run", "write"]
    assert kinds_for("POST", "/api/invitations/accept") == ["invitation", "write"]
    assert kinds_for("PUT", "/api/projects/p1") == ["write"]
    assert kinds_for("POST", "/api/plans/x/y") == ["write"]


def test_the_syntax_check_is_not_a_run_start():
    """QA C-2: opening Verify checks the syntax (no traffic) and used up the runs-started limit."""
    assert kinds_for("POST", "/api/scripts/s1/validate") == ["write"]


def test_every_limited_route_exists():
    import re

    spec = app.openapi()["paths"]
    writes = {re.sub(r"\{[^}]+\}", "{id}", path) for path, ops in spec.items() if set(ops) - {"get", "head"}}
    listed = {path for paths in rate_limits._ROUTES.values() for path in paths}
    assert listed <= writes, sorted(listed - writes)


# ---- settings ----------------------------------------------------------------------


def test_defaults_overrides_and_off(limits):
    limits(ai=5, run=0, upload=-3, unknown=9)
    found = configured_limits()
    assert found["ai"] == 5 and found["run"] == 0 and found["upload"] == 0
    assert "unknown" not in found and found["fetch"] == rate_limits.DEFAULT_LIMITS["fetch"]
    shown = {item["kind"]: item for item in describe_limits()}
    assert "run" not in shown and shown["ai"] == {"kind": "ai", "label": "AI requests", "per_minute": 5}

    limits(enabled=False)
    assert set(configured_limits().values()) == {0}
    assert describe_limits() == []


# ---- the limiter -------------------------------------------------------------------


def test_bucket_allows_a_burst_then_refills_smoothly():
    clock = Clock()
    limiter = RateLimiter(clock)
    check = [("ai", "me", 3)]
    assert [limiter.take(check) for _ in range(3)] == [None, None, None]
    kind, wait = limiter.take(check)
    assert kind == "ai" and wait == pytest.approx(20)
    clock.now += 20
    assert limiter.take(check) is None
    assert limiter.take(check)[0] == "ai"


def test_a_refused_request_counts_against_nothing():
    limiter = RateLimiter(Clock())
    assert limiter.take([("ai", "me", 1), ("write", "me", 2)]) is None
    assert limiter.take([("ai", "me", 1), ("write", "me", 2)])[0] == "ai"
    # The refused AI call did not use up the second write.
    assert limiter.take([("write", "me", 2)]) is None
    assert limiter.take([("write", "me", 2)])[0] == "write"


def test_people_and_organizations_are_counted_apart():
    def scope(subject, org, path="/api/plan"):
        return {"path": path, "state": {"principal": Principal(subject), "organization": {"org_id": org}}}

    ids = {
        rate_limits._identity(scope("ann", "o1"), "ai"),
        rate_limits._identity(scope("bob", "o1"), "ai"),
        rate_limits._identity(scope("ann", "o2"), "ai"),
    }
    assert len(ids) == 3
    assert rate_limits._identity({"path": "/api/plan"}, "ai") == "local"


def test_publisher_calls_are_counted_per_publisher_and_caller():
    def scope(publisher, client):
        return {"path": f"/api/ci-publishers/{publisher}/results", "client": (client, 5000)}

    a = rate_limits._identity(scope("pub1", "10.0.0.1"), "publisher")
    assert a != rate_limits._identity(scope("pub2", "10.0.0.1"), "publisher")
    assert a != rate_limits._identity(scope("pub1", "10.0.0.2"), "publisher")


# ---- over HTTP ---------------------------------------------------------------------


def test_over_the_limit_answers_429_with_retry_after(limits):
    limits(ai=2)
    client = TestClient(app)
    codes = [client.post("/api/plan", json={}).status_code for _ in range(2)]
    assert 429 not in codes
    refused = client.post("/api/plan", json={})
    assert refused.status_code == 429
    assert refused.headers["Retry-After"] == "30"
    assert refused.json()["detail"] == "Too many AI requests in a minute. Try again in 30 seconds."
    # Other kinds are unaffected.
    assert client.post("/api/preflight", json={}).status_code != 429
    assert client.get("/api/plans").status_code == 200


def test_limits_off_lets_everything_through(limits):
    limits(enabled=False)
    client = TestClient(app)
    assert all(client.post("/api/plan", json={}).status_code != 429 for _ in range(40))


def test_invitation_guessing_is_limited(limits):
    limits(invitation=3)
    client = TestClient(app)
    for _ in range(3):
        assert client.post("/api/invitations/accept", json={"token": "x" * 30}).status_code != 429
    refused = client.post("/api/invitations/accept", json={"token": "x" * 30})
    assert refused.status_code == 429 and "invitation attempts" in refused.json()["detail"]


def test_usage_screen_lists_the_limits(limits):
    limits(ai=12)
    body = TestClient(app).get("/api/organization/usage").json()
    assert {"kind": "ai", "label": "AI requests", "per_minute": 12} in body["rate_limits"]
