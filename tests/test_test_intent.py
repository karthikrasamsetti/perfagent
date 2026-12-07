"""Describe's "What do you need to prove?" intent: stored on the plan, frozen with runs,
and its requirement templates link to something the plan can measure."""

import json
import re
from pathlib import Path

import pytest

from perfagent.contracts.load_model import LoadModel, LoadProfile, Scenario, Stage, Step
from perfagent.planner.criteria import link_success_criteria
from perfagent.planner.intents import INTENT_TEMPLATES
from tests.test_api import _plan_body, client  # noqa: F401  (isolated SQLite API client fixture)

INTENTS = ["release", "peak", "breaking_point", "spike", "endurance", "rate_limit", "smoke"]
TS_FILE = Path(__file__).resolve().parents[1] / "frontend" / "src" / "workspace" / "testIntents.ts"


def test_every_intent_has_templates():
    assert sorted(INTENT_TEMPLATES) == sorted(INTENTS)
    assert all(2 <= len(lines) <= 4 and all(line.strip() for line in lines) for lines in INTENT_TEMPLATES.values())


def test_frontend_templates_match_backend_copy():
    text = TS_FILE.read_text()
    block = re.search(r"INTENT_TEMPLATES:BEGIN.*?\n.*?=\s*(\{.*?\n\})\s*\n// INTENT_TEMPLATES:END", text, re.S)
    assert block, "INTENT_TEMPLATES block not found in testIntents.ts"
    assert json.loads(block.group(1)) == INTENT_TEMPLATES


@pytest.mark.parametrize("intent", INTENTS)
def test_each_intent_template_links_to_a_requirement(intent):
    model = LoadModel(
        target_base_url="https://example.test",
        scenarios=[Scenario(name="journey", steps=[Step(name="home", path="/")])],
        load_profile=LoadProfile(stages=[Stage(duration_seconds=60, target_users=10)], target_request_rate=100),
    )
    lines = [line.replace("{rate}", "100") for line in INTENT_TEMPLATES[intent]]
    link_success_criteria(model, lines)
    assert any(item.links for item in model.success_criteria), [c.model_dump() for c in model.success_criteria]
    if intent == "peak":
        assert model.success_criteria[0].links == ["traffic"]


def test_draft_stores_intent_on_plan_and_frozen_run_metadata(client):  # noqa: F811
    body = {
        **_plan_body(),
        "test_intent": "breaking_point",
        "profile_type": "stress",
        "success_criteria": INTENT_TEMPLATES["breaking_point"],
    }
    drafted = client.post("/api/plan", json=body)
    assert drafted.status_code == 200, drafted.text
    assert drafted.json()["load_model"]["test_intent"] == "breaking_point"
    plan_id = drafted.json()["plan_id"]
    assert client.get(f"/api/plans/{plan_id}").json()["load_model"]["test_intent"] == "breaking_point"

    generated = client.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6"})
    assert generated.status_code == 200, generated.text
    from sqlalchemy.orm import Session

    from perfagent.db.models import ScriptSnapshotRow, get_engine

    with Session(get_engine()) as s:
        metadata = json.loads(s.get(ScriptSnapshotRow, generated.json()["script_id"]).metadata_json)
    assert metadata["test_intent"] == "breaking_point"
    assert [item["text"] for item in metadata["success_criteria"]] == INTENT_TEMPLATES["breaking_point"]


def test_draft_without_intent_keeps_it_unset(client):  # noqa: F811
    drafted = client.post("/api/plan", json=_plan_body())
    assert drafted.status_code == 200, drafted.text
    assert drafted.json()["load_model"].get("test_intent") is None


def test_unknown_intent_is_rejected(client):  # noqa: F811
    assert client.post("/api/plan", json={**_plan_body(), "test_intent": "vibes"}).status_code == 422
