"""Verify AI fix, step 3: script edits for edited or imported scripts, and smoke-run failures."""

from __future__ import annotations

import json

import pytest

from perfagent.planner.script_fix import (
    AiScriptEdit,
    AiScriptFix,
    ScriptFixError,
    apply_edits,
    propose_script_fix,
    script_weakening,
)
from perfagent.planner.verify_diagnosis import AiVerifyDiagnosis, build_prompt, journey_from_run
from tests.test_verify_ai_fix import TEST_FIX, failed_journey, generated, plan  # noqa: F401 - fixture

SCRIPT = """import http from 'k6/http';
import { check } from 'k6';
export const options = { thresholds: { http_req_failed: ['rate<0.01'] } };
export default function () {
  const res = http.post('http://shop.test/carts/items', JSON.stringify({ qty: 1 }));
  check(res, { 'Add to cart status ok': (r) => r.status === 200 });
}
"""

ADD_PRODUCT = AiScriptEdit(
    old_text="JSON.stringify({ qty: 1 })", new_text="JSON.stringify({ qty: 1, product_id: 'p-1' })"
)


class ScriptAI:
    name = "fake"

    def __init__(self, diagnosis: dict, edits: list[AiScriptEdit]):
        self.diagnosis, self.edits, self.calls, self.prompts = diagnosis, edits, [], []

    def structured(self, *, response_model, system, user):
        self.calls.append(response_model.__name__)
        self.prompts.append(user)
        if response_model is AiVerifyDiagnosis:
            return AiVerifyDiagnosis(**self.diagnosis)
        assert response_model is AiScriptFix, "an edited script is never changed through the plan"
        return AiScriptFix(edits=self.edits, summary="Sends product_id.")


def test_edits_apply_only_when_their_text_is_there_exactly_once():
    assert "product_id: 'p-1'" in apply_edits(SCRIPT, [ADD_PRODUCT])
    with pytest.raises(ScriptFixError, match="not in the script"):
        apply_edits(SCRIPT, [AiScriptEdit(old_text="nowhere", new_text="x")])
    with pytest.raises(ScriptFixError, match="appears 2 times"):
        apply_edits(SCRIPT, [AiScriptEdit(old_text="from 'k6", new_text="x")])


def test_a_script_change_that_drops_checks_or_accepts_errors_weakens_the_test():
    assert script_weakening(SCRIPT, apply_edits(SCRIPT, [ADD_PRODUCT])) == []
    no_check = SCRIPT.replace("  check(res, { 'Add to cart status ok': (r) => r.status === 200 });\n", "")
    assert "It removes a check." in script_weakening(SCRIPT, no_check)
    accepts = SCRIPT.replace("r.status === 200", "r.status === 422")
    assert "It accepts an error status (422)." in script_weakening(SCRIPT, accepts)
    looser = SCRIPT.replace("rate<0.01", "rate<0.5")
    assert "It changes the pass thresholds." in script_weakening(SCRIPT, looser)
    insecure = SCRIPT.replace("thresholds:", "insecureSkipTLSVerify: true, thresholds:")
    assert "It turns off certificate checks." in script_weakening(SCRIPT, insecure)
    fewer = SCRIPT.replace("  const res = http.post", "  const res = null && http_post")
    assert "It removes a request." in script_weakening(SCRIPT, fewer)


def test_no_edits_or_a_long_script_gives_a_plain_reason():
    with pytest.raises(ScriptFixError, match="Sends product_id"):
        propose_script_fix(SCRIPT, TEST_FIX, [], ScriptAI(TEST_FIX, []))
    with pytest.raises(ScriptFixError, match="too long"):
        propose_script_fix("x" * 70_000, TEST_FIX, [], ScriptAI(TEST_FIX, [ADD_PRODUCT]))


def _edited(client, script_id):
    response = client.post(f"/api/scripts/{script_id}/edit", json={"content": SCRIPT})
    assert response.status_code == 200, response.text
    return response.json()["script_id"]


def test_an_edited_script_gets_a_script_change_and_nothing_is_saved(generated, monkeypatch):  # noqa: F811
    from perfagent.api import assist_routes
    from perfagent.db import ScriptRow, get_session

    client, script_id = generated
    edited_id = _edited(client, script_id)
    with get_session() as s:
        before = s.query(ScriptRow).count()
    ai = ScriptAI(TEST_FIX, [ADD_PRODUCT])
    monkeypatch.setattr(assist_routes, "_optional_provider", lambda: ai)
    body = client.post(f"/api/scripts/{edited_id}/diagnose", json={"journey": failed_journey()}).json()
    assert body["proposal"] is None and body["from_plan"] is False
    assert "product_id: 'p-1'" in body["script_proposal"]["content"]
    assert body["weakens"] == [] and body["note"] == ""
    assert "product_id: Field required" in ai.prompts[1] and SCRIPT in ai.prompts[1]
    with get_session() as s:
        assert s.query(ScriptRow).count() == before


def test_an_edit_that_does_not_match_the_script_becomes_a_note(generated, monkeypatch):  # noqa: F811
    from perfagent.api import assist_routes

    client, script_id = generated
    edited_id = _edited(client, script_id)
    monkeypatch.setattr(
        assist_routes, "_optional_provider", lambda: ScriptAI(TEST_FIX, [AiScriptEdit(old_text="gone", new_text="x")])
    )
    body = client.post(f"/api/scripts/{edited_id}/diagnose", json={"journey": failed_journey()}).json()
    assert body["script_proposal"] is None and "could not be applied" in body["note"]


SMOKE_REPORT = {
    "status": "finished",
    "snapshot": {
        "requests": 20,
        "error_rate": 0.5,
        "per_endpoint": [
            {"name": "Products", "requests": 10, "failed": 0, "checks_failed": 0, "status_codes": {"200": 10}},
            {"name": "Add to cart", "requests": 10, "failed": 10, "checks_failed": 10, "status_codes": {"422": 10}},
        ],
        "checks": [{"name": "Add to cart status ok", "passed": 0, "failed": 10}],
    },
    "verdict": {"checks": [{"metric": "error_rate", "op": "<", "target": 0.01, "actual": 0.5, "passed": False}]},
}


def test_a_smoke_run_becomes_a_journey_with_counts_and_failed_rules():
    journey = journey_from_run(SMOKE_REPORT)
    assert journey["ok"] is False
    failed = [r for r in journey["requests"] if not r["ok"]]
    assert failed == [
        {
            "name": "Add to cart",
            "ok": False,
            "status": 422,
            "error": "10 of 10 requests failed, 10 checks failed; status codes {'422': 10}",
        }
    ]
    assert journey["run"]["failed_rules"] == ["error_rate < 0.01 (measured 0.5)"]
    prompt = build_prompt(plan(), journey)
    assert '"kind": "smoke run"' in prompt and '"status": 422' in prompt
    passed = json.loads(json.dumps(SMOKE_REPORT))
    passed["snapshot"]["per_endpoint"][1].update(failed=0, checks_failed=0, status_codes={"200": 10})
    passed["snapshot"]["checks"][0]["failed"] = 0
    passed["verdict"]["checks"][0]["passed"] = True
    assert journey_from_run(passed)["ok"] is True


def _save_run(result_id: str, plan_id: str, report: dict):
    from perfagent.db import RunResultRow, get_session

    with get_session() as s:
        s.add(RunResultRow(id=result_id, plan_id=plan_id, report_json=json.dumps({**report, "plan_id": plan_id})))
        s.commit()


def test_a_failed_smoke_run_is_diagnosed_for_its_own_test_only(generated, monkeypatch):  # noqa: F811
    from perfagent.api import assist_routes

    client, script_id = generated
    ai = ScriptAI({**TEST_FIX, "kind": "app", "instruction": ""}, [])
    monkeypatch.setattr(assist_routes, "_optional_provider", lambda: ai)
    _save_run("smoke-failed", "plan-verify-fix", SMOKE_REPORT)
    body = client.post(f"/api/scripts/{script_id}/diagnose-run", json={"result_id": "smoke-failed"})
    assert body.status_code == 200, body.text
    assert body.json()["diagnosis"]["kind"] == "app" and body.json()["result_id"] == "smoke-failed"
    assert '"kind": "smoke run"' in ai.prompts[0]

    _save_run("smoke-other", "some-other-plan", SMOKE_REPORT)
    other = client.post(f"/api/scripts/{script_id}/diagnose-run", json={"result_id": "smoke-other"})
    assert other.status_code == 409
    assert client.post(f"/api/scripts/{script_id}/diagnose-run", json={"result_id": "missing"}).status_code == 404
