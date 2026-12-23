"""F2 batch 6: Try in browser walks each journey once and reports every step."""

from __future__ import annotations

import shutil
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from perfagent.contracts.load_model import LoadModel
from perfagent.generator import render
from perfagent.runner import browser_binary
from perfagent.runner.browser_try import journey_results, step_lines, try_journeys
from perfagent.verify_reply import HIDDEN

PASSWORD = "Practice-123"
BUY = {
    "name": "Buy",
    "steps": [
        {"kind": "goto", "name": "Open sign in", "path": "/shop/login"},
        {"kind": "fill", "name": "Email", "selector": "#email", "value": "${email}"},
        {"kind": "fill", "name": "Password", "selector": "#password", "value": "${env:PERF_FILL_SHOP_PASSWORD}"},
        {"kind": "click", "name": "Sign in", "selector": "button[type=submit]", "navigates": True},
        {"kind": "expect_text", "name": "Search page", "selector": "h1", "text": "Search"},
    ],
}
TYPED = {
    **BUY,
    "steps": [
        {**BUY["steps"][1], "value": "user001@practice.test"} if n == 1 else step for n, step in enumerate(BUY["steps"])
    ],
}
BROKEN = {
    "name": "Broken",
    "steps": [
        {"kind": "goto", "name": "Open sign in", "path": "/shop/login"},
        {"kind": "click", "name": "Missing button", "selector": "#no-such-button"},
        {"kind": "expect_text", "name": "Never", "selector": "h1", "text": "Never"},
    ],
}


def _model(base="http://127.0.0.1:8010", journeys=(BUY,), data=True) -> LoadModel:
    body = {
        "target_base_url": base,
        "scenarios": [{"name": "Health", "steps": [{"name": "Health", "path": "/health"}]}],
        "load_profile": {"stages": [{"duration_seconds": 5, "target_users": 1}]},
        "browser": {"journeys": list(journeys), "timeout_seconds": 5},
    }
    if data:
        body["data_file"] = {"filename": "users.csv", "fields": ["email"], "row_count": 1}
    return LoadModel.model_validate(body)


def test_step_lines_keep_only_well_formed_entries():
    output = "\n".join(
        [
            'PERFAGENT_STEP {"j":0,"s":0,"ok":true,"ms":12,"error":""}',
            "some k6 noise",
            "PERFAGENT_STEP {broken",
            'PERFAGENT_STEP {"j":"0","s":1}',
            'time="x" level=info PERFAGENT_STEP {"j":0,"s":1,"ok":false,"ms":3,"error":"no"}',
        ]
    )
    assert [(e["j"], e["s"]) for e in step_lines(output)] == [(0, 0), (0, 1)]


def test_results_mark_failed_and_unreached_steps_and_hide_values(tmp_path):
    model = _model(journeys=(BUY, BROKEN))
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
    (tmp_path / "perfagent-try-1.png").write_bytes(png)
    lines = [{"j": 0, "s": n, "ok": True, "ms": 10 + n, "error": ""} for n in range(5)] + [
        {"j": 1, "s": 0, "ok": True, "ms": 40, "error": ""},
        {"j": 1, "s": 1, "ok": False, "ms": 5000, "error": "timed out typing user001@practice.test"},
    ]
    buy, broken = journey_results(model, lines, tmp_path, ["user001@practice.test"])
    assert buy["ok"] and buy["ms"] == 60 and buy["screenshot"] is None
    assert [s["status"] for s in buy["steps"]] == ["ok"] * 5
    assert not broken["ok"] and broken["ms"] is None
    assert [s["status"] for s in broken["steps"]] == ["ok", "failed", "not_run"]
    assert broken["steps"][1]["error"] == f"timed out typing {HIDDEN}"
    assert broken["screenshot"].startswith("data:image/png;base64,")


def test_a_journey_that_never_started_or_stopped_says_so(tmp_path):
    model = _model(journeys=(BUY,))
    (tmp_path / "perfagent-try-0.png").write_bytes(b"not a png")
    (never,) = journey_results(model, [], tmp_path, [])
    assert never["error"] == "The journey did not start. Check that k6 can open Chrome."
    assert never["screenshot"] is None
    (cut,) = journey_results(model, [{"j": 0, "s": 0, "ok": True, "ms": 1, "error": ""}], tmp_path, [])
    assert cut["error"].startswith("The journey stopped before step 2")


def test_a_failed_step_takes_a_screenshot_only_when_trying():
    script = render(_model(), "k6")[1]
    assert "if (error) await page.screenshot({ path: 'perfagent-try-' + journey + '.png' })" in script


def test_no_journeys_returns_a_message_without_running():
    model = LoadModel.model_validate({**_model(journeys=(TYPED,), data=False).model_dump(), "browser": None})
    assert try_journeys(model, "", browser_path="/x")["message"].startswith("This plan has no browser journeys")


@pytest.fixture
def saved_script(monkeypatch):
    from perfagent.api import app as api
    from perfagent.db import get_session
    from perfagent.db.models import PlanRow

    monkeypatch.setattr(api, "build_provider", lambda: None)

    def make(model: LoadModel) -> tuple[TestClient, str]:
        with get_session() as session:
            session.add(
                PlanRow(
                    id="plan",
                    target_base_url=model.target_base_url,
                    goal="fixture",
                    load_model_json=model.model_dump_json(),
                )
            )
            session.commit()
        client = TestClient(api.app)
        reply = client.post("/api/plan/plan/generate", json={"tool": "k6"})
        assert reply.status_code == 200, reply.text
        return client, reply.json()["script_id"]

    return make


def test_the_endpoint_tries_journeys_and_records_it(saved_script, monkeypatch):
    from perfagent.api import app as api
    from perfagent.runner import browser_try

    seen = {}

    def fake(model, content, **kwargs):
        seen.update(kwargs, journeys=[j.name for j in model.browser.journeys], content=content)
        return {"all_ok": True, "journeys": [], "message": "1 journey worked in the browser."}

    monkeypatch.setattr(browser_try, "try_journeys", fake)
    monkeypatch.setattr(api, "find_browser", lambda: "/opt/chrome")
    client, script_id = saved_script(_model(journeys=(TYPED,), data=False))
    reply = client.post(f"/api/scripts/{script_id}/browser-try")
    assert reply.status_code == 200, reply.text
    assert reply.json() == {
        "all_ok": True,
        "journeys": [],
        "message": "1 journey worked in the browser.",
        "script_id": script_id,
    }
    assert seen["journeys"] == ["Buy"] and seen["browser_path"] == "/opt/chrome" and "paFlow0" in seen["content"]
    events = [e["action"] for e in client.get("/api/audit").json()["events"]]
    assert "script.browser_tried" in events


def test_the_endpoint_refuses_without_chrome_journeys_or_locally(saved_script, monkeypatch):
    from perfagent.api import app as api

    client, script_id = saved_script(_model(journeys=(TYPED,), data=False))
    monkeypatch.setattr(api, "find_browser", lambda: None)
    missing = client.post(f"/api/scripts/{script_id}/browser-try")
    assert missing.status_code == 400 and "Browser journeys need Chrome" in missing.json()["detail"]
    assert client.post("/api/scripts/nothing/browser-try").status_code == 404
    monkeypatch.setattr(api, "managed_execution_blocked", lambda: True)
    monkeypatch.setattr(api.access, "managed_execution_blocked", lambda: True)
    assert client.post(f"/api/scripts/{script_id}/browser-try").status_code == 403


def test_the_endpoint_needs_a_plan_with_journeys(saved_script, monkeypatch):
    from perfagent.api import app as api

    monkeypatch.setattr(api, "find_browser", lambda: "/opt/chrome")
    plain = LoadModel.model_validate({**_model(journeys=(TYPED,), data=False).model_dump(exclude={"browser"})})
    client, script_id = saved_script(plain)
    reply = client.post(f"/api/scripts/{script_id}/browser-try")
    assert reply.status_code == 400 and "no browser journeys" in reply.json()["detail"]


def test_readiness_names_the_browser_and_the_missing_values(saved_script, monkeypatch):
    from perfagent.api import app as api

    monkeypatch.setattr(api, "find_browser", lambda: None)
    monkeypatch.delenv("PERF_FILL_SHOP_PASSWORD", raising=False)
    client, script_id = saved_script(_model(journeys=(TYPED,), data=False))

    def checks():
        return {c["key"]: c for c in client.get(f"/api/scripts/{script_id}/readiness").json()["checks"]}

    browser, values = checks()["browser"], checks()["access_values"]
    assert browser["name"] == "Browser for journeys" and "Browser journeys need Chrome" in browser["detail"]
    assert not values["ok"] and "PERF_FILL_SHOP_PASSWORD" in values["detail"]
    monkeypatch.setenv("PERF_FILL_SHOP_PASSWORD", PASSWORD)
    values = checks()["access_values"]
    assert (
        values["ok"] and values["detail"] == "PERF_FILL_SHOP_PASSWORD set in .env" and PASSWORD not in values["detail"]
    )


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_try_in_browser_against_the_practice_shop(monkeypatch):
    """One journey signs in; the other fails on a missing button and returns its screenshot."""
    browser = browser_binary.find_browser()
    if not browser:
        pytest.skip("no Chrome or Chromium installed")
    uvicorn = pytest.importorskip("uvicorn")
    from perfagent.practice_api import app as practice

    monkeypatch.setenv("PERF_FILL_SHOP_PASSWORD", PASSWORD)
    server = uvicorn.Server(uvicorn.Config(practice.app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        base = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
        assert httpx.post(base + "/practice/reset").is_success
        model = _model(base, journeys=(BUY, BROKEN))
        content = render(model, "k6")[1]
        started = time.monotonic()
        result = try_journeys(
            model,
            content,
            browser_path=browser,
            data_filename="users.csv",
            data_content="email\nuser001@practice.test\n",
        )
        assert time.monotonic() - started < 60
        buy, broken = result["journeys"]
        assert buy["ok"], buy
        assert [s["status"] for s in buy["steps"]] == ["ok"] * 5
        assert not result["all_ok"] and result["message"] == "1 of 2 journeys failed. See the step."
        assert [s["status"] for s in broken["steps"]] == ["ok", "failed", "not_run"]
        assert "#no-such-button" in broken["steps"][1]["error"]
        assert broken["screenshot"] and broken["screenshot"].startswith("data:image/png;base64,")
        assert PASSWORD not in str(result) and "user001@practice.test" not in str(result)
        assert httpx.get(base + "/practice/stats").json()["created"]["browser_logins"] == 1  # once, not a load
    finally:
        server.should_exit = True
        thread.join(timeout=5)
