"""gRPC steps with a .proto file, for services without server reflection."""

from __future__ import annotations

import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from perfagent.contracts.load_model import LoadModel
from perfagent.contracts.script_files import (
    MAX_PROTO_BYTES,
    check_proto,
    embed_lines,
    proto_filename,
    side_files,
    write_side_files,
)
from perfagent.generator import render
from perfagent.planner.review import review_plan
from perfagent.practice_api.grpc_prices import METHOD, PRICES_PROTO

STEP = {
    "name": "Get price",
    "path": METHOD,
    "kind": "grpc",
    "grpc": {
        "message": {"symbol": "AAA"},
        "port": 8011,
        "proto": PRICES_PROTO,
        "expect": {"kind": "json_field", "path": "symbol", "value": "AAA"},
    },
}
STAGES = {"stages": [{"duration_seconds": 10, "target_users": 1}]}


def _model(*steps, base="http://localhost:8010") -> LoadModel:
    return LoadModel.model_validate(
        {"target_base_url": base, "scenarios": [{"name": "Trade", "steps": list(steps)}], "load_profile": STAGES}
    )


def _with_proto(text: str, **step) -> dict:
    return {**STEP, **step, "grpc": {**STEP["grpc"], "proto": text}}


# ---------- checking the file ----------


def test_practice_proto_passes_and_round_trips():
    model = _model(STEP)
    assert model.scenarios[0].steps[0].grpc.proto == PRICES_PROTO
    assert LoadModel.model_validate(model.model_dump()) == model
    # Without a file nothing new is stored, so older plans keep their shape.
    plain = {**STEP, "grpc": {k: v for k, v in STEP["grpc"].items() if k != "proto"}}
    assert "proto" not in _model(plain).model_dump()["scenarios"][0]["steps"][0]["grpc"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("hello there", "does not look like a .proto file"),
        (PRICES_PROTO.replace("perfagent.practice.v1;", "shop.v2;"), "has package shop.v2"),
        (PRICES_PROTO.replace("package perfagent.practice.v1;", ""), "has no package"),
        (PRICES_PROTO.replace("service Prices", "service Quotes"), "has no service Prices"),
        (PRICES_PROTO.replace("rpc GetPrice", "rpc GetQuote"), "has no method GetPrice"),
        (
            PRICES_PROTO.replace("GetPrice (PriceRequest)", "GetPrice (stream PriceRequest)"),
            "is a client stream in the .proto",
        ),
        (
            PRICES_PROTO.replace("returns (PriceReply);", "returns (stream PriceReply);", 1),
            "is a server stream in the .proto",
        ),
        (PRICES_PROTO.replace("package", 'import "shop/common.proto";\npackage'), "imports 'shop/common.proto'"),
        ('import "google/protobuf/empty.proto";\n' + PRICES_PROTO, "must start with its syntax line"),
        (PRICES_PROTO + "//" + "x" * MAX_PROTO_BYTES, "at most 256 KB"),
    ],
)
def test_bad_proto_files_are_explained(text, message):
    with pytest.raises(ValidationError, match=message):
        _model(_with_proto(text))


def test_proto_checks_ignore_comments_and_options():
    text = PRICES_PROTO.replace(
        "rpc GetPrice (PriceRequest) returns (PriceReply);",
        "// rpc GetPrice (stream PriceRequest) returns (PriceReply);\n"
        "  rpc GetPrice (PriceRequest) returns (PriceReply) { option deprecated = false; }\n"
        "  /* service Other {} */",
    )
    text = text.replace(
        'syntax = "proto3";', '// Prices\nsyntax = "proto3";\nimport "google/protobuf/timestamp.proto";'
    )
    check_proto(text, METHOD, "Get price")


def test_a_test_uses_at_most_five_proto_files():
    steps = [_with_proto(PRICES_PROTO + f"// copy {n}\n", name=f"Price {n}") for n in range(6)]
    with pytest.raises(ValidationError, match="at most 5 different"):
        _model(*steps)


# ---------- carrying the file in the script ----------


def test_script_loads_the_file_and_carries_it():
    script = render(_model(STEP, {**STEP, "name": "Again"}), "k6")[1]
    name = proto_filename(PRICES_PROTO)
    assert script.count(f'.load(null, "{name}");') == 2
    assert "reflect: false" in script and "reflect: true" not in script
    # Two steps with the same file carry it once.
    assert side_files(script) == {name: PRICES_PROTO}
    assert script.count("// perfagent-file ") == 1


def test_steps_without_a_file_still_use_reflection():
    plain = {**STEP, "grpc": {k: v for k, v in STEP["grpc"].items() if k != "proto"}}
    script = render(_model(plain), "k6")[1]
    assert "reflect: true" in script and ".load(" not in script and "perfagent-file" not in script


def test_side_files_ignore_tampered_and_odd_lines(tmp_path):
    name = proto_filename(PRICES_PROTO)
    good = embed_lines({name: PRICES_PROTO})
    other = proto_filename("syntax = 'x';")
    forged = good.replace(name, other)
    script = "export default function () {}\n" + forged + "// perfagent-file ../evil.proto aGVsbG8=\n"
    assert side_files(script) == {}
    assert write_side_files(tmp_path, "x\n" + good) == [name]
    assert (tmp_path / name).read_text() == PRICES_PROTO
    assert sorted(p.name for p in tmp_path.iterdir()) == [name]


def test_review_note_about_reflection_only_without_a_file():
    plain = {**STEP, "grpc": {k: v for k, v in STEP["grpc"].items() if k != "proto"}}
    codes = lambda model: {f.code for f in review_plan(model)}  # noqa: E731
    assert "grpc_reflection" in codes(_model(plain))
    assert "grpc_reflection" not in codes(_model(STEP))


def test_practice_shop_serves_the_proto_file():
    from perfagent.practice_api import app as practice

    with TestClient(practice.app) as client:
        answer = client.get("/practice/prices.proto")
    assert answer.status_code == 200 and answer.text == PRICES_PROTO


# ---------- the Git export ----------


def test_git_export_writes_and_removes_proto_files(tmp_path):
    from perfagent.gitexport.framework import build_framework

    name = proto_filename(PRICES_PROTO)
    first = build_framework(
        tmp_path, framework_name="perf", test_name="prices", model=_model(STEP), plan_id="p1", script_id="s1"
    )
    folder = tmp_path / "perf" / "tests" / "prices"
    assert (folder / name).read_text() == PRICES_PROTO
    assert side_files((folder / "loadtest.js").read_text()) == {name: PRICES_PROTO}
    assert any(path.endswith(name) for path in first.files)

    plain = _model({**STEP, "grpc": {k: v for k, v in STEP["grpc"].items() if k != "proto"}})
    second = build_framework(
        tmp_path, framework_name="perf", test_name="prices", model=plain, plan_id="p1", script_id="s2"
    )
    assert not (folder / name).exists()
    assert any(path.endswith(name) for path in second.files)


# ---------- real runs ----------


def _practice_without_reflection():
    pytest.importorskip("grpc")
    from perfagent.practice_api.grpc_prices import build_server

    return build_server(0, reflection=False)


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_verify_calls_a_service_without_reflection():
    from perfagent.runner.validator import preflight_script, validate_script

    server, port = _practice_without_reflection()
    server.start()
    try:
        step = {**STEP, "grpc": {**STEP["grpc"], "port": port}}
        script = render(_model(step, base=f"http://127.0.0.1:{port}"), "k6")[1]
        assert validate_script(script)["ok"]
        result = preflight_script(script, timeout=90)
        assert result["all_ok"], result
        checks = {check["name"]: check["ok"] for check in result["journeys"][0]["checks"]}
        assert checks == {"Get price status OK": True, "Get price reply symbol = AAA": True}

        # The same service with reflection asked for fails, which shows the file did the work.
        plain = {**step, "grpc": {k: v for k, v in step["grpc"].items() if k != "proto"}}
        without = preflight_script(render(_model(plain, base=f"http://127.0.0.1:{port}"), "k6")[1], timeout=90)
        assert not without["all_ok"]
    finally:
        server.stop(grace=None)


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_k6_reads_google_standard_types(tmp_path):
    text = PRICES_PROTO.replace(
        'syntax = "proto3";', 'syntax = "proto3";\nimport "google/protobuf/timestamp.proto";'
    ).replace("double price = 2;", "double price = 2;\n  google.protobuf.Timestamp at = 3;")
    script = render(_model(_with_proto(text)), "k6")[1]
    (tmp_path / "loadtest.js").write_text(script)
    write_side_files(tmp_path, script)
    result = subprocess.run(
        [shutil.which("k6"), "inspect", "loadtest.js"], capture_output=True, text=True, timeout=60, cwd=tmp_path
    )
    assert result.returncode == 0, result.stderr
