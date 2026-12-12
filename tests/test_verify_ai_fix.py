"""Verify: the masked start of each failed reply, the AI's diagnosis of a failed journey, and
the plan change it proposes (applied only by approving it, and flagged when it weakens the test)."""

from __future__ import annotations

import http.server
import json
import threading
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from perfagent.api.app import app
from perfagent.contracts.load_model import LoadModel
from perfagent.generator.k6_renderer import render_k6
from perfagent.planner.refine import RefinedPlan
from perfagent.planner.verify_diagnosis import AiVerifyDiagnosis, build_prompt, weakening
from perfagent.runner.k6_binary import find_k6
from perfagent.verify_reply import HIDDEN, attach_replies, hidden_values, mask_reply, replies_from_stderr


def plan(**overrides) -> LoadModel:
    data = {
        "target_base_url": "https://shop.example.test",
        "load_profile": {"stages": [{"duration_seconds": 10, "target_users": 1}]},
        "thresholds": [{"metric": "error_rate", "op": "<", "value": 0.01}],
        "scenarios": [
            {
                "name": "Buy",
                "steps": [
                    {"name": "Products", "method": "GET", "path": "/products"},
                    {
                        "name": "Add to cart",
                        "method": "POST",
                        "path": "/carts/items",
                        "body": {"qty": 1},
                        "assertions": [{"kind": "status", "op": "eq", "value": "201"}],
                    },
                ],
            }
        ],
    }
    data.update(overrides)
    return LoadModel.model_validate(data)


def _line(reply: dict) -> str:
    return 'time="x" level=error msg="[PA_REPLY] ' + quote(json.dumps(reply), safe="") + '" source=console'


# ------------------------------------------------------------------------------ the failed reply


def test_only_verify_prints_a_failed_reply():
    script = render_k6(plan())
    assert "function perfagentFailedReply(name, res)" in script
    assert "if (__ENV.PERFAGENT_VERIFY === '1') perfagentFailedReply(" in script
    # Inside the failure branch only: a passing request never prints its reply.
    before, _, _after = script.partition('perfagentFailedReply("Add to cart"')
    assert "if (res.status >= 400 || !ok) {" in before.rsplit("const ok = check(", 1)[1]


def test_replies_are_masked_before_anyone_sees_them():
    hidden = hidden_values([{"email": "ada@shop.test", "password": "s3cret-pass"}], ["client-secret-1"])
    reply = mask_reply(
        {
            "name": "Sign in",
            "status": 401,
            "type": "application/json",
            "body": json.dumps(
                {
                    "detail": "ada@shop.test with s3cret-pass is wrong",
                    "access_token": "abc123",
                    "hint": "client-secret-1",
                }
            ),
            "size": 90,
        },
        hidden,
    )
    assert "ada@shop.test" not in reply["body"] and "s3cret-pass" not in reply["body"]
    assert "abc123" not in reply["body"] and "client-secret-1" not in reply["body"]
    assert HIDDEN in reply["body"] and reply["masked"] >= 3
    text = mask_reply(
        {"name": "x", "status": 500, "type": "text/html", "body": "Crash for bob@corp.test", "size": 9000}, []
    )
    assert "bob@corp.test" not in text["body"] and text["truncated"]


def test_replies_attach_to_their_failed_requests_by_name_and_status():
    stderr = "\n".join(
        [
            _line({"name": "Add to cart", "status": 422, "type": "application/json", "body": '{"detail":"sku"}'}),
            "some other k6 line",
            _line({"name": "Products", "status": 200, "type": "application/json", "body": "[]"}),  # a failed check
            "[PA_REPLY] %ZZnot-json",
        ]
    )
    assert [reply["name"] for reply in replies_from_stderr(stderr)] == ["Add to cart", "Products"]
    journeys = [
        {
            "name": "Buy",
            "requests": [
                {"name": "Products", "status": 200, "ok": True},
                {"name": "Add to cart", "status": 422, "ok": False},
                {"name": "Pay", "status": 500, "ok": False},
            ],
        }
    ]
    attach_replies(journeys, stderr, [])
    rows = journeys[0]["requests"]
    assert "sku" in rows[1]["reply"]["body"]
    assert rows[0]["reply"]["body"].strip() == "[]"
    assert "reply" not in rows[2]


def test_verify_shows_the_reply_of_a_real_failed_request():
    if not find_k6():
        pytest.skip("k6 is not installed")
    from perfagent.runner.validator import preflight_script

    class Shop(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self._send(200, b'{"items": []}')

        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self._send(422, b'{"detail": "product_id is required for ada@shop.test"}')

        def _send(self, status, body):
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Shop)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        model = plan(target_base_url=f"http://127.0.0.1:{server.server_address[1]}")
        result = preflight_script(render_k6(model))
    finally:
        server.shutdown()
    rows = result["journeys"][0]["requests"]
    assert rows[0]["ok"] and "reply" not in rows[0]
    assert rows[1]["status"] == 422
    assert "product_id is required" in rows[1]["reply"]["body"]
    assert "ada@shop.test" not in rows[1]["reply"]["body"]


# ------------------------------------------------------------------------------ the diagnosis


def failed_journey() -> dict:
    return {
        "name": "Buy",
        "completed": True,
        "ok": False,
        "requests": [
            {"name": "Products", "method": "GET", "status": 200, "ok": True},
            {
                "name": "Add to cart",
                "method": "POST",
                "status": 422,
                "ok": False,
                "fix": {"title": "The site refused the request body", "detail": "", "where": "Review"},
                "reply": {"content_type": "application/json", "body": '{"detail": "product_id: Field required"}'},
            },
        ],
        "checks": [{"name": "Add to cart status ok", "ok": False}],
    }


def test_the_prompt_has_the_failed_request_its_reply_and_the_journey_steps():
    prompt = build_prompt(plan(), failed_journey())
    assert "product_id: Field required" in prompt
    assert '"rule_hint": "The site refused the request body"' in prompt
    assert '"path": "/carts/items"' in prompt
    assert '"step": "Products"' not in prompt  # requests that passed are left out


def test_a_change_that_removes_a_step_or_check_or_loosens_rules_weakens_the_test():
    before = plan()
    assert weakening(before, before) == []
    fewer = plan()
    fewer.scenarios[0].steps.pop()
    assert "It removes a step." in weakening(before, fewer)
    unchecked = plan()
    unchecked.scenarios[0].steps[1].assertions = []
    assert any("check in “Add to cart”" in reason for reason in weakening(before, unchecked))
    looser = plan(thresholds=[{"metric": "error_rate", "op": "<", "value": 0.5}], insecure_tls=True)
    assert {"It changes the pass rules.", "It turns off certificate checks."} <= set(weakening(before, looser))
    added = plan()
    added.scenarios[0].steps[1].body = {"qty": 1, "product_id": "${product_id}"}
    assert weakening(before, added) == []


class FakeAI:
    name = "fake"

    def __init__(self, diagnosis: dict, change=None):
        self.diagnosis, self.change, self.calls = diagnosis, change, []

    def structured(self, *, response_model, system, user):
        self.calls.append(response_model.__name__)
        if response_model is AiVerifyDiagnosis:
            return AiVerifyDiagnosis(**self.diagnosis)
        if response_model is not RefinedPlan:
            return response_model()  # a script fix with no edits
        return RefinedPlan(load_model=self.change(plan()), explanation="Added product_id.")


def _add_product_id(model: LoadModel) -> LoadModel:
    model.scenarios[0].steps[1].body = {"qty": 1, "product_id": "p-1"}
    return model


def _remove_check(model: LoadModel) -> LoadModel:
    model.scenarios[0].steps[1].assertions = []
    return model


TEST_FIX = {
    "kind": "test",
    "cause": "Adding to the cart needs a product_id, which the test does not send.",
    "evidence": "product_id: Field required",
    "confidence": "high",
    "fix_title": "Send product_id when adding to the cart",
    "instruction": "In step 'Add to cart', add the body field product_id with the value p-1.",
}


@pytest.fixture
def generated():
    from perfagent.db import PlanRow, get_session

    model = plan()
    with get_session() as s:
        s.add(
            PlanRow(
                id="plan-verify-fix",
                target_base_url=model.target_base_url,
                goal="Buy",
                load_model_json=model.model_dump_json(),
            )
        )
        s.commit()
    client = TestClient(app)
    response = client.post("/api/plan/plan-verify-fix/generate", json={"tool": "k6"})
    assert response.status_code == 200, response.text
    return client, response.json()["script_id"]


def test_a_test_problem_comes_with_a_plan_change_and_nothing_is_saved(generated, monkeypatch):
    from perfagent.api import assist_routes
    from perfagent.db import PlanRow, get_session

    client, script_id = generated
    fake = FakeAI(TEST_FIX, _add_product_id)
    monkeypatch.setattr(assist_routes, "_optional_provider", lambda: fake)
    body = client.post(f"/api/scripts/{script_id}/diagnose", json={"journey": failed_journey()}).json()
    assert body["diagnosis"]["kind"] == "test" and body["from_plan"]
    assert body["proposal"]["changes"] and body["weakens"] == []
    assert LoadModel.model_validate(body["proposal"]["proposed"]).scenarios[0].steps[1].body["product_id"] == "p-1"
    assert fake.calls == ["AiVerifyDiagnosis", "RefinedPlan"]
    with get_session() as s:
        saved = LoadModel.model_validate_json(s.get(PlanRow, "plan-verify-fix").load_model_json)
    assert "product_id" not in saved.scenarios[0].steps[1].body


def test_a_fix_that_removes_a_check_is_marked_as_weakening(generated, monkeypatch):
    from perfagent.api import assist_routes

    client, script_id = generated
    monkeypatch.setattr(assist_routes, "_optional_provider", lambda: FakeAI(TEST_FIX, _remove_check))
    body = client.post(f"/api/scripts/{script_id}/diagnose", json={"journey": failed_journey()}).json()
    assert any("check" in reason for reason in body["weakens"])


def test_a_broken_site_gets_no_change_to_the_test(generated, monkeypatch):
    from perfagent.api import assist_routes

    client, script_id = generated
    fake = FakeAI({**TEST_FIX, "kind": "app", "next_step": "Report the 500 to the API team."}, _remove_check)
    monkeypatch.setattr(assist_routes, "_optional_provider", lambda: fake)
    body = client.post(f"/api/scripts/{script_id}/diagnose", json={"journey": failed_journey()}).json()
    assert body["diagnosis"]["kind"] == "app" and body["diagnosis"]["instruction"] == ""
    assert body["proposal"] is None and fake.calls == ["AiVerifyDiagnosis"]


def test_a_hand_edited_script_is_not_changed_from_the_plan(generated, monkeypatch):
    from perfagent.api import assist_routes

    client, script_id = generated
    edited = client.post(f"/api/scripts/{script_id}/edit", json={"content": "// edited\n" + "x" * 10})
    if edited.status_code != 200:
        pytest.skip(f"edit refused here: {edited.text}")
    ai = FakeAI(TEST_FIX, _add_product_id)
    monkeypatch.setattr(assist_routes, "_optional_provider", lambda: ai)
    body = client.post(f"/api/scripts/{edited.json()['script_id']}/diagnose", json={"journey": failed_journey()}).json()
    # No plan change for an edited script; the script edit is covered in test_verify_script_fix.py.
    assert body["proposal"] is None and body["from_plan"] is False
    assert "RefinedPlan" not in ai.calls


def test_without_ai_or_a_script_it_says_so(generated, monkeypatch):
    from perfagent.api import assist_routes

    client, script_id = generated
    monkeypatch.setattr(assist_routes, "_optional_provider", lambda: None)
    assert client.post(f"/api/scripts/{script_id}/diagnose", json={"journey": failed_journey()}).status_code == 503
    assert client.post("/api/scripts/missing/diagnose", json={"journey": failed_journey()}).status_code == 404


def test_applying_from_verify_is_an_approval_named_in_activity(generated):
    from perfagent.db import AuditRow, get_session

    client, _ = generated
    response = client.post(
        "/api/plan/plan-verify-fix/generate",
        json={
            "tool": "k6",
            "load_model": _add_product_id(plan()).model_dump(mode="json"),
            "approved_from": "verify_fix",
        },
    )
    assert response.status_code == 200, response.text
    with get_session() as s:
        summaries = [row.summary for row in s.query(AuditRow).filter_by(action="plan.approved")]
    assert "Plan approved by user from a fix on Verify" in summaries
