"""AI-6: evaluation scores over time, AI cost per test and failed cases."""

from __future__ import annotations

import json

from perfagent.db import get_session
from perfagent.db.models import AuditRow
from perfagent.evaluation import history
from perfagent.evaluation import run as eval_run
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture


def test_save_and_load_keep_score_and_failed_checks(tmp_path):
    path = tmp_path / "evaluations.jsonl"
    result = {
        "score": 0.5,
        "cases": [
            {
                "id": "a",
                "checks": [{"name": "grounded", "passed": False, "detail": "912"}, {"name": "p95", "passed": True}],
            },
            {"id": "b", "error": "RuntimeError: down", "checks": []},
        ],
    }
    entry = history.save_result("report", "ai", result, path=path)
    assert entry["failed"] == [
        {"case": "a", "check": "grounded", "detail": "912"},
        {"case": "b", "check": "error", "detail": "RuntimeError: down"},
    ]
    path.write_text(path.read_text() + "not json\n" + json.dumps({"set": "x"}) + "\n")
    assert [e["set"] for e in history.load_history(path=path)] == ["report"]


def test_command_line_save_writes_to_the_history(tmp_path, monkeypatch, capsys):
    path = tmp_path / "evaluations.jsonl"
    monkeypatch.setattr(history, "history_path", lambda: path)
    assert eval_run.main(["--set", "describe", "--save"]) == 0
    assert "Saved for the AI quality screen" in capsys.readouterr().err
    [entry] = history.load_history(path=path)
    assert entry["set"] == "describe" and entry["planner"] == "rules" and entry["score"] > 0.9


def test_route_reports_scores_history_and_cost(setup, tmp_path, monkeypatch):
    client, _, _, _, _ = setup
    path = tmp_path / "evaluations.jsonl"
    monkeypatch.setattr(history, "history_path", lambda: path)
    history.save_result("plan", "ai", {"score": 0.881, "cases": []}, path=path)
    with get_session() as session:
        session.add(AuditRow(action="plan.drafted", entity="plan", entity_id="plan", tokens=1200, cost_usd=0.012))
        session.add(AuditRow(action="report.narrated", entity="run", entity_id="r", tokens=300, cost_usd=0.003))
        session.add(AuditRow(action="run.started", entity="run", entity_id="r"))
        session.commit()
    response = client.get("/api/ai-quality")
    assert response.status_code == 200, response.text
    body = response.json()
    sets = {item["set"]: item for item in body["sets"]}
    assert set(sets) == {"plan", "describe", "report", "verify"}
    assert sets["plan"]["rules"]["score"] == 1 and sets["plan"]["latest_ai"]["score"] == 0.881
    assert sets["plan"]["history"] == [
        {"at": sets["plan"]["latest_ai"]["at"], "planner": "ai", "model": "", "score": 0.881}
    ]
    cost = body["cost"]
    assert cost["calls"] == 2 and cost["tokens"] == 1500 and cost["cost_usd"] == 0.015
    assert [row["action"] for row in cost["by_step"]] == ["plan.drafted", "report.narrated"]
    assert cost["tests_created"] >= 0
