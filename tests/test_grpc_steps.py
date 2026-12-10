"""gRPC steps: unary k6/net/grpc calls beside HTTP steps, with their own pass rules."""

from __future__ import annotations

import json
import shutil
import socket
import subprocess

import pytest
from pydantic import ValidationError

from perfagent.analyzer.report import render_report_html
from perfagent.analyzer.rule_library import rule_label
from perfagent.analyzer.verdict import evaluate, evaluate_k6_summary, threshold_label
from perfagent.contracts.load_model import LoadModel, Step
from perfagent.generator import render
from perfagent.generator.k6_renderer import grpc_status_js
from perfagent.runner.admission import admission_checks
from perfagent.stats.aggregator import Aggregator

GRPC_STEP = {
    "name": "Get price",
    "path": "/perfagent.practice.v1.Prices/GetPrice",
    "kind": "grpc",
    "grpc": {
        "message": {"symbol": "AAA"},
        "metadata": {"x-team": "qa"},
        "port": 8011,
        "expect": {"kind": "json_field", "path": "symbol", "value": "AAA"},
    },
}
BASE = {
    "target_base_url": "http://localhost:8010",
    "scenarios": [{"name": "Trade", "steps": [{"name": "List", "path": "/products"}, GRPC_STEP]}],
    "load_profile": {"stages": [{"duration_seconds": 30, "target_users": 2}]},
}
RULES = [
    {"metric": "grpc_p95_ms", "op": "<", "value": 300, "step": "Get price"},
    {"metric": "grpc_error_rate", "op": "<", "value": 0.01},
]


def _model(**over) -> LoadModel:
    return LoadModel.model_validate({**BASE, "thresholds": RULES, **over})


def _point(metric: str, value, **tags) -> dict:
    return {"type": "Point", "metric": metric, "data": {"time": "2026-01-01T00:00:00Z", "value": value, "tags": tags}}


def _with_step(**changes) -> dict:
    step = {**GRPC_STEP, **changes}
    return {**BASE, "scenarios": [{"name": "Trade", "steps": [step]}], "thresholds": []}


# ---------- the plan ----------


def test_grpc_step_round_trips_without_defaults():
    model = _model()
    step = model.scenarios[0].steps[1]
    assert step.kind == "grpc" and not step.is_http and step.planned_requests == 0
    dumped = step.model_dump()
    assert dumped["grpc"] == {
        "message": {"symbol": "AAA"},
        "metadata": {"x-team": "qa"},
        "port": 8011,
        "expect": {"kind": "json_field", "path": "symbol", "value": "AAA"},
    }
    # An HTTP step keeps its old shape, so stored plans and their IDs do not change.
    assert "grpc" not in model.scenarios[0].steps[0].model_dump()
    assert LoadModel.model_validate(model.model_dump()) == model


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"path": "/GetPrice"}, "package.Service/Method"),
        ({"path": "/perfagent.Prices/Get/Price"}, "package.Service/Method"),
        ({"body": {"a": 1}}, "only has a method"),
        ({"headers": {"X": "1"}}, "only has a method"),
        ({"assertions": [{"kind": "status", "op": "eq", "value": "200"}]}, "only has a method"),
        ({"grpc": None}, "needs its call settings"),
        ({"name": "Get, price"}, "commas"),
        ({"grpc": {"metadata": {"Bad Key": "x"}}}, "lowercase"),
        ({"grpc": {"metadata": {"grpc-timeout": "1"}}}, "lowercase"),
        ({"grpc": {"expect": {"kind": "contains", "value": "x"}}}, "reply field"),
        ({"grpc": {"port": 70000}}, "less than or equal"),
        ({"grpc": {"expect_status": "NOPE"}}, "Input should be"),
    ],
)
def test_grpc_step_rejects_bad_settings(changes, message):
    with pytest.raises(ValidationError, match=message):
        LoadModel.model_validate(_with_step(**changes))


def test_only_grpc_steps_carry_grpc_settings():
    with pytest.raises(ValidationError, match="only it has them"):
        Step(name="List", path="/products", grpc={})
    with pytest.raises(ValidationError, match="WebSocket"):
        Step(name="Call", path="/a.B/C", kind="grpc", grpc={}, ws={})


def test_grpc_rules_follow_their_steps():
    with pytest.raises(ValidationError, match="need a gRPC step"):
        LoadModel.model_validate(
            {**BASE, "scenarios": [{"name": "T", "steps": [{"name": "L", "path": "/"}]}], "thresholds": RULES}
        )
    with pytest.raises(ValidationError, match="not a gRPC step"):
        _model(thresholds=[{"metric": "grpc_p95_ms", "op": "<", "value": 300, "step": "List"}])
    with pytest.raises(ValidationError, match="is a gRPC step; use call time or failed calls"):
        _model(thresholds=[{"metric": "p95_ms", "op": "<", "value": 300, "step": "Get price"}])
    with pytest.raises(ValidationError, match="whole test or one gRPC step"):
        _model(thresholds=[{"metric": "grpc_p95_ms", "op": "<", "value": 300, "journey": "Trade"}])
    with pytest.raises(ValidationError, match="between 0 and 1|0 and 1"):
        _model(thresholds=[{"metric": "grpc_error_rate", "op": "<", "value": 5}])
    with pytest.raises(ValidationError, match="Two steps are named"):
        LoadModel.model_validate(
            {
                **BASE,
                "scenarios": [{"name": "T", "steps": [{"name": "Get price", "path": "/"}, GRPC_STEP]}],
                "thresholds": [],
            }
        )
    with pytest.raises(ValidationError, match="request-rate target"):
        _model(load_profile={**BASE["load_profile"], "target_request_rate": 5})


# ---------- the script ----------


def test_k6_script_calls_through_reflection():
    script = render(_model(), "k6")[1]
    assert "import grpc from 'k6/net/grpc';" in script
    assert "const grpcClient0 = new grpc.Client();" in script
    assert "perfagentGrpcAddress(8011), { plaintext: !GRPC_TLS, reflect: true" in script
    assert 'grpcClient0.invoke("perfagent.practice.v1.Prices/GetPrice", {"symbol": "AAA"}' in script
    assert 'metadata: { "x-team": "qa" }' in script
    assert "r.status === grpc.StatusOK" in script
    assert 'perfagentGrpcMatch(r.message, "symbol", "AAA")' in script
    assert "\"grpc_req_duration{name:Get price}\": ['p(95)<300']" in script
    assert "'grpc_failed': ['rate<0.01']" in script
    # A plan without gRPC steps gets none of this.
    plain = render(
        LoadModel.model_validate({**BASE, "scenarios": [{"name": "T", "steps": [{"name": "L", "path": "/"}]}]}), "k6"
    )[1]
    assert "k6/net/grpc" not in plain


def test_grpc_status_names_map_to_k6_constants():
    assert grpc_status_js("OK") == "grpc.StatusOK"
    assert grpc_status_js("NOT_FOUND") == "grpc.StatusNotFound"
    assert grpc_status_js("DEADLINE_EXCEEDED") == "grpc.StatusDeadlineExceeded"


def test_other_engines_and_managed_runs_refuse_grpc():
    for tool in ("locust", "jmeter", "gatling"):
        with pytest.raises(ValueError, match="gRPC steps are only supported in k6"):
            render(_model(), tool)
    assert any(
        c["name"] == "gRPC steps" and not c["ok"]
        for c in admission_checks(_model(), {}, [], max_vus=10, max_seconds=60, max_requests_per_second=5)
    )


# ---------- results and rules ----------


def _aggregate() -> dict:
    agg = Aggregator()
    for line in [
        _point("http_reqs", 1, name="List", status="200"),
        _point("http_req_duration", 20, name="List", status="200"),
        _point("grpc_req_duration", 12, name="Get price"),
        _point("grpc_failed", 0, name="Get price", pa_grpc="1"),
        _point("errors", 0, name="Get price", pa_grpc="1"),
        _point("grpc_req_duration", 40, name="Get price"),
        _point("grpc_failed", 1, name="Get price", pa_grpc="1"),
        _point("errors", 1, name="Get price", pa_grpc="1"),
    ]:
        agg.add_point(line)
    return agg.snapshot()


def test_aggregator_keeps_grpc_calls_apart():
    snap = _aggregate()
    row = snap["per_grpc"][0]
    assert row["step"] == "Get price" and row["calls"] == 2 and row["failed"] == 1 and row["error_rate"] == 0.5
    assert row["p95_ms"] is not None
    # One failed call out of one HTTP request and two calls.
    assert snap["error_rate"] == pytest.approx(1 / 3, abs=1e-3)


def test_verdict_from_snapshot_and_from_k6_summary():
    snap = _aggregate()
    checks = {c["metric"]: c for c in evaluate(_model(), snap)["checks"]}
    assert checks["grpc_error_rate"]["actual"] == 0.5 and checks["grpc_error_rate"]["passed"] is False
    assert checks["grpc_p95_ms"]["step"] == "Get price"
    summary = {
        "grpc_req_duration{name:Get price}": {"values": {"p(95)": 30.0}, "thresholds": {"p(95)<300": {"ok": True}}},
        "grpc_failed": {"values": {"rate": 0.0, "passes": 0, "fails": 10}, "thresholds": {"rate<0.01": {"ok": True}}},
    }
    result = {c["metric"]: c for c in evaluate_k6_summary(summary)["checks"]}
    assert result["grpc_p95_ms"]["actual"] == 30.0 and result["grpc_p95_ms"]["step"] == "Get price"
    assert result["grpc_error_rate"]["passed"] is True


def test_labels_and_report_section():
    assert threshold_label({"metric": "grpc_p95_ms", "step": "Get price"}) == "gRPC call p95 for gRPC step 'Get price'"
    assert threshold_label({"metric": "grpc_error_rate"}) == "Failed gRPC calls"
    assert "failed gRPC calls < 1%" in rule_label({"metric": "grpc_error_rate", "op": "<", "value": 0.01})
    from perfagent.analyzer.narrator import Narrative

    narrative = Narrative(headline="ok", summary="ok", findings=[], recommendations=[])
    html = render_report_html(
        snapshot=_aggregate(), target="http://localhost:8010", tool="k6", verdict={"checks": []}, narrative=narrative
    )
    assert 'id="grpc"' in html and "Get price" in html


# ---------- Verify and preflight ----------


def test_verify_lists_grpc_call_as_its_own_row(tmp_path):
    from perfagent.runner.validator import _verification_results
    from perfagent.verify_help import suggest_fixes

    group = "::verify__trade"
    points = [
        ("http_reqs", 1, {"group": group, "name": "List", "status": "200", "method": "GET"}),
        ("grpc_req_duration", 7.5, {"group": group, "name": "Get price"}),
        ("checks", 1, {"group": group, "check": "Get price status OK"}),
        ("grpc_failed", 0, {"group": group, "name": "Get price", "pa_grpc": "1"}),
        ("checks", 1, {"group": group, "check": "Journey completed"}),
    ]
    path = tmp_path / "metrics.json"
    path.write_text(
        "\n".join(
            json.dumps({"type": "Point", "metric": m, "data": {"time": "t", "value": v, "tags": t}})
            for m, v, t in points
        )
    )
    journey = suggest_fixes(_verification_results(path), _model())[0]
    call = journey["requests"][1]
    assert call["kind"] == "grpc" and call["ok"] is True and call["duration_ms"] == 7.5
    assert call["step"] == {"method": "gRPC", "path": "/perfagent.practice.v1.Prices/GetPrice"}
    assert journey["ok"] is True


def test_preflight_probes_the_grpc_port():
    from perfagent.preflight import _grpc_port_probe

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    try:
        step = (
            _model()
            .scenarios[0]
            .steps[1]
            .model_copy(update={"grpc": _model().scenarios[0].steps[1].grpc.model_copy(update={"port": port})})
        )
        assert _grpc_port_probe("http://127.0.0.1:1", step, 2)["ok"] is True
    finally:
        listener.close()
    closed = _grpc_port_probe("http://127.0.0.1:1", step, 1)
    assert closed["ok"] is False and str(port) in closed["error"]


def test_review_notes_reflection():
    from perfagent.planner.review import review_plan

    codes = [f.code for f in review_plan(_model())]
    assert "grpc_reflection" in codes


# ---------- practice service ----------


def test_practice_grpc_service_answers_and_reflects():
    grpc = pytest.importorskip("grpc")
    pytest.importorskip("grpc_reflection")
    from perfagent.practice_api.grpc_prices import METHOD, _descriptors, build_server

    _, request_cls, reply_cls = _descriptors()
    server, port = build_server(0)
    server.start()
    try:
        with grpc.insecure_channel(f"127.0.0.1:{port}") as channel:
            call = channel.unary_unary(
                METHOD, request_serializer=request_cls.SerializeToString, response_deserializer=reply_cls.FromString
            )
            reply = call(request_cls(symbol="AAA"), timeout=5)
            assert reply.symbol == "AAA" and 90 <= reply.price <= 110
            with pytest.raises(grpc.RpcError) as missing:
                call(request_cls(symbol="MISSING"), timeout=5)
            assert missing.value.code() == grpc.StatusCode.NOT_FOUND
            from grpc_reflection.v1alpha import reflection_pb2, reflection_pb2_grpc

            stub = reflection_pb2_grpc.ServerReflectionStub(channel)
            answer = next(stub.ServerReflectionInfo(iter([reflection_pb2.ServerReflectionRequest(list_services="")])))
            names = [s.name for s in answer.list_services_response.service]
            assert "perfagent.practice.v1.Prices" in names
    finally:
        server.stop(grace=None)


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_k6_inspect_grpc_script(tmp_path):
    script = tmp_path / "grpc.js"
    script.write_text(render(_model(), "k6")[1])
    result = subprocess.run(
        [shutil.which("k6"), "inspect", str(script)], capture_output=True, text=True, timeout=60, cwd=tmp_path
    )
    assert result.returncode == 0, result.stderr
    assert "grpc_req_duration{name:Get price}" in json.loads(result.stdout)["thresholds"]


def test_practice_grpc_service_answers_reflection_v1_too():
    """Current k6 asks for grpc.reflection.v1; grpcio-reflection only registers v1alpha by itself."""
    grpc = pytest.importorskip("grpc")
    pytest.importorskip("grpc_reflection")
    from grpc_reflection.v1alpha import reflection_pb2

    from perfagent.practice_api.grpc_prices import build_server

    server, port = build_server(0)
    server.start()
    try:
        with grpc.insecure_channel(f"127.0.0.1:{port}") as channel:
            for service in ("grpc.reflection.v1.ServerReflection", "grpc.reflection.v1alpha.ServerReflection"):
                call = channel.stream_stream(
                    f"/{service}/ServerReflectionInfo",
                    request_serializer=reflection_pb2.ServerReflectionRequest.SerializeToString,
                    response_deserializer=reflection_pb2.ServerReflectionResponse.FromString,
                )
                listed = next(call(iter([reflection_pb2.ServerReflectionRequest(list_services="")]), timeout=5))
                names = [item.name for item in listed.list_services_response.service]
                assert names == ["perfagent.practice.v1.Prices"], service
                # k6 looks up every listed service; each must resolve.
                for name in names:
                    request = reflection_pb2.ServerReflectionRequest(file_containing_symbol=name)
                    answer = next(call(iter([request]), timeout=5))
                    assert answer.file_descriptor_response.file_descriptor_proto, (service, name)
    finally:
        server.stop(grace=None)


def test_verify_shows_why_a_grpc_call_failed():
    from perfagent.runner.validator import _attach_session_errors
    from perfagent.verify_help import suggest_fixes

    journeys = [{"name": "trade", "requests": [{"kind": "grpc", "name": "Get price", "ok": False}], "checks": []}]
    stderr = (
        'time="2026-12-10T14:59:32+05:30" level=error msg="[FAIL][VU 1] gRPC Get price status none GoError: '
        "can't list services: rpc error: code = Unimplemented desc = unknown service "
        'grpc.reflection.v1.ServerReflection" source=console\n'
    )
    _attach_session_errors(journeys, stderr)
    row = journeys[0]["requests"][0]
    assert row["error"].startswith("GoError: can't list services") and "source=" not in row["error"]
    fix = suggest_fixes(journeys, _model())[0]["requests"][0]["fix"]
    assert "reflection" in fix["detail"] and "k6 said:" in fix["detail"]
