"""QA 22 Dec 2026, batch 3: exports, imports and CI (G-1 to G-14, E-6).

Every test builds its inputs in memory or under tmp_path; nothing touches the .env database
or the network.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import xml.dom.minidom
from urllib.parse import unquote

import pytest
import yaml

from perfagent.contracts.load_model import LoadModel
from perfagent.generator import render
from perfagent.gitexport.framework import build_framework

SIGN_IN = {
    "kind": "sign_in",
    "url": "/auth/login",
    "fields": {"email": "${email}", "password": "${env:PERF_FILL_SHOP_PASSWORD}"},
}


def _plan(**extra) -> LoadModel:
    base = {
        "test_name": "Shop",
        "target_base_url": "http://127.0.0.1:8010",
        "scenarios": [
            {
                "name": "Catalog",
                "steps": [
                    {
                        "name": "list products",
                        "path": "/products",
                        "assertions": [
                            {"kind": "status", "op": "lt", "value": "400"},
                            {"kind": "json_path", "op": "exists", "path": "items"},
                        ],
                    },
                    {
                        "name": "add item",
                        "method": "POST",
                        "path": "/cart",
                        "body": {"sku": "A1"},
                        "assertions": [{"kind": "status", "op": "eq", "value": "201"}],
                    },
                ],
            }
        ],
        "load_profile": {"stages": [{"duration_seconds": 30, "target_users": 3}]},
    }
    base.update(extra)
    return LoadModel.model_validate(base)


def _export(tmp_path, model, **kwargs):
    args = dict(framework_name="perf", test_name="shop", model=model, plan_id="p" * 32, script_id="s" * 32)
    args.update(kwargs)
    return build_framework(tmp_path, **args)


# ---------------------------------------------------------------- G-1


def test_g1_sign_in_rate_renders_the_same_after_a_json_round_trip():
    model = _plan(auth=SIGN_IN, data_file={"filename": "users.csv", "fields": ["email"], "row_count": 5})
    assert model.auth.rate_per_second == 5  # the default, an int before any JSON round trip
    reloaded = LoadModel.model_validate_json(model.model_dump_json())
    assert render(model, "k6")[1] == render(reloaded, "k6")[1]
    assert "const PERFAGENT_SIGN_IN_RATE = 5;" in render(reloaded, "k6")[1]
    fractional = LoadModel.model_validate_json(
        model.model_copy(update={"auth": model.auth.model_copy(update={"rate_per_second": 2.5})}).model_dump_json()
    )
    assert "const PERFAGENT_SIGN_IN_RATE = 2.5;" in render(fractional, "k6")[1]


# ---------------------------------------------------------------- G-2


def test_g2_env_columns_of_made_rows_are_required_ci_secrets(tmp_path):
    from tests.test_data_export import generated_model

    result = _export(tmp_path, generated_model(), ci=["github", "azure", "jenkins", "gitlab"])
    assert "PERF_FILL_PASSWORD" in result.required_secrets
    meta = json.loads((tmp_path / "perf/tests/shop/test.json").read_text())
    assert "PERF_FILL_PASSWORD" in meta["required_secrets"]
    workflow = (tmp_path / ".github/workflows/perf-perf.yml").read_text()
    assert "PERF_FILL_PASSWORD: ${{ secrets.PERF_FILL_PASSWORD }}" in workflow
    assert "PERF_FILL_PASSWORD: $(PERF_FILL_PASSWORD)" in (tmp_path / "perf/ci/azure-pipelines.yml").read_text()
    assert "credentialsId: 'PERF_FILL_PASSWORD'" in (tmp_path / "perf/ci/Jenkinsfile").read_text()
    assert "PERF_FILL_PASSWORD" in (tmp_path / "perf/ci/gitlab-ci.yml").read_text()
    assert "`PERF_FILL_PASSWORD`" in (tmp_path / "perf/README.md").read_text()
    script = (tmp_path / "perf/tests/shop/loadtest.js").read_text()
    assert "'PERF_FILL_PASSWORD'" in script.split("const REQUIRED_SECRETS = [", 1)[1].split("]", 1)[0]


def test_g2_an_env_column_value_set_here_never_ships(tmp_path, monkeypatch):
    from perfagent.gitexport.framework import ExportError
    from tests.test_data_export import generated_model

    monkeypatch.setenv("PERF_FILL_PASSWORD", "Real-Password-42")
    model = generated_model()
    model.scenarios[0].steps[0].path = "/login?hint=Real-Password-42"
    with pytest.raises(ExportError, match="secret or data value"):
        _export(tmp_path, model)


# ---------------------------------------------------------------- G-3


def _status_tests(jmx: str) -> list[tuple[str, str, bool]]:
    """(test string, test_type, assume_success) for each status ResponseAssertion."""
    dom = xml.dom.minidom.parseString(jmx)
    out = []
    for node in dom.getElementsByTagName("ResponseAssertion"):
        props = {p.getAttribute("name"): p for p in node.getElementsByTagName("*")}
        field = props["Assertion.test_field"].firstChild.data
        if field != "Assertion.response_code":
            continue
        out.append(
            (
                props["0"].firstChild.data,
                props["Assertion.test_type"].firstChild.data,
                props.get("Assertion.assume_success") is not None
                and props["Assertion.assume_success"].firstChild.data == "true",
            )
        )
    return out


def _codes(pattern: str) -> set[int]:
    return {code for code in range(100, 600) if re.fullmatch(pattern, str(code))}


def test_g3_jmeter_status_checks_keep_their_comparison():
    model = _plan()
    model.scenarios[0].steps[1].assertions[0].op = "ne"
    model.scenarios[0].steps.append(
        model.scenarios[0]
        .steps[0]
        .model_copy(
            update={
                "name": "missing",
                "assertions": [
                    model.scenarios[0].steps[0].assertions[0].model_copy(update={"op": "eq", "value": "404"}),
                    model.scenarios[0].steps[0].assertions[0].model_copy(update={"op": "gt", "value": "199"}),
                ],
            }
        )
    )
    tests = _status_tests(render(model, "jmeter")[1])
    lt, ne, eq404, gt = tests
    assert lt[1] == "1" and _codes(lt[0]) == set(range(100, 400))  # matches: a whole-code regex
    assert ne[1] == "12" and ne[0] == "201"  # equals + not
    assert eq404 == ("404", "8", True)  # a 4xx expected: JMeter must not fail it on its own
    assert gt[1] == "1" and _codes(gt[0]) == set(range(200, 600))


def test_g3_jmeter_json_checks_never_change_meaning():
    model = _plan()
    model.scenarios[0].steps[0].assertions.append(
        model.scenarios[0].steps[0].assertions[1].model_copy(update={"op": "gt", "path": "total", "value": "0"})
    )
    jmx = render(model, "jmeter")[1]
    # exists: the field name is in the body; a numeric comparison cannot be a text check and is listed.
    assert 'testname="items exists"' in jmx and "&quot;items&quot;" in jmx
    assert "total gt 0" in jmx and "not translated" in jmx
    assert 'testname="contains 0"' not in jmx


def test_g3_gatling_checks_keep_their_comparison():
    model = _plan()
    model.scenarios[0].steps[0].assertions.append(
        model.scenarios[0].steps[0].assertions[1].model_copy(update={"op": "eq", "path": "count", "value": "3"})
    )
    scala = render(model, "gatling")[1]
    assert "status.lt(400)" in scala
    assert "status.is(400)" not in scala
    assert 'jsonPath("$.items").exists' in scala
    assert 'jsonPath("$.items").is("")' not in scala
    assert 'jsonPath("$.count").is("3")' in scala
    assert "status.is(201)" in scala
    # An explicit status check replaces the default range, so a 404 check can pass.
    add_item = scala.split('http("add item")', 1)[1].split("exec(http(", 1)[0]
    assert "status.in(200 to 399)" not in add_item


# ---------------------------------------------------------------- G-4, G-10


def test_g4_gitlab_job_can_run_python_for_made_rows(tmp_path):
    _export(tmp_path, _plan(), ci=["gitlab"])
    text = (tmp_path / "perf/ci/gitlab-ci.yml").read_text()
    job = yaml.safe_load(text)["perf-perf"]
    assert job["image"]["name"].startswith("grafana/k6:")
    assert job["image"]["docker"]["user"] == "root"  # apk needs root; the k6 image runs as user k6
    script = "\n".join(job["before_script"] + job["script"])
    assert "apk add --no-cache python3" in script
    assert script.index("apk add") < script.index("run-tests.sh")


def test_g10_run_tag_reads_jenkins_and_gitlab_run_numbers(monkeypatch):
    from perfagent.data.generate import run_tag

    for name in ("PERFAGENT_RUN_TAG", "GITHUB_RUN_ID", "BUILD_BUILDID", "CI_PIPELINE_ID", "BUILD_NUMBER"):
        monkeypatch.delenv(name, raising=False)
    assert run_tag() == "local"
    monkeypatch.setenv("BUILD_NUMBER", "333")
    assert run_tag() == "333"
    monkeypatch.setenv("CI_PIPELINE_ID", "444")
    assert run_tag() == "444"
    monkeypatch.setenv("PERFAGENT_RUN_TAG", "abc")
    assert run_tag() == "abc"


# ---------------------------------------------------------------- G-5


@pytest.mark.parametrize(
    "content",
    [
        '{"log":[1]}',
        "[1, 2]",
        '{"log":{"entries":[{"request":"x"}]}}',
        '{"log":{"entries":[{"request":{"method":"GET","url":5}}]}}',
        '{"log":{"entries":[{"request":{"method":"GET","url":"https://a.test/x"},"response":"x"}]}}',
        '{"log":{"entries":[{"request":{"method":5,"url":"https://a.test/x"},"response":{"content":"x"}}]}}',
    ],
)
def test_g5_wrong_typed_har_is_a_clear_import_error(content):
    from perfagent.importers.endpoints import ImportError_, import_endpoints

    try:
        result = import_endpoints("rec.har", content)
    except ImportError_ as error:
        assert str(error)
    else:  # a usable request survived the bad fields
        assert [e.path for e in result.endpoints] == ["/x"]
        assert all(e.method in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS") for e in result.endpoints)


def test_g5_openapi_with_wrong_typed_responses_is_not_a_crash():
    from perfagent.importers.endpoints import ImportError_, import_endpoints

    spec = {"openapi": "3.0.0", "info": {}, "paths": {"/a": {"get": {"responses": [1]}}}}
    try:
        result = import_endpoints("api.json", json.dumps(spec))
    except ImportError_ as error:
        assert str(error)
    else:
        assert [e.path for e in result.endpoints] == ["/a"]


def test_g5_any_unexpected_shape_becomes_an_import_error(monkeypatch):
    from perfagent.importers import endpoints

    def broken(_content):
        raise AttributeError("'list' object has no attribute 'get'")

    monkeypatch.setattr(endpoints, "parse_openapi", broken)
    with pytest.raises(endpoints.ImportError_, match="unexpected"):
        endpoints.import_endpoints("api.json", '{"openapi": "3.0.0", "paths": {}}')


# ---------------------------------------------------------------- G-6


def test_g6_jmx_samplers_carry_the_port_and_round_trip():
    from perfagent.importers.jmeter import parse_jmeter

    jmx = render(_plan(), "jmeter")[1]
    dom = xml.dom.minidom.parseString(jmx)
    samplers = dom.getElementsByTagName("HTTPSamplerProxy")
    assert samplers
    for sampler in samplers:
        props = {
            p.getAttribute("name"): p.firstChild.data if p.firstChild else ""
            for p in sampler.childNodes
            if p.nodeType == 1
        }
        assert props["HTTPSampler.port"] == "8010"
    test_plan_tree = dom.getElementsByTagName("TestPlan")[0].nextSibling.nextSibling
    assert all(
        child.getAttribute("name") != "HTTPSampler.port" for child in test_plan_tree.childNodes if child.nodeType == 1
    )
    assert parse_jmeter(jmx).base_url == "http://127.0.0.1:8010"


# ---------------------------------------------------------------- G-7


def _locust_globals(code: str) -> dict:
    """The constants at the top of a Locust file, without importing locust."""
    head = code.split("_TOKEN = re.compile", 1)[0]
    head = head.split("from locust import", 1)[0] + head.split("from locust.exception import StopUser", 1)[1]
    scope: dict = {}
    exec(compile(head, "locustfile", "exec"), scope)  # noqa: S102 - our own generated constants
    return scope


def test_g7_locust_sends_the_bypass_header_from_the_environment(monkeypatch):
    model = _plan(access={"bypass_header": {"name": "X-QA-Load", "env": "PERF_FILL_BOT_BYPASS"}})
    code = render(model, "locust")[1]
    assert "PERF_FILL_BOT_BYPASS" in code
    monkeypatch.setenv("PERF_FILL_BOT_BYPASS", "let-me-in")
    assert _locust_globals(code)["HEADERS"]["X-QA-Load"] == "let-me-in"


def test_g7_jmeter_and_gatling_send_the_bypass_header():
    model = _plan(access={"bypass_header": {"name": "X-QA-Load", "env": "PERF_FILL_BOT_BYPASS"}})
    jmx = render(model, "jmeter")[1]
    xml.dom.minidom.parseString(jmx)
    assert "HeaderManager" in jmx and "X-QA-Load" in jmx and "${__P(PERF_FILL_BOT_BYPASS,)}" in jmx
    scala = render(model, "gatling")[1]
    assert '.header("X-QA-Load", sys.env.getOrElse("PERF_FILL_BOT_BYPASS", ""))' in scala


def test_g7_locust_keeps_step_rules_per_step_and_lists_what_it_cannot_check():
    plan = _plan().model_dump()
    plan["scenarios"][0]["steps"][0]["tags"] = ["catalog"]
    model = _plan(
        scenarios=plan["scenarios"],
        thresholds=[
            {"metric": "p95_ms", "op": "<", "value": 800},
            {"metric": "p95_ms", "op": "<", "value": 900, "step": "list products"},
            {"metric": "p99_ms", "op": "<", "value": 1500, "tag": "catalog"},
            {"metric": "p95_ms", "op": "<", "value": 2000, "journey": "Catalog"},
        ],
    )
    code = render(model, "locust")[1]
    scope = _locust_globals(code)
    assert scope["THRESHOLDS"] == [["p95_ms", "<", 800.0, ""], ["p95_ms", "<", 900.0, "list products"]]
    skipped = scope["NOT_CHECKED"]
    assert len(skipped) == 2 and any("catalog" in s for s in skipped) and any("Catalog" in s for s in skipped)
    compile(code, "locustfile.py", "exec")


# ---------------------------------------------------------------- G-8


def test_g8_literal_secrets_in_bodies_and_queries_are_warned(tmp_path):
    model = _plan()
    model.scenarios[0].steps[1].body = {"user": "demo", "password": "Practice-123"}
    model.scenarios[0].steps[0].query_params = {"api_key": "QUERYSECRET555", "page": "1"}
    result = _export(tmp_path, model)
    joined = " ".join(result.warnings)
    assert "password" in joined and "add item" in joined
    assert "api_key" in joined and "list products" in joined
    assert "Practice-123" not in joined and "QUERYSECRET555" not in joined  # names, never values
    assert "page" not in joined.split("api_key", 1)[1].split(".", 1)[0]


def test_g8_placeholders_and_plain_fields_are_not_warned(tmp_path):
    model = _plan(data_file={"filename": "users.csv", "fields": ["email", "pw"], "row_count": 5})
    model.scenarios[0].steps[1].body = {"email": "${email}", "password": "${pw}", "author": "x", "monkey": "y"}
    result = _export(tmp_path, model, data_file=("users.csv", "email,pw\na@b.c,secret12\n"))
    assert not any("literal" in w for w in result.warnings)


# ---------------------------------------------------------------- G-9, G-13


def test_g9_g13_git_import_restores_step_secrets_and_lists_every_secret(tmp_path):
    from perfagent.gitexport.importer import _scan_test, import_test

    model = _plan(access={"bypass_header": {"name": "X-QA-Load", "env": "PERF_FILL_BOT_BYPASS"}})
    model.scenarios[0].steps[0].headers = {"Authorization": "Bearer step-secret-123"}
    _export(tmp_path, model)
    env = "PERF_HEADER_AUTHORIZATION_S1_1"
    info = _scan_test(tmp_path, "perf", tmp_path / "perf/tests/shop")
    assert info.required_secrets == ["PERF_FILL_BOT_BYPASS", env]

    imported = import_test(tmp_path, "perf", "shop", secrets={env: "Bearer real"})
    assert imported.model.scenarios[0].steps[0].headers == {"Authorization": "Bearer real"}
    assert imported.missing_secrets == []
    assert any("PERF_FILL_BOT_BYPASS" in w for w in imported.warnings)

    missing = import_test(tmp_path, "perf", "shop")
    assert missing.missing_secrets == [env]
    assert missing.model.scenarios[0].steps[0].headers == {}
    assert not any("<from environment variable" in json.dumps(s.headers) for s in missing.model.scenarios[0].steps)


# ---------------------------------------------------------------- G-11


def test_g11_reimporting_our_own_k6_script_keeps_generators():
    from perfagent.importers.k6_script import extract_plan_report

    model = _plan()
    model.scenarios[0].steps[0].path = "/products/${randomInt(1,16)}"
    model.scenarios[0].steps[1].body = {"id": "${uuid}", "at": "${timestamp}"}
    plan, _warnings, report = extract_plan_report(render(model, "k6")[1])
    steps = plan.scenarios[0].steps
    assert steps[0].path == "/products/${randomInt(1,16)}"
    assert steps[1].body == {"id": "${uuid}", "at": "${timestamp}"}


def test_g11_a_computed_path_is_reported_as_changed():
    from perfagent.importers.k6_script import extract_plan_report

    script = """
import http from 'k6/http';
export default function () {
  http.get(`http://shop.test/products/${Math.floor(Math.random() * 16) + 1}`);
}
"""
    _plan_, _warnings, report = extract_plan_report(script)
    rows = [row for row in report if row["area"] == "requests"]
    assert rows and rows[0]["status"] == "changed"
    assert "Review" in rows[0]["note"]


# ---------------------------------------------------------------- G-12


def test_g12_one_machines_part_gets_a_clear_message():
    from fastapi import HTTPException

    from perfagent.api.projects import _parse_ci_artifact
    from tests.test_ci_split_import import _part_summary

    part = _part_summary(30, 0, 120.0, 30)
    part["perfagent_evidence"].update(parts=2, histograms={"http_req_duration": {}})
    with pytest.raises(HTTPException) as error:
        _parse_ci_artifact(json.dumps(part).encode())
    assert error.value.status_code == 422
    assert "merged" in error.value.detail and "perf-results" in error.value.detail


# ---------------------------------------------------------------- G-14 (API)


def test_g14_zip_download_returns_the_export_warnings(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import perfagent.api.export_routes as routes
    from perfagent.api.app import app

    model = _plan(access={"bypass_header": {"name": "X-QA-Load", "env": "PERF_FILL_BOT_BYPASS"}})
    monkeypatch.setattr(routes, "_inherit_project", lambda script_id, body: None)
    monkeypatch.setattr(routes, "_load", lambda script_id, body: (model, "p" * 32, None))
    monkeypatch.setattr(routes.audit, "record", lambda *a, **k: None)
    response = TestClient(app).post(
        "/api/scripts/x/export/zip", json={"framework_name": "perf", "test_name": "shop", "ci": ["github"]}
    )
    assert response.status_code == 200, response.text
    warnings = json.loads(unquote(response.headers["X-Export-Warnings"]))
    assert any("PERF_FILL_BOT_BYPASS" in w for w in warnings)
    response.headers["X-Export-Warnings"].encode("ascii")


# ---------------------------------------------------------------- E-6


def test_e6_gatling_escapes_literal_el_in_plan_text():
    model = _plan()
    step = model.scenarios[0].steps[1]
    step.path = "/x/#{PWNED}/${uuid}"
    step.body = {"note": "#{PWNED}", "id": "${randomInt(1,5)}"}
    step.name = "add #{PWNED}"
    scala = render(model, "gatling")[1]
    assert "#{PWNED}" not in scala.replace("##{PWNED}", "")
    assert '.post("/x/##{PWNED}/#{randomUuid()}")' in scala
    assert "#{randomInt(1,5)}" in scala


# ---------------------------------------------------------------- k6 still runs the exported data test


@pytest.mark.skipif(not os.path.exists("/opt/homebrew/bin/k6"), reason="k6 not installed")
def test_exported_made_rows_script_still_inspects(tmp_path):
    from tests.test_data_export import generated_model

    _export(tmp_path, generated_model())
    proc = subprocess.run(
        ["/opt/homebrew/bin/k6", "inspect", "--include-system-env-vars", "tests/shop/loadtest.js"],
        cwd=tmp_path / "perf",
        env={"PATH": os.environ.get("PATH", ""), "PERF_FILL_PASSWORD": "x", "PERF_HEADER_AUTHORIZATION": "y"},
        capture_output=True,
        text=True,
        timeout=60,
    )
    # The data file is made on the runner, so inspect may fail only on the missing CSV.
    assert proc.returncode == 0 or "users.csv" in (proc.stderr + proc.stdout)
