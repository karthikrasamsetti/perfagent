"""gRPC streams: server, client and two-way streams as awaited journey steps."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest
from pydantic import ValidationError

from perfagent.contracts.load_model import LoadModel
from perfagent.generator import render
from perfagent.practice_api.grpc_prices import PRICES_PROTO, SERVICE

SERVER = {
    "name": "Stream prices",
    "path": f"/{SERVICE}/StreamPrices",
    "kind": "grpc",
    "grpc": {
        "streaming": "server",
        "message": {"symbol": "AAA"},
        "port": 8011,
        "min_replies": 3,
        "expect": {"kind": "json_field", "path": "symbol", "value": "AAA"},
    },
    "extract": [{"var": "sym", "source": "json", "path": "symbol"}],
}
CLIENT = {
    "name": "Record prices",
    "path": f"/{SERVICE}/RecordPrices",
    "kind": "grpc",
    "grpc": {
        "streaming": "client",
        "messages": [{"symbol": "BBB"}, {"symbol": "${sym}"}],
        "port": 8011,
        # Replies use protobuf JSON names: last_symbol arrives as lastSymbol.
        "expect": {"kind": "json_field", "path": "lastSymbol", "value": "AAA"},
    },
}
BOTH = {
    "name": "Watch prices",
    "path": f"/{SERVICE}/WatchPrices",
    "kind": "grpc",
    "grpc": {
        "streaming": "both",
        "messages": [{"symbol": "CCC"}, {"symbol": "DDD"}],
        "port": 8011,
        "min_replies": 2,
        "expect": {"kind": "json_field", "path": "symbol", "value": "DDD"},
    },
}
LIVE = {
    "name": "Live ticks",
    "path": f"/{SERVICE}/TickPrices",
    "kind": "grpc",
    "grpc": {"streaming": "server", "message": {"symbol": "AAA"}, "port": 8011, "listen_seconds": 1, "min_replies": 2},
}
STAGES = {"stages": [{"duration_seconds": 10, "target_users": 2}]}


def _model(*journeys, base="http://localhost:8010") -> LoadModel:
    return LoadModel.model_validate(
        {
            "target_base_url": base,
            "scenarios": [{"name": name, "steps": list(steps)} for name, steps in journeys],
            "load_profile": STAGES,
        }
    )


def _grpc(step: dict, **changes) -> dict:
    return {**step, "grpc": {**step["grpc"], **changes}}


def _on_port(step: dict, port: int) -> dict:
    return _grpc(step, port=port)


# ---------- the plan ----------


def test_stream_steps_round_trip_and_unary_steps_keep_their_shape():
    model = _model(("Trade", [SERVER, CLIENT, BOTH, LIVE]))
    assert LoadModel.model_validate(model.model_dump()) == model
    unary = _grpc({**SERVER, "extract": []}, streaming="none", min_replies=None)
    dumped = _model(("Trade", [unary])).model_dump()["scenarios"][0]["steps"][0]["grpc"]
    assert set(dumped) == {"message", "port", "expect"}


@pytest.mark.parametrize(
    ("step", "message"),
    [
        (_grpc(CLIENT, messages=[]), "needs at least one message"),
        (_grpc(CLIENT, message={"symbol": "A"}), "leave the single message empty"),
        (_grpc(SERVER, messages=[{"symbol": "A"}]), "Only a client or two-way stream"),
        (_grpc(CLIENT, min_replies=2), "apply to streams with many replies"),
        (_grpc({**SERVER, "extract": []}, streaming="none"), "apply to streams with many replies"),
        (_grpc(SERVER, streaming="sideways"), "Input should be"),
        (_grpc(CLIENT, messages=[{"n": n} for n in range(51)]), "at most 50"),
    ],
)
def test_stream_settings_that_do_not_fit_are_refused(step, message):
    with pytest.raises(ValidationError, match=message):
        _model(("Trade", [step]))


def test_a_listening_step_has_no_call_time_rules():
    for metric in ("grpc_p95_ms", "grpc_p99_ms"):
        with pytest.raises(ValidationError, match="no call time to limit"):
            LoadModel.model_validate(
                {
                    **_model(("Trade", [LIVE])).model_dump(),
                    "thresholds": [{"metric": metric, "op": "<", "value": 300, "step": "Live ticks"}],
                }
            )
    LoadModel.model_validate(
        {
            **_model(("Trade", [LIVE])).model_dump(),
            "thresholds": [{"metric": "grpc_error_rate", "op": "<", "value": 0.01, "step": "Live ticks"}],
        }
    )


def test_proto_file_must_match_the_call_type():
    _model(("Trade", [_grpc(SERVER, proto=PRICES_PROTO)]))
    with pytest.raises(
        ValidationError, match="is a server stream in the .proto file, but the step is set up as a client"
    ):
        _model(("Trade", [_grpc({**CLIENT, "path": f"/{SERVICE}/StreamPrices"}, proto=PRICES_PROTO)]))


# ---------- the script ----------


def test_only_journeys_with_streams_are_async():
    unary = {"name": "Get price", "path": f"/{SERVICE}/GetPrice", "kind": "grpc", "grpc": {"message": {}}}
    script = render(_model(("Trade", [SERVER, CLIENT]), ("Quote", [unary])), "k6")[1]
    trade = script.split("function trade(", 1)[1].split("\nexport ", 1)[0]
    quote = script.split("function quote(", 1)[1].split("\nexport ", 1)[0]
    assert "export async function trade(" in script and "export function quote(" in script
    assert "await (async function () {" in trade and "group(" not in trade
    assert 'group("Quote", function () {' in quote and "await" not in quote
    assert script.count("function perfagentGrpcStream(") == 1
    assert (
        'await perfagentGrpcStream(grpcClient0, "perfagent.practice.v1.Prices/StreamPrices", [{"symbol": "AAA"}]'
        in trade
    )
    assert "vars.sym" in trade.split("RecordPrices", 1)[1]
    assert '"Stream prices at least 3 replies"' in trade and '"Stream prices some reply symbol = AAA"' in trade
    assert '"Record prices reply lastSymbol = AAA"' in trade


def test_unary_only_plans_render_as_before():
    unary = {"name": "Get price", "path": f"/{SERVICE}/GetPrice", "kind": "grpc", "grpc": {"message": {}}}
    script = render(_model(("Trade", [unary])), "k6")[1]
    assert "async function" not in script and "perfagentGrpcStream" not in script


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_exported_stream_script_passes_k6_inspect(tmp_path):
    from perfagent.gitexport.framework import build_framework

    build_framework(
        tmp_path,
        framework_name="perf",
        test_name="streams",
        model=_model(("Trade", [SERVER, LIVE])),
        plan_id="p1",
        script_id="s1",
    )
    folder = tmp_path / "perf" / "tests" / "streams"
    result = subprocess.run(
        [shutil.which("k6"), "inspect", "loadtest.js"], capture_output=True, text=True, timeout=60, cwd=folder
    )
    assert result.returncode == 0, result.stderr


# ---------- real runs against the practice service ----------


def _practice():
    pytest.importorskip("grpc")
    pytest.importorskip("grpc_reflection")
    from perfagent.practice_api.grpc_prices import build_server

    server, port = build_server(0)
    server.start()
    return server, port


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_verify_runs_every_kind_of_stream_in_order():
    from perfagent.runner.validator import preflight_script

    server, port = _practice()
    try:
        unary = {"name": "Get price", "path": f"/{SERVICE}/GetPrice", "kind": "grpc", "grpc": {"port": port}}
        steps = [_on_port(step, port) for step in (SERVER, CLIENT, BOTH, LIVE)]
        model = _model(("Trade", steps), ("Quote", [unary]), base=f"http://127.0.0.1:{port}")
        result = preflight_script(render(model, "k6")[1], timeout=120)
        assert result["all_ok"], result
        trade = next(journey for journey in result["journeys"] if journey["name"] == "trade")
        assert [row["name"] for row in trade["requests"]] == [
            "Stream prices",
            "Record prices",
            "Watch prices",
            "Live ticks",
        ]
        checks = {check["name"]: check["ok"] for check in trade["checks"]}
        assert checks["Stream prices captured sym"] and checks["Record prices reply lastSymbol = AAA"]
        assert checks["Live ticks at least 2 replies"] and checks["Watch prices some reply symbol = DDD"]
        assert all(checks.values()) and trade["completed"]
        quote = next(journey for journey in result["journeys"] if journey["name"] == "quote")
        assert quote["ok"] and quote["requests"][0]["name"] == "Get price"
    finally:
        server.stop(grace=None)


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_failed_streams_are_reported():
    from perfagent.runner.validator import preflight_script

    server, port = _practice()
    try:
        missing = _on_port(_grpc({**SERVER, "extract": []}, message={"symbol": "MISSING"}, min_replies=None), port)
        slow = _on_port(_grpc(LIVE, listen_seconds=None, min_replies=None, timeout_seconds=1), port)
        model = _model(("Trade", [missing, {**slow, "name": "Never ends"}]), base=f"http://127.0.0.1:{port}")
        result = preflight_script(render(model, "k6")[1], timeout=120)
        assert not result["all_ok"]
        rows = {row["name"]: row["ok"] for row in result["journeys"][0]["requests"]}
        assert rows == {"Stream prices": False, "Never ends": False}
    finally:
        server.stop(grace=None)


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_a_live_stream_reconnects_on_the_next_iteration(tmp_path):
    """Stopping a live stream closes the connection; the next iteration must connect again."""
    from perfagent.runner.process_environment import k6_process_environment

    server, port = _practice()
    try:
        live = _on_port(_grpc(LIVE, listen_seconds=1), port)
        model = LoadModel.model_validate(
            {
                "target_base_url": f"http://127.0.0.1:{port}",
                "scenarios": [{"name": "Feed", "steps": [live], "think_time": {"min_seconds": 0, "max_seconds": 0}}],
                "load_profile": {
                    "stages": [{"duration_seconds": 1, "target_users": 1}, {"duration_seconds": 5, "target_users": 1}]
                },
            }
        )
        (tmp_path / "loadtest.js").write_text(render(model, "k6")[1])
        summary = tmp_path / "k6-export.json"  # the script writes summary.json itself
        run = subprocess.run(
            [shutil.which("k6"), "run", "-q", "--summary-export", str(summary), "loadtest.js"],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=tmp_path,
            env=k6_process_environment(str(tmp_path)),
        )
        metrics = json.loads(summary.read_text())["metrics"]
        assert metrics.get("iterations", {}).get("count", 0) >= 2, (metrics, run.stderr[-1500:])
        assert metrics["grpc_failed"]["value"] == 0
    finally:
        server.stop(grace=None)


def test_verify_suggests_a_stream_when_a_single_call_ends_in_internal():
    from perfagent.runner.validator import _attach_session_errors
    from perfagent.verify_help import suggest_fixes

    unary = {"name": "Stream prices", "path": f"/{SERVICE}/StreamPrices", "kind": "grpc", "grpc": {"port": 8011}}
    journeys = [{"name": "trade", "requests": [{"kind": "grpc", "name": "Stream prices", "ok": False}], "checks": []}]
    stderr = 'time="x" level=error msg="[FAIL][VU 1] gRPC Stream prices status Internal " source=console\n'
    _attach_session_errors(journeys, stderr)
    assert journeys[0]["requests"][0]["error"] == "status Internal"
    fix = suggest_fixes(journeys, _model(("Trade", [unary])))[0]["requests"][0]["fix"]
    assert "set the step's call type to match" in fix["detail"]


def test_review_checks_values_used_in_stream_messages():
    from perfagent.planner.review import review_plan

    unknown = _grpc(CLIENT, messages=[{"symbol": "${nowhere}"}])
    findings = [f for f in review_plan(_model(("Trade", [unknown]))) if "nowhere" in f.message]
    assert findings and findings[0].step == 0 and findings[0].field == "gRPC message 1.symbol"
    # A value saved by an earlier stream is known.
    assert not [
        f for f in review_plan(_model(("Trade", [SERVER, CLIENT]))) if "${sym}" in f.message or "sym" in f.message
    ]
