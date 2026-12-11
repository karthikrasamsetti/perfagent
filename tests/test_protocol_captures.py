"""WebSocket and gRPC steps save values from their reply, for later steps to use."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest
from pydantic import ValidationError

from perfagent.contracts.load_model import LoadModel
from perfagent.generator import render
from perfagent.generator.k6_renderer import REPLY_DECLS
from perfagent.planner.evidence import _producer_for
from perfagent.runner.validator import preflight_script

GRPC_STEP = {
    "name": "Get price",
    "path": "/perfagent.practice.v1.Prices/GetPrice",
    "kind": "grpc",
    "grpc": {"message": {"symbol": "AAA"}, "port": 8011},
    "extract": [{"var": "sym", "source": "json", "path": "symbol"}],
}
USE_STEP = {
    "name": "Price again",
    "path": "/perfagent.practice.v1.Prices/GetPrice",
    "kind": "grpc",
    "grpc": {
        "message": {"symbol": "${sym}"},
        "port": 8011,
        "expect": {"kind": "json_field", "path": "symbol", "value": "AAA"},
    },
}
WS_STEP = {
    "name": "Live prices",
    "path": "/ws/prices",
    "kind": "websocket",
    "ws": {
        "messages": [{"text": '{"type":"subscribe","symbol":"AAA"}'}],
        "expect": {"kind": "json_field", "path": "type", "value": "subscribed"},
        "hold_seconds": 1,
    },
    "extract": [{"var": "channel", "source": "regex", "path": '"symbol":"(\\w+)"'}],
}
STAGES = {"stages": [{"duration_seconds": 10, "target_users": 1}]}


def _model(*steps, base="http://localhost:8010") -> LoadModel:
    return LoadModel.model_validate(
        {"target_base_url": base, "scenarios": [{"name": "Trade", "steps": list(steps)}], "load_profile": STAGES}
    )


# ---------- the plan ----------


def test_grpc_and_websocket_steps_accept_json_and_regex_captures():
    model = _model(GRPC_STEP, USE_STEP, WS_STEP)
    grpc_step, _, ws_step = model.scenarios[0].steps
    assert grpc_step.extract[0].var == "sym" and ws_step.extract[0].source == "regex"
    assert LoadModel.model_validate(model.model_dump()) == model


@pytest.mark.parametrize("source", ["header", "cookie"])
def test_reply_captures_refuse_headers_and_cookies(source):
    step = {**GRPC_STEP, "extract": [{"var": "sym", "source": source, "path": "x-symbol"}]}
    with pytest.raises(ValidationError, match="reply has no headers or cookies"):
        _model(step)


def test_websocket_capture_needs_a_reply_to_wait_for():
    ws = {k: v for k, v in WS_STEP["ws"].items() if k != "expect"}
    with pytest.raises(ValidationError, match="set the reply to wait for"):
        _model({**WS_STEP, "ws": ws})


# ---------- the script ----------


def test_script_saves_reply_values_and_uses_them_later():
    script = render(_model(GRPC_STEP, USE_STEP, WS_STEP), "k6")[1]
    assert script.count("function perfagentReply(") == 1
    assert "const res = perfagentReply(grpcRes ? grpcRes.message : undefined);" in script
    assert "const res = perfagentReply(undefined, data);" in script
    assert 'vars.sym = res.json("symbol")' in script or "vars.sym = res.json('symbol')" in script
    assert "vars.sym" in script.split("Price again", 1)[1]
    assert '"Get price captured sym"' in script and '"Live prices captured channel"' in script
    # gRPC clients are still declared.
    assert "const grpcClient0 = new grpc.Client();" in script


def test_script_without_reply_captures_has_no_helper():
    plain = {k: v for k, v in GRPC_STEP.items() if k != "extract"}
    assert "perfagentReply" not in render(_model(plain), "k6")[1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_reply_helper_reads_messages_and_text(tmp_path):
    probe = tmp_path / "probe.js"
    probe.write_text(
        REPLY_DECLS
        + """
const g = perfagentReply({symbol: 'AAA', items: [{id: 7}]});
const w = perfagentReply(undefined, '{"type":"subscribed","items":[{"id":9}]}');
const bad = perfagentReply(undefined, 'not json');
console.log(JSON.stringify([g.json('symbol'), g.json('items.0.id'), g.body, w.json('items.0.id'),
  w.body, bad.json('type'), bad.body, perfagentReply(undefined).json('x') === undefined]));
"""
    )
    out = subprocess.run(["node", str(probe)], capture_output=True, text=True, timeout=30, check=True).stdout
    assert json.loads(out) == [
        "AAA",
        7,
        '{"symbol":"AAA","items":[{"id":7}]}',
        9,
        '{"type":"subscribed","items":[{"id":9}]}',
        None,
        "not json",
        True,
    ]


# ---------- the planner ----------


def test_planner_never_guesses_a_websocket_or_grpc_producer():
    model = _model(
        {**WS_STEP, "name": "Orders socket", "path": "/ws/orders", "extract": []},
        {**GRPC_STEP, "name": "Login", "path": "/auth.v1.Auth/Login", "extract": []},
    )
    steps = model.scenarios[0].steps
    assert _producer_for("orderId", steps) is None
    assert _producer_for("token", steps) is None


# ---------- a real run ----------


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_k6_passes_a_grpc_reply_value_to_the_next_call(tmp_path):
    pytest.importorskip("grpc")
    pytest.importorskip("grpc_reflection")
    from perfagent.practice_api.grpc_prices import build_server

    server, port = build_server(0)
    server.start()
    try:
        first = {**GRPC_STEP, "grpc": {**GRPC_STEP["grpc"], "port": port}}
        second = {**USE_STEP, "grpc": {**USE_STEP["grpc"], "port": port}}
        script = tmp_path / "captures.js"
        script.write_text(render(_model(first, second, base=f"http://127.0.0.1:{port}"), "k6")[1])
        result = preflight_script(script.read_text(), timeout=90)
        assert result["all_ok"], result
        checks = {check["name"]: check["ok"] for check in result["journeys"][0]["checks"]}
        # The second call sends ${sym}; an unknown symbol would answer NOT_FOUND.
        assert checks == {
            "Get price status OK": True,
            "Get price captured sym": True,
            "Price again status OK": True,
            "Price again reply symbol = AAA": True,
        }
    finally:
        server.stop(grace=None)
