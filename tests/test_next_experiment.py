"""What to test next: the follow-up experiment a report proposes, and creating it as a draft."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from perfagent.analyzer.next_experiment import apply_to_model, propose
from perfagent.analyzer.report_evidence import report_evidence
from perfagent.contracts import LoadModel, LoadProfile, LoadProfileType, Scenario, Stage, Step
from perfagent.contracts.load_model import ExecutorOptions, RateStage
from perfagent.db import get_session
from perfagent.db.models import PlanRow, ProjectRow, RunResultRow
from tests.test_capacity import execution, stages, timeline

STEPPED = stages((10, 5), (20, 5), (10, 10), (20, 10), (10, 20), (20, 20), unit="req/s")


def _evidence(p95_by_time, intent="breaking_point", status="finished", limited=lambda t: 0.0):
    payload = {
        "status": status,
        "snapshot": {},
        "verdict": {},
        "samples": timeline(
            90, rps=lambda t: 5 if t <= 30 else 10 if t <= 60 else 20, p95=p95_by_time, limited=limited
        ),
        "execution": execution(STEPPED, intent),
    }
    return report_evidence(payload)


def test_a_breaking_point_proposes_finer_steps_between_held_and_broken():
    evidence = _evidence(lambda t: 90 if t <= 60 else 900)
    proposal = evidence["next_experiment"]
    assert proposal["kind"] == "narrow_limit"
    assert proposal["title"] == "Find the exact limit between 10 and 20 req/s"
    assert proposal["loads"] == [12, 15, 18]


def test_every_stage_holding_proposes_finding_the_headroom():
    proposal = _evidence(lambda t: 90)["next_experiment"]
    assert proposal["kind"] == "find_headroom"
    assert proposal["loads"] == [30, 40]


def test_breaking_at_the_first_stage_proposes_lower_loads():
    proposal = _evidence(lambda t: 900)["next_experiment"]
    assert proposal["kind"] == "find_floor" and proposal["loads"] == [1, 2, 4]


def test_lower_loads_never_include_the_load_that_broke():
    """QA C-10: "Find a load that holds below 2 VUs" proposed 1 and 2 VUs."""
    capacity = {
        "stages": [{"index": 1, "kind": "hold", "target_load": 2, "unit": "VUs"}],
        "first_breach": {"index": 1},
    }
    assert propose({"capacity": capacity}, "finished")["loads"] == [1]
    one = {**capacity, "stages": [{**capacity["stages"][0], "target_load": 1}]}
    assert propose({"capacity": one}, "finished") is None


def test_a_request_that_always_fails_asks_for_a_fix_not_less_load():
    """QA C-10: every /search returned 401 at any load, yet it suggested lowering the load."""
    capacity = {
        "stages": [{"index": 1, "kind": "hold", "target_load": 2, "unit": "VUs"}],
        "first_breach": {"index": 1},
    }
    snapshot = {
        "per_endpoint": [
            {"name": "GET /products", "requests": 8, "status_codes": {"200": 8}},
            {"name": "GET /search", "requests": 8, "status_codes": {"401": 8}},
        ]
    }
    proposal = propose({"capacity": capacity}, "finished", snapshot)
    assert proposal["kind"] == "fix_request" and proposal["loads"] == []
    assert proposal["title"] == "Fix GET /search before testing more load"
    assert "HTTP 401" in proposal["why"]
    throttled = {"per_endpoint": [{"name": "GET /search", "requests": 8, "status_codes": {"429": 8}}]}
    assert propose({"capacity": capacity}, "finished", throttled)["kind"] == "find_floor"


def test_a_partial_run_proposes_repeating_it():
    assert propose({}, "stopped")["kind"] == "repeat"
    assert propose({"capacity": None}, "finished") is None


def _model(**profile) -> LoadModel:
    return LoadModel(
        target_base_url="http://127.0.0.1:8000",
        scenarios=[Scenario(name="search", steps=[Step(name="search", method="GET", path="/search")])],
        load_profile=LoadProfile(**profile),
        test_name="Search capacity",
    )


def test_the_follow_up_changes_only_the_load_steps_in_the_same_unit():
    proposal = {"kind": "narrow_limit", "loads": [12, 15, 18]}
    users = apply_to_model(
        _model(type=LoadProfileType.RAMP, stages=[Stage(duration_seconds=30, target_users=5)]), proposal
    )
    assert [(s.duration_seconds, s.target_users) for s in users.load_profile.stages] == [
        (10, 12),
        (30, 12),
        (10, 15),
        (30, 15),
        (10, 18),
        (30, 18),
    ]
    assert users.test_intent == "breaking_point" and users.scenarios[0].name == "search"
    rate = apply_to_model(
        _model(
            stages=[Stage(duration_seconds=30, target_users=5)],
            executor_options=ExecutorOptions(
                executor="ramping-arrival-rate", rate_stages=[RateStage(duration_seconds=30, target_rate=5)]
            ),
        ),
        proposal,
    )
    assert [s.target_rate for s in rate.load_profile.executor_options.rate_stages] == [12, 12, 15, 15, 18, 18]
    assert (
        apply_to_model(_model(stages=[Stage(duration_seconds=30, target_users=5)], target_request_rate=10), proposal)
        is None
    )


def test_creating_the_follow_up_makes_a_new_draft_and_runs_nothing():
    from perfagent.api import app as appmod

    model = _model(type=LoadProfileType.RAMP, stages=[Stage(duration_seconds=30, target_users=5)])
    report = {
        "status": "finished",
        "snapshot": {},
        "verdict": {},
        "execution": execution(STEPPED, "breaking_point"),
        "samples": timeline(
            90, rps=lambda t: 5 if t <= 30 else 10 if t <= 60 else 20, p95=lambda t: 90 if t <= 60 else 900
        ),
    }
    with get_session() as session:
        project = ProjectRow(name="Search")
        session.add(project)
        session.flush()
        plan = PlanRow(
            project_id=project.id, target_base_url="http://127.0.0.1:8000", load_model_json=model.model_dump_json()
        )
        session.add(plan)
        session.flush()
        result = RunResultRow(plan_id=plan.id, verdict="fail", report_json=json.dumps(report))
        session.add(result)
        session.commit()
        ids = (project.id, plan.id, result.id)
    client = TestClient(appmod.app)
    assert (
        client.get(f"/api/runs/{ids[2]}/saved-report").json()["evidence"]["next_experiment"]["kind"] == "narrow_limit"
    )
    created = client.post(f"/api/runs/{ids[2]}/next-experiment")
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["project_id"] == ids[0] and body["plan_id"] != ids[1]
    with get_session() as session:
        follow = session.get(PlanRow, body["plan_id"])
        saved = LoadModel.model_validate_json(follow.load_model_json)
        assert follow.goal == "Find the exact limit between 10 and 20 req/s"
        assert saved.test_name == "Search capacity follow-up"
        assert [s.target_users for s in saved.load_profile.stages] == [12, 12, 15, 15, 18, 18]
        assert session.query(RunResultRow).count() == 1
