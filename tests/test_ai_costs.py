"""AI prices, spend per run, test, project and month, and the monthly AI budget (batch 3b)."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from perfagent import ai_budget, ai_prices, tracing
from perfagent.api.app import app
from perfagent.db import PlanRow, RunResultRow, get_session
from perfagent.db.models import OrganizationRow, ProjectRow, TraceRow
from perfagent.guardrails import GuardedProvider
from perfagent.tenancy import unscoped
from perfagent.usage import Usage


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PERFAGENT_HOME", str(tmp_path))
    from perfagent.config import get_settings

    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def _cap(dollars: int | None) -> None:
    with unscoped(), get_session() as session:
        org = session.get(OrganizationRow, "local")
        if org is None:
            org = OrganizationRow(id="local", slug="local", name="Local")
            session.add(org)
        org.limits_json = json.dumps({} if dollars is None else {"max_ai_cost_usd_per_month": dollars})
        session.commit()


def _trace(cost: float | None, **values) -> None:
    with get_session() as session:
        session.add(TraceRow(step=values.pop("step", "plan"), model="gpt-4o", cost_usd=cost, **values))
        session.commit()


# ---- prices ------------------------------------------------------------------------


def test_the_longest_name_wins_and_unknown_models_have_no_price():
    assert ai_prices.price_for("gpt-4o-mini-2024-07-18") == (0.15, 0.60)
    assert ai_prices.price_for("gpt-4o-2024-11-20") == (2.50, 10.00)
    assert ai_prices.price_for("openai/gpt-4o-mini", "openrouter") == (0.15, 0.60)
    assert ai_prices.price_for("llama3.1:8b", "ollama") == (0.0, 0.0)
    assert ai_prices.price_for("mystery-model", "openrouter") is None
    assert ai_prices.cost_usd(1_000_000, 1_000_000, "mystery-model") is None
    assert ai_prices.cost_usd(1_000_000, 1_000_000, "gpt-4o") == pytest.approx(12.5)


def test_saved_prices_override_and_add_models(home):
    ai_prices.save_prices({"gpt-4o": [1, 2], "openrouter:my/model": [3, 4]})
    assert ai_prices.price_for("gpt-4o") == (1.0, 2.0)
    assert ai_prices.price_for("my/model", "openrouter") == (3.0, 4.0)
    assert json.loads((home / "ai-prices.json").read_text())["prices"]["gpt-4o"] == [1.0, 2.0]
    # An unreadable file falls back to list prices instead of failing AI calls.
    (home / "ai-prices.json").write_text("{not json")
    assert ai_prices.price_for("gpt-4o") == (2.50, 10.00)


@pytest.mark.parametrize(
    "prices",
    [{"gpt-4o": [1]}, {"gpt-4o": ["a", 1]}, {"gpt-4o": [-1, 1]}, {"bad name!": [1, 1]}, {"x": [1, 99_999]}],
)
def test_unusable_prices_are_refused(prices):
    with pytest.raises(ai_prices.PriceError):
        ai_prices.validate(prices)


def test_price_screen_lists_and_saves_in_local_workspaces(home):
    client = TestClient(app)
    listed = client.get("/api/ai-prices").json()
    assert (
        listed["editable"] is True
        and {"model": "gpt-4o", "input": 2.5, "output": 10.0, "source": "default"} in listed["prices"]
    )
    saved = client.put("/api/ai-prices", json={"prices": {"my-model": [1, 2]}}).json()
    assert {"model": "my-model", "input": 1.0, "output": 2.0, "source": "saved"} in saved["prices"]
    assert client.put("/api/ai-prices", json={"prices": {"my-model": [1]}}).status_code == 422


# ---- traces --------------------------------------------------------------------------


class Reply(BaseModel):
    text: str


class Inner:
    name = "router"
    provider = "openai"
    model = "gpt-4o-mini"

    def __init__(self):
        self.last_usage = Usage(prompt_tokens=1_000_000, completion_tokens=0, model="gpt-4o-mini", provider="openai")
        self.calls = 0

    def structured(self, *, response_model, system, user):
        self.calls += 1
        return response_model(text="ok")


def test_each_call_is_traced_with_its_provider_and_cost(monkeypatch):
    found = []
    monkeypatch.setattr(tracing, "record", lambda **row: found.append(row))
    GuardedProvider(Inner()).structured(response_model=Reply, system="s", user="u")
    assert found[0]["provider"] == "openai" and found[0]["cost_usd"] == pytest.approx(0.15)


def test_unknown_prices_are_traced_as_unknown(monkeypatch):
    found = []
    monkeypatch.setattr(tracing, "record", lambda **row: found.append(row))
    inner = Inner()
    inner.last_usage = Usage(prompt_tokens=10, completion_tokens=10, model="mystery", provider="openrouter")
    GuardedProvider(inner).structured(response_model=Reply, system="s", user="u")
    assert found[0]["cost_usd"] is None


def test_calls_are_tied_to_the_run_or_test_they_serve():
    assert tracing.subject_from_path("/api/runs/r1/ask") == {"run_id": "r1"}
    assert tracing.subject_from_path("/api/plan/p1/refine") == {"plan_id": "p1"}
    assert tracing.subject_from_path("/api/plans/p1/workloads") == {"plan_id": "p1"}
    assert tracing.subject_from_path("/api/projects/x/describe/read") == {"project_id": "x"}
    assert tracing.subject_from_path("/api/plan") == {}
    assert tracing.subject_from_path("/api/plan-review") == {}

    tracing.set_subject(project_id="proj")
    tracing.record(step="plan", model="gpt-4o", prompt_tokens=1, completion_tokens=1, latency_ms=1, cost_usd=0.5)
    tracing.attribute(plan_id="plan-9", project_id="other")
    with get_session() as session:
        row = session.query(TraceRow).one()
    assert (row.project_id, row.plan_id, row.job, row.cost_usd) == ("proj", "plan-9", "planning", 0.5)
    tracing.set_subject()


# ---- spend -----------------------------------------------------------------------------


def test_spend_is_shown_per_job_model_project_and_run():
    with get_session() as session:
        session.add(ProjectRow(id="proj1", name="Shop"))
        session.add(
            PlanRow(
                id="plan1", project_id="proj1", target_base_url="http://x", load_model_json='{"test_name": "Checkout"}'
            )
        )
        session.add(RunResultRow(id="run1", plan_id="plan1"))
        session.commit()
    _trace(0.25, step="plan", plan_id="plan1")
    _trace(0.50, step="narrate", run_id="run1")
    _trace(None, step="chat")
    _trace(9.0, step="plan", status="error")  # failed calls are not spend
    body = TestClient(app).get("/api/ai-costs").json()
    assert body["cost_usd"] == 0.75 and body["calls"] == 3 and body["unpriced_calls"] == 1
    assert {row["job"]: row["cost_usd"] for row in body["by_job"]} == {
        "reports": 0.5,
        "planning": 0.25,
        "describe": 0.0,
    }
    projects = {row["name"]: row["cost_usd"] for row in body["by_project"]}
    assert projects == {"Shop": 0.75, "Not tied to a project": 0.0}
    assert body["top_runs"] == [{"run_id": "run1", "test": "Checkout", "calls": 1, "cost_usd": 0.5}]
    assert body["months"][0] == {"month": f"{datetime.now(timezone.utc):%Y-%m}", "cost_usd": 0.75, "calls": 3}
    assert len(body["months"]) == 6
    assert TestClient(app).get("/api/ai-costs?month=2026-13").status_code == 422


# ---- budget ----------------------------------------------------------------------------


def test_no_cap_means_no_budget_problem():
    _trace(500.0)
    assert ai_budget.budget_problem("local") is None


def test_a_reached_cap_stops_ai_calls_and_says_so(monkeypatch):
    _cap(1)
    _trace(0.6)
    assert ai_budget.budget_problem("local") is None
    _trace(0.6)
    problem = ai_budget.budget_problem("local")
    assert problem.startswith("This month's AI budget of $1 is used up ($1.20 spent).")
    assert "starts again on 1 " in problem

    inner = Inner()
    monkeypatch.setattr(tracing, "record", lambda **row: None)
    with pytest.raises(ai_budget.AIBudgetReached):
        GuardedProvider(inner).structured(response_model=Reply, system="s", user="u")
    assert inner.calls == 0  # nothing was sent

    refused = TestClient(app).post("/api/plan", json={})
    assert refused.status_code == 403 and refused.json()["detail"] == problem
    # Other requests still work.
    assert TestClient(app).get("/api/ai-costs").json()["cap_usd"] == 1


def test_the_cap_is_an_organization_limit():
    client = TestClient(app)
    assert client.put("/api/organization/limits", json={"max_ai_cost_usd_per_month": 25}).status_code == 200
    usage = client.get("/api/organization/usage").json()
    assert usage["limits"]["max_ai_cost_usd_per_month"] == 25
    assert usage["limit_labels"]["max_ai_cost_usd_per_month"] == "AI spend per month (US dollars)"


def test_next_month_rolls_over_the_year():
    assert ai_budget.next_month_start(datetime(2026, 12, 15)) == datetime(2027, 1, 1)
    assert ai_budget.next_month_start(datetime(2026, 3, 1)) == datetime(2026, 4, 1)
