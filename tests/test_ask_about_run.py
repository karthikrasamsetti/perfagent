"""FEAT-1: plain questions about one run, answered from its report (and checked when AI writes them)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from perfagent.analyzer.ask import RunAnswer, answer_question, evidence_pack, topics_for
from tests.test_projects import project
from tests.test_result_onboarding import upload
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture

SAMPLE = Path(__file__).parents[1] / "src/perfagent/sample_project/runs/1.5.json"


@pytest.fixture
def report():
    return json.loads(SAMPLE.read_text())["report"]


@pytest.fixture
def failing(report):
    bad = copy.deepcopy(report)
    bad["verdict"]["overall_passed"] = False
    bad["verdict"]["checks"][0].update(passed=False, metric="p95_ms", op="<", target=40.0, actual=48.97)
    bad["snapshot"].update(error_rate=0.05, failed=16)
    bad["snapshot"]["per_endpoint"][0].update(failed=16, status_codes={"201": 44, "503": 16})
    return bad


class FakeAI:
    def __init__(self, text):
        self.text, self.sent = text, ""

    def structured(self, *, response_model, system, user):
        assert response_model is RunAnswer
        self.sent = user
        return RunAnswer(answer=self.text)


def test_questions_map_to_topics():
    assert topics_for("Did it pass?") == ["verdict"]
    assert topics_for("what was slow") == ["speed"]
    assert "errors" in topics_for("which requests failed with 503?")
    assert topics_for("is it worse than the previous run") == ["compare"]
    assert topics_for("hello") == ["summary"]


def test_rules_answers_quote_the_report(report, failing):
    assert answer_question(report, "Did it pass?")["answer"] == "It passed: all 4 pass rules held."
    slow = answer_question(report, "What was slow?")["answer"]
    assert "p95 was 48.97 ms" in slow and "place order 50.98 ms" in slow
    errors = answer_question(failing, "Which requests failed?")
    assert "5.00%" in errors["answer"] and "16 of 320" in errors["answer"]
    assert "add item: 16 failed (HTTP 503 × 16)" in errors["answer"]
    verdict = answer_question(failing, "why did it fail?")["answer"]
    assert "failed 1 of 4 pass rules: p95_ms < 40 (measured 48.97)" in verdict
    assert answer_question(report, "compare with the previous run")["answer"].startswith("No regression")
    assert answer_question(report, "Tell me")["source"] == "rules"


def test_an_empty_question_is_refused(report):
    with pytest.raises(ValueError, match="Type a question"):
        answer_question(report, "   ")


def test_a_grounded_ai_answer_is_kept_and_sees_no_urls(report):
    ai = FakeAI("The run passed. p95 was 48.97 ms and place order was slowest at 50.98 ms; no request failed.")
    result = answer_question(report, "How did it go?", ai)
    assert result["source"] == "ai" and result["answer"].startswith("The run passed")
    assert "http://" not in ai.sent and "127.0.0.1" not in ai.sent
    assert '"overall_passed": true' in ai.sent


def test_an_ai_answer_with_invented_numbers_or_a_wrong_verdict_is_withheld(report):
    invented = answer_question(report, "How slow?", FakeAI("p95 reached 912 ms under 4000 users."))
    assert invented["source"] == "rules" and "912" in invented["withheld_numbers"]
    assert "not in this run" in invented["note"]
    wrong = answer_question(report, "Did it pass?", FakeAI("The test failed."))
    assert wrong["source"] == "rules" and wrong["answer"].startswith("It passed")


def test_a_broken_provider_falls_back_to_the_report(report):
    class Broken:
        def structured(self, **_):
            raise RuntimeError("down")

    result = answer_question(report, "what was slow", Broken())
    assert result["source"] == "rules" and "unavailable" in result["note"]


def test_evidence_pack_is_bounded(report):
    pack = evidence_pack(report)
    assert set(pack) == {"verdict", "measured", "requests", "previous_run", "findings", "status"}
    assert len(pack["requests"]) <= 20
    assert "127.0.0.1" not in json.dumps(pack) and "http" not in json.dumps(pack)


def test_ask_route_answers_from_a_saved_run(setup, monkeypatch):
    client, _, _, _, _ = setup
    monkeypatch.setattr("perfagent.api.assist_routes._optional_provider", lambda: None)
    project_id = project(client, "Commerce")["project_id"]
    run_id = upload(client, project_id).json()["run_id"]
    response = client.post(f"/api/runs/{run_id}/ask", json={"question": "Did it pass?"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "rules" and body["answer"].startswith("It passed")
    assert client.post(f"/api/runs/{run_id}/ask", json={"question": ""}).status_code == 422
    assert client.post("/api/runs/missing/ask", json={"question": "why"}).status_code == 404
