"""ENG-3: WebSocket steps run with k6/ws beside HTTP steps, with their own pass rules."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from perfagent.analyzer.report import render_report_html
from perfagent.analyzer.rule_library import rule_label
from perfagent.analyzer.verdict import evaluate, evaluate_k6_summary, threshold_label
from perfagent.contracts.load_model import LoadModel, Step
from perfagent.generator import render
from perfagent.practice_api import app as practice
from perfagent.runner.admission import admission_checks
from perfagent.runner.process_environment import k6_process_environment
from perfagent.stats.aggregator import Aggregator

WS_STEP = {
    "name": "Live prices",
    "path": "/ws/prices",
    "kind": "websocket",
    "ws": {
        "messages": [{"text": '{"type":"subscribe","symbol":"${symbol}"}'}],
        "expect": {"kind": "json_field", "path": "type", "value": "subscribed"},
        "hold_seconds": 2,
    },
}
BASE = {
    "target_base_url": "http://localhost:8010",
    "scenarios": [{"name": "Trade", "steps": [{"name": "List", "path": "/products"}, WS_STEP]}],
    "load_profile": {"stages": [{"duration_seconds": 30, "target_users": 2}]},
}
RULES = [
    {"metric": "ws_connect_p95_ms", "op": "<", "value": 300, "step": "Live prices"},
    {"metric": "ws_session_error_rate", "op": "<", "value": 0.01},
]


def _model(**over) -> LoadModel:
    return LoadModel.model_validate({**BASE, "thresholds": RULES, **over})


def _point(metric: str, value, **tags) -> dict:
    return {"type": "Point", "metric": metric, "data": {"value": value, "tags": tags}}


def test_http_step_serialization_unchanged():
    step = Step(name="List", path="/products").model_dump()
    assert "kind" not in step and "ws" not in step


def test_ws_step_roundtrip_omits_defaults():
    dumped = _model().model_dump()["scenarios"][0]["steps"][1]
    assert dumped["kind"] == "websocket"
    assert dumped["ws"] == {
        "messages": [{"text": '{"type":"subscribe","symbol":"${symbol}"}'}],
        "expect": {"kind": "json_field", "path": "type", "value": "subscribed"},
        "hold_seconds": 2,
    }
    assert LoadModel.model_validate(_model().model_dump()) == _model()


@pytest.mark.parametrize(
    "extra",
    [
        {"body": {"a": 1}},
        {"assertions": [{"kind": "status", "value": "200"}]},
        {"repeat": 2},
        {"run_once": True},
        {"method": "POST"},
    ],
)
def test_ws_step_rejects_http_only_settings(extra):
    with pytest.raises(ValidationError, match="only has a path"):
        Step(**{**WS_STEP, **extra})


def test_ws_path_and_kind_must_match():
    with pytest.raises(ValidationError, match="needs a path on the site"):
        Step(**{**WS_STEP, "path": "//evil.test/ws"})
    with pytest.raises(ValidationError, match="needs its session settings"):
        Step(name="x", path="/ws", kind="websocket")
    with pytest.raises(ValidationError, match="needs its session settings"):
        Step(name="x", path="/ws", ws={})


def test_ws_limits_messages_size_count_hold():
    with pytest.raises(ValidationError):
        Step(**{**WS_STEP, "ws": {"messages": [{"text": "x"}] * 11}})
    with pytest.raises(ValidationError):
        Step(**{**WS_STEP, "ws": {"messages": [{"text": "x" * 16_385}]}})
    with pytest.raises(ValidationError):
        Step(**{**WS_STEP, "ws": {"hold_seconds": 301}})
    with pytest.raises(ValidationError, match="field name"):
        Step(**{**WS_STEP, "ws": {"expect": {"kind": "json_field", "path": "a b", "value": "x"}}})


def test_ws_steps_refused_with_request_rate_target():
    profile = {
        "stages": [{"duration_seconds": 30, "target_users": 2}],
        "arrival_rate": 5,
        "target_request_rate": 5,
        "pre_allocated_vus": 5,
    }
    with pytest.raises(ValidationError, match="request-rate target"):
        _model(load_profile=profile, thresholds=[])


def test_ws_rules_need_ws_step_scope():
    with pytest.raises(ValidationError, match="is not a WebSocket step"):
        _model(thresholds=[{"metric": "ws_connect_p95_ms", "op": "<", "value": 300, "step": "List"}])
    with pytest.raises(ValidationError, match="is a WebSocket step"):
        _model(thresholds=[{"metric": "p95_ms", "op": "<", "value": 300, "step": "Live prices"}])
    with pytest.raises(ValidationError, match="need a WebSocket step"):
        LoadModel.model_validate(
            {**BASE, "scenarios": [{"name": "T", "steps": [{"name": "List", "path": "/"}]}], "thresholds": RULES[1:]}
        )
    with pytest.raises(ValidationError, match="whole test or one WebSocket step"):
        _model(thresholds=[{"metric": "ws_connect_p95_ms", "op": "<", "value": 300, "journey": "Trade"}])


def test_render_imports_k6ws_only_when_needed():
    plain = {**BASE, "scenarios": [{"name": "T", "steps": [{"name": "List", "path": "/products"}]}]}
    assert "k6/ws" not in render(LoadModel.model_validate(plain), "k6")[1]
    assert "import k6ws from 'k6/ws';" in render(_model(), "k6")[1]


def test_render_ws_block_tags_and_checks():
    script = render(_model(), "k6")[1]
    assert "k6ws.connect(`${WS_BASE_URL}/ws/prices`" in script
    assert "const wsTags = { name: \"Live prices\", pa_ws: '1' };" in script
    assert 'socket.send(`{\\"type\\":\\"subscribe\\",\\"symbol\\":\\"${' in script
    assert 'perfagentWsMatch(data, "json_field", "type", "subscribed")' in script
    assert '"Live prices connected": (r) => !!r && r.status === 101' in script
    assert 'wsChecks["Live prices reply type = subscribed"]' in script
    assert "wsSessionFailed.add(!wsOk, wsTags);" in script


def test_render_ws_thresholds_and_summary_rules():
    script = render(_model(), "k6")[1]
    assert "\"ws_connecting{name:Live prices}\": ['p(95)<300']" in script
    assert "'ws_session_failed': ['rate<0.01']" in script
    assert '"ws_reply_time{name:Live prices}": []' in script


def test_render_ws_hold_excluded_from_journey_duration():
    script = render(_model(), "k6")[1]
    assert "const wsHold = Math.min(2000, WS_HOLD_MAX);" in script
    assert "thinkMs += 0 + wsHold;" in script


def test_short_sessions_for_verify_and_smoke(tmp_path):
    assert k6_process_environment(tmp_path, short_sessions=True)["PERFAGENT_WS_HOLD_MAX_MS"] == "1000"
    assert "PERFAGENT_WS_HOLD_MAX_MS" not in k6_process_environment(tmp_path)


def test_locust_jmeter_gatling_refuse_ws():
    for tool in ("locust", "jmeter", "gatling"):
        with pytest.raises(ValueError, match="only supported in k6"):
            render(_model(), tool)


def test_aggregator_ws_rows_and_error_denominator():
    agg = Aggregator()
    for _ in range(3):
        agg.add_point(_point("http_req_duration", 100, name="List", status="200"))
        agg.add_point(_point("http_reqs", 1, name="List", status="200"))
        agg.add_point(_point("errors", 0, name="List"))
    for failed, connect in ((0, 10), (1, 30)):
        agg.add_point(_point("ws_connecting", connect, name="Live prices"))
        agg.add_point(_point("ws_session_failed", failed, name="Live prices", pa_ws="1"))
        agg.add_point(_point("errors", failed, name="Live prices", pa_ws="1"))
        agg.add_point(_point("ws_msgs_sent", 1, name="Live prices"))
    agg.add_point(_point("ws_reply_time", 42, name="Live prices"))
    snap = agg.snapshot()
    row = snap["per_websocket"][0]
    assert row["step"] == "Live prices" and row["sessions"] == 2 and row["failed"] == 1 and row["error_rate"] == 0.5
    assert row["reply_p95_ms"] == 42.0 and row["msgs_sent"] == 2
    assert snap["error_rate"] == 0.2  # 1 failed session out of 3 requests + 2 sessions
    assert snap["latency"]["samples"] == 3  # WebSocket timings stay out of HTTP latency
    assert "per_websocket" not in Aggregator().snapshot()


def test_verdict_ws_rules_from_snapshot_and_k6_summary():
    snapshot = {"per_websocket": [{"step": "Live prices", "sessions": 10, "failed": 1, "connect_p95_ms": 120.0}]}
    connect, errors = evaluate(_model(), snapshot)["checks"]
    assert connect["passed"] is True and connect["step"] == "Live prices"
    assert errors["passed"] is False and errors["actual"] == 0.1
    metrics = {
        "ws_connecting{name:Live prices}": {"p(95)": 120.0, "thresholds": {"p(95)<300": False}},
        "ws_session_failed": {"value": 0.1, "thresholds": {"rate<0.01": True}},
        "ws_session_duration{name:Live prices}": {"p(95)": 2100.0},
    }
    by_metric = {check["metric"]: check for check in evaluate_k6_summary(metrics)["checks"]}
    assert set(by_metric) == {"ws_connect_p95_ms", "ws_session_error_rate"}
    assert threshold_label(by_metric["ws_connect_p95_ms"]) == "WebSocket connect p95 for WebSocket step 'Live prices'"
    assert rule_label(RULES[1]) == "failed WebSocket sessions < 1%"


def test_report_ws_table():
    from perfagent.analyzer.narrator import Narrative

    narrative = Narrative(headline="ok", summary="ok", findings=[], recommendations=[])
    kwargs = {"target": "http://localhost:8010", "tool": "k6", "verdict": {"checks": []}, "narrative": narrative}
    row = {"step": "Live prices", "sessions": 4, "failed": 0, "error_rate": 0.0, "connect_p95_ms": 12.5}
    html = render_report_html(snapshot={"per_websocket": [row]}, **kwargs)
    assert 'id="websocket"' in html and "Live prices" in html and "12.5 ms" in html
    assert 'id="websocket"' not in render_report_html(snapshot={}, **kwargs)


def test_admission_refuses_ws():
    checks = admission_checks(_model(), {}, [], max_vus=10, max_seconds=60, max_requests_per_second=5)
    assert {"name": "WebSocket steps", "ok": False, "detail": "Use local k6 for WebSocket steps."} in checks


def test_practice_ws_prices_subscribe_and_echo():
    with TestClient(practice.app) as client, client.websocket_connect("/ws/prices") as socket:
        socket.send_json({"type": "subscribe", "symbol": "XYZ"})
        assert socket.receive_json() == {"type": "subscribed", "symbol": "XYZ"}
        socket.send_text("hello")
        message = socket.receive_text()
        while '"tick"' in message:
            message = socket.receive_text()
        assert message == "hello"


def test_preflight_ws_handshake():
    uvicorn = pytest.importorskip("uvicorn")
    from perfagent.preflight import preflight

    config = uvicorn.Config(practice.app, host="127.0.0.1", port=0, log_level="error", ws="websockets-sansio")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        port = server.servers[0].sockets[0].getsockname()[1]
        model = _model(target_base_url=f"http://127.0.0.1:{port}", thresholds=[])
        model.scenarios[0].steps.append(Step(name="Missing", path="/ws/missing", kind="websocket", ws={}))
        results = {row.get("step"): row for row in preflight(model, timeout=3)["results"] if row["method"] == "WS"}
        assert results["Live prices"]["ok"] is True and results["Live prices"]["status"] == 101
        assert results["Missing"]["ok"] is False
    finally:
        server.should_exit = True
        thread.join(timeout=5)


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_k6_inspect_ws_script(tmp_path):
    script = tmp_path / "ws.js"
    script.write_text(render(_model(), "k6")[1])
    result = subprocess.run(
        [shutil.which("k6"), "inspect", str(script)], capture_output=True, text=True, timeout=60, cwd=tmp_path
    )
    assert result.returncode == 0, result.stderr
    assert "ws_connecting{name:Live prices}" in json.loads(result.stdout)["thresholds"]


def test_verify_lists_websocket_session_as_its_own_row(tmp_path):
    from perfagent.runner.validator import _verification_results
    from perfagent.verify_help import suggest_fixes

    group = "::verify__trade"
    points = [
        ("http_req_duration", 18.0, {"group": group, "name": "List", "status": "200", "method": "GET"}),
        ("http_reqs", 1, {"group": group, "name": "List", "status": "200", "method": "GET"}),
        ("ws_connecting", 2.5, {"group": group, "name": "Live prices"}),
        ("checks", 1, {"group": group, "check": "Live prices connected"}),
        ("checks", 0, {"group": group, "check": "Live prices reply type = subscribed"}),
        ("ws_session_failed", 1, {"group": group, "name": "Live prices", "pa_ws": "1"}),
        ("checks", 1, {"group": group, "check": "Journey completed"}),
    ]
    path = tmp_path / "metrics.json"
    path.write_text(
        "\n".join(
            json.dumps({"type": "Point", "metric": m, "data": {"time": "t", "value": v, "tags": tags}})
            for m, v, tags in points
        )
    )
    journeys = suggest_fixes(_verification_results(path), _model())
    rows = journeys[0]["requests"]
    assert [row["name"] for row in rows] == ["List", "Live prices"]
    session = rows[1]
    assert session["kind"] == "websocket" and session["ok"] is False and session["duration_ms"] == 2.5
    assert session["step"] == {"method": "WS", "path": "/ws/prices"}
    assert session["fix"]["title"] == "The WebSocket session failed"
    assert journeys[0]["ok"] is False
