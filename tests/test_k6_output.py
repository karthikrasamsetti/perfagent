"""Phase D1: richer k6 output.

Request timeouts, per-request and per-journey pass rules, login once in setup(),
handleSummary, journey timings, form bodies and abort-on-fail. Scripts are checked
with `k6 inspect` and, when a k6 binary is already present, run for real against a
throwaway local HTTP server (skipped otherwise; nothing is downloaded).
"""

from __future__ import annotations

import http.server
import json
import subprocess
import threading
from pathlib import Path

import pytest
from pydantic import ValidationError

from perfagent.analyzer.verdict import evaluate, evaluate_k6_summary, threshold_label
from perfagent.contracts.load_model import LoadModel, Threshold
from perfagent.generator import render
from perfagent.planner.planner import _sanitize_thresholds
from perfagent.planner.review import review_plan
from perfagent.runner.k6_binary import find_k6


def _plan(**overrides) -> dict:
    plan = {
        "target_base_url": "http://127.0.0.1:8000",
        "scenarios": [
            {
                "name": "checkout flow",
                "weight": 1,
                "think_time": {"min_seconds": 0, "max_seconds": 0.1},
                "steps": [
                    {
                        "name": "log in",
                        "method": "POST",
                        "path": "/login",
                        "body": {"username": "ada", "password": "s3cret&x"},
                        "extract": [{"var": "token", "path": "token"}],
                    },
                    {"name": "view cart", "path": "/cart"},
                    {"name": "pay", "method": "POST", "path": "/pay", "body": {"amount": 3}},
                ],
            },
            {
                "name": "browse",
                "weight": 1,
                "think_time": {"min_seconds": 0, "max_seconds": 0},
                "steps": [{"name": "products", "path": "/products"}],
            },
        ],
        "headers": {"Authorization": "Bearer ${token}"},
        "load_profile": {"stages": [{"duration_seconds": 5, "target_users": 2}]},
        "thresholds": [{"metric": "p95_ms", "op": "<", "value": 2000}],
    }
    plan.update(overrides)
    return plan


def _model(**overrides) -> LoadModel:
    return LoadModel.model_validate(_plan(**overrides))


def _k6(model: LoadModel) -> str:
    return render(model, "k6")[1]


def _login_once_plan(**overrides) -> dict:
    plan = _plan(**overrides)
    login = plan["scenarios"][0]["steps"][0]
    login["run_once"] = True
    login["body_format"] = "form"
    return plan


# ---------- backward compatibility ----------


def test_new_fields_are_left_out_of_saved_plans_until_used():
    """Older plans keep their exact serialized form (and so their fingerprint)."""
    plan = _plan()
    model = LoadModel.model_validate(plan)
    dumped = model.model_dump(mode="json")
    assert "request_timeout_seconds" not in dumped
    assert all(
        "run_once" not in step and "body_format" not in step
        for scenario in dumped["scenarios"]
        for step in scenario["steps"]
    )
    assert set(dumped["thresholds"][0]) == {"metric", "op", "value"}
    assert LoadModel.model_validate_json(model.model_dump_json()) == model

    used = _model(
        request_timeout_seconds=15,
        thresholds=[{"metric": "p95_ms", "op": "<", "value": 1, "step": "pay", "abort_on_fail": True}],
    )
    dumped = used.model_dump(mode="json")
    assert dumped["request_timeout_seconds"] == 15
    assert dumped["thresholds"][0]["step"] == "pay" and dumped["thresholds"][0]["abort_on_fail"] is True
    assert LoadModel.model_validate_json(used.model_dump_json()) == used


# ---------- 1. request timeouts ----------


def test_every_request_has_a_default_timeout_that_can_be_overridden():
    script = _k6(_model())
    assert "const REQUEST_TIMEOUT = __ENV.REQUEST_TIMEOUT || '60s';" in script
    assert script.count("timeout: REQUEST_TIMEOUT") == 4  # one per request

    script = _k6(_model(request_timeout_seconds=15))
    assert "__ENV.REQUEST_TIMEOUT || '15s'" in script


def test_request_timeout_is_bounded():
    with pytest.raises(ValidationError):
        _model(request_timeout_seconds=0)
    with pytest.raises(ValidationError):
        _model(request_timeout_seconds=601)


# ---------- 2. per-endpoint thresholds ----------


def test_per_request_and_per_journey_pass_rules():
    script = _k6(
        _model(
            thresholds=[
                {"metric": "p95_ms", "op": "<", "value": 2000},
                {"metric": "checks_rate", "op": ">", "value": 0.95},
                {"metric": "p95_ms", "op": "<", "value": 1000, "step": "view cart"},
                {"metric": "error_rate", "op": "<", "value": 0.1, "step": "pay"},
                {"metric": "checks_rate", "op": ">=", "value": 0.99, "step": "pay"},
                {"metric": "p99_ms", "op": "<", "value": 3000, "journey": "checkout flow"},
                {"metric": "error_rate", "op": "<", "value": 0.02, "journey": "checkout flow"},
            ]
        )
    )
    assert "'http_req_duration': ['p(95)<2000']," in script
    assert "'checks': ['rate>0.95']," in script
    assert "\"http_req_duration{name:view cart}\": ['p(95)<1000']," in script
    assert "\"errors{name:pay}\": ['rate<0.1']," in script
    assert "\"checks{perfagent_endpoint:pay}\": ['rate>=0.99']," in script
    assert "\"journey_duration{journey:checkout flow}\": ['p(99)<3000']," in script
    assert "\"errors{scenario:checkout_flow}\": ['rate<0.02']," in script
    # Every request is tagged with its name, including the error metric.
    assert 'tags: { name: "view cart" }' in script
    assert 'errorRate.add(res.status >= 400 || !ok, { name: "pay" });' in script


def test_pass_rule_scope_is_validated():
    with pytest.raises(ValidationError, match="one request, one journey, one tag or one page"):
        Threshold(metric="p95_ms", op="<", value=1, step="a", journey="b")
    with pytest.raises(ValidationError, match="commas or curly braces"):
        Threshold(metric="p95_ms", op="<", value=1, step="a,b")
    with pytest.raises(ValidationError, match="between 0 and 1"):
        Threshold(metric="checks_rate", op=">", value=99)


def test_review_flags_a_rule_for_a_missing_request():
    model = _model(
        thresholds=[
            {"metric": "p95_ms", "op": "<", "value": 500},
            {"metric": "error_rate", "op": "<", "value": 0.01},
            {"metric": "p95_ms", "op": "<", "value": 500, "step": "no such request"},
            {"metric": "p95_ms", "op": "<", "value": 500, "journey": "no such journey"},
        ]
    )
    codes = {(finding.severity, finding.code) for finding in review_plan(model)}
    assert ("error", "rule_unknown_request") in codes
    assert ("error", "rule_unknown_journey") in codes


def test_planner_keeps_scoped_rules_and_whole_test_defaults():
    model = _model(
        thresholds=[
            {"metric": "p95_ms", "op": "<", "value": 300, "step": "pay"},
            {"metric": "p95_ms", "op": "<", "value": 400, "step": "view cart"},
            {"metric": "p95_ms", "op": "<", "value": 400, "step": "ghost"},
            {"metric": "checks_rate", "op": ">", "value": 0.99},
        ]
    )
    rules = {(t.metric, t.step, t.journey) for t in _sanitize_thresholds(model).thresholds}
    assert ("p95_ms", "pay", "") in rules and ("p95_ms", "view cart", "") in rules
    assert ("p95_ms", "ghost", "") not in rules
    assert ("checks_rate", "", "") in rules
    # Scoped latency rules do not replace the whole-test defaults.
    assert ("p95_ms", "", "") in rules and ("error_rate", "", "") in rules


def test_k6_summary_labels_scoped_rules():
    verdict = evaluate_k6_summary(
        {
            "http_req_duration{scenario:browse}": {"p(95)": 7, "thresholds": {"p(95)<10": False}},
            "http_req_duration{name:cart,status:404}": {"avg": 5, "thresholds": {"avg<10": False}},
            "http_req_duration{name:view cart}": {"p(95)": 120.0, "thresholds": {"p(95)<1000": False}},
            "errors{name:pay}": {"rate": 0.5, "value": 0.5, "passes": 1, "thresholds": {"rate<0.1": True}},
            "journey_duration{journey:checkout flow}": {"p(99)": 80, "thresholds": {"p(99)<3000": False}},
            "checks": {"values": {"rate": 1.0}, "thresholds": {"rate>0.95": {"ok": True}}},
            "http_req_duration{expected_response:true}": {
                "avg": 1,
                "p(95)": 2,
                "thresholds": {"avg<5": False, "p(95)<9": False},
            },
        }
    )
    checks = {(c["metric"], c.get("step"), c.get("journey")): c for c in verdict["checks"]}
    assert checks[("p95_ms", "view cart", None)]["passed"] is True
    assert checks[("error_rate", "pay", None)]["passed"] is False
    assert checks[("p99_ms", None, "checkout flow")]["actual"] == 80
    assert checks[("checks_rate", None, None)]["actual"] == 1.0
    assert checks[("http_req_duration{scenario:browse} p(95)", None, None)]["actual"] == 7
    assert checks[("http_req_duration{name:cart,status:404} avg", None, None)]["actual"] == 5
    # Tag filters PerfAgent did not write keep k6's own wording.
    assert ("http_req_duration{expected_response:true} avg", None, None) in checks
    assert ("http_req_duration{expected_response:true} p(95)", None, None) in checks
    assert verdict["overall_passed"] is False
    assert threshold_label(checks[("p95_ms", "view cart", None)]) == "p95 for request 'view cart'"


def test_live_verdict_reads_request_rules_from_the_endpoint_breakdown():
    model = _model(
        thresholds=[
            {"metric": "p95_ms", "op": "<", "value": 100, "step": "view cart"},
            {"metric": "checks_rate", "op": ">", "value": 0.9},
            {"metric": "p95_ms", "op": "<", "value": 100, "journey": "browse"},
        ]
    )
    snapshot = {
        "per_endpoint": [{"name": "view cart", "p95_ms": 150.0, "requests": 4, "failed": 0}],
        "checks_total": 10,
        "checks_passed": 10,
        "latency": {},
    }
    result = evaluate(model, snapshot)
    by_metric = {(c["metric"], c.get("step"), c.get("journey")): c for c in result["checks"]}
    assert by_metric[("p95_ms", "view cart", None)]["passed"] is False
    assert by_metric[("checks_rate", None, None)]["passed"] is True
    # Journey timings only exist in k6's own summary, so the live verdict says so.
    assert by_metric[("p95_ms", None, "browse")]["passed"] is None


# ---------- 3. login once in setup() ----------


def test_login_runs_once_in_setup_and_shares_its_values():
    model = LoadModel.model_validate(_login_once_plan())
    script = _k6(model)
    assert "export function setup() {" in script
    assert "if (__ENV.PERFAGENT_VERIFY === '1') return {};" in script
    assert 'shared["checkout_flow"] = (function () {' in script
    assert "export function checkoutFlow(data) {" in script
    assert 'Object.assign(vars, data["checkout_flow"]);' in script
    # The browse journey has no run-once steps and does not take setup data.
    assert "export function browse() {" in script
    setup = script[script.index("export function setup()") : script.index("export function checkoutFlow")]
    assert "/login" in setup and "/cart" not in setup


def test_no_setup_without_run_once_steps():
    assert "export function setup()" not in _k6(_model())


def test_run_once_steps_must_lead_the_journey():
    plan = _plan()
    plan["scenarios"][0]["steps"][1]["run_once"] = True
    with pytest.raises(ValidationError, match="must come first"):
        LoadModel.model_validate(plan)
    plan = _plan()
    plan["scenarios"][1]["steps"][0]["run_once"] = True
    with pytest.raises(ValidationError, match="at least one step"):
        LoadModel.model_validate(plan)


def test_request_rate_time_unit_ignores_run_once_steps():
    plan = _login_once_plan()
    plan["scenarios"] = plan["scenarios"][:1]
    plan["load_profile"] = {
        "stages": [{"duration_seconds": 5, "target_users": 2}],
        "arrival_rate": 4,
        "target_request_rate": 4,
    }
    model = LoadModel.model_validate(plan)
    assert model.iteration_time_unit_seconds == 2
    assert "timeUnit: '2s'" in _k6(model)


def test_journey_named_like_a_k6_lifecycle_function_is_renamed():
    plan = _login_once_plan()
    plan["scenarios"][1]["name"] = "setup"
    script = _k6(LoadModel.model_validate(plan))
    assert script.count("export function setup()") == 1
    assert "exec: 'setupJourney'" in script and "export function setupJourney()" in script


def test_review_notes_run_once_steps_that_capture_nothing():
    plan = _plan()
    plan["scenarios"][1]["steps"].append({"name": "details", "path": "/products/1"})
    plan["scenarios"][1]["steps"][0]["run_once"] = True
    codes = {finding.code for finding in review_plan(LoadModel.model_validate(plan))}
    assert "run_once_without_capture" in codes


# ---------- 4 + 5. handleSummary and journey timings ----------


def test_summary_and_journey_timings_are_in_every_script():
    script = _k6(_model())
    assert "export function handleSummary(data) {" in script
    assert "const file = __ENV.PERFAGENT_SUMMARY_FILE || 'summary.json';" in script
    assert "const journeyDuration = new Trend('journey_duration', true);" in script
    assert 'journeyDuration.add(Date.now() - journeyStart - thinkMs, { journey: "browse" });' in script
    # Empty rule lists make k6 report each journey's own timing.
    assert '"journey_duration{journey:checkout flow}": [],' in script
    assert '"journey_duration{journey:browse}": [],' in script
    assert "thinkMs += perfagentThink(0.1, 0.0);" in script


# ---------- 6. form bodies ----------


def test_form_body_is_url_encoded():
    plan = _plan()
    plan["scenarios"][0]["steps"][0]["body_format"] = "form"
    script = _k6(LoadModel.model_validate(plan))
    assert "function perfagentForm(fields) {" in script
    assert 'const payload = perfagentForm({"username": "ada", "password": "s3cret&x"});' in script
    assert "'Content-Type': 'application/x-www-form-urlencoded'" in script
    # Other steps still send JSON.
    assert 'const payload = JSON.stringify({"amount": 3});' in script
    assert "perfagentForm" not in _k6(_model())

    _, locust = render(LoadModel.model_validate(plan), "locust")
    assert "'body_format': 'form'" in locust
    assert 'kwargs["data" if step["body_format"] == "form" else "json"]' in locust


def test_form_body_must_be_flat():
    plan = _plan()
    step = plan["scenarios"][0]["steps"][0]
    step.update(body_format="form", body={"user": {"name": "ada"}})
    with pytest.raises(ValidationError, match="simple values"):
        LoadModel.model_validate(plan)
    step.update(body={"a": "b"}, graphql_query="{ me { id } }")
    with pytest.raises(ValidationError, match="GraphQL"):
        LoadModel.model_validate(plan)


# ---------- 7. abort on fail ----------


def test_abort_on_fail_is_opt_in():
    script = _k6(
        _model(
            thresholds=[
                {"metric": "error_rate", "op": "<", "value": 0.05, "abort_on_fail": True},
                {"metric": "p95_ms", "op": "<", "value": 800},
            ]
        )
    )
    assert "'errors': [{ threshold: 'rate<0.05', abortOnFail: true, delayAbortEval: '10s' }]," in script
    assert "'http_req_duration': ['p(95)<800']," in script
    assert "abortOnFail" not in _k6(_model(thresholds=[{"metric": "error_rate", "op": "<", "value": 0.05}]))


# ---------- k6 itself ----------


def _feature_model() -> LoadModel:
    plan = _login_once_plan(
        request_timeout_seconds=15,
        thresholds=[
            {"metric": "p95_ms", "op": "<", "value": 5000},
            {"metric": "error_rate", "op": "<", "value": 0.5, "abort_on_fail": True},
            {"metric": "checks_rate", "op": ">", "value": 0.5},
            {"metric": "p95_ms", "op": "<", "value": 5000, "step": "view cart"},
            {"metric": "error_rate", "op": "<", "value": 0.5, "step": "pay"},
            {"metric": "p95_ms", "op": "<", "value": 5000, "journey": "checkout flow"},
        ],
    )
    plan["load_profile"] = {
        "stages": [{"duration_seconds": 5, "target_users": 2}],
        "executor_options": {"executor": "per-vu-iterations", "iterations": 2},
    }
    return LoadModel.model_validate(plan)


def test_feature_script_passes_k6_inspect():
    if not find_k6():
        pytest.skip("k6 is not installed")
    from perfagent.runner.validator import validate_script

    result = validate_script(_k6(_feature_model()))
    assert result["ok"], result


class _Recorder(http.server.BaseHTTPRequestHandler):
    seen: list = []

    def _reply(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode() if length else ""
        self.seen.append(
            (self.command, self.path, self.headers.get("Content-Type"), self.headers.get("Authorization"), body)
        )
        payload = json.dumps({"token": "tok123"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = _reply

    def log_message(self, *args):
        pass


@pytest.fixture
def local_target():
    _Recorder.seen = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Recorder)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}", _Recorder.seen
    server.shutdown()


def test_feature_script_runs_in_k6(tmp_path: Path, local_target):
    k6 = find_k6()
    if not k6:
        pytest.skip("k6 is not installed")
    base, seen = local_target
    (tmp_path / "loadtest.js").write_text(_k6(_feature_model()), encoding="utf-8")
    proc = subprocess.run(
        [
            k6,
            "run",
            "--quiet",
            "--address=",
            "--no-usage-report",
            "--summary-export",
            "export.json",
            "-e",
            f"BASE_URL={base}",
            "loadtest.js",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]

    logins = [request for request in seen if request[1] == "/login"]
    assert len(logins) == 1  # once in setup(), not once per iteration
    assert logins[0][2] == "application/x-www-form-urlencoded"
    assert logins[0][4] == "username=ada&password=s3cret%26x"
    carts = [request for request in seen if request[1] == "/cart"]
    assert len(carts) == 2 and all(request[3] == "Bearer tok123" for request in carts)

    assert "PerfAgent summary" in proc.stdout and "Pass rules:" in proc.stdout
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["metrics"]["journey_duration{journey:checkout flow}"]["thresholds"]
    # The existing summary export that report import reads is still written.
    exported = json.loads((tmp_path / "export.json").read_text())
    verdict = evaluate_k6_summary(exported["metrics"])
    assert verdict["overall_passed"] is True
    assert any(check.get("step") == "view cart" for check in verdict["checks"])


def test_verify_runs_run_once_steps_inside_the_journey(local_target):
    if not find_k6():
        pytest.skip("k6 is not installed")
    from perfagent.runner.validator import preflight_script

    base, seen = local_target
    model = _feature_model()
    model.target_base_url = base
    result = preflight_script(_k6(model))
    assert result["all_ok"], result
    journey = next(item for item in result["journeys"] if item["name"] == "checkout_flow")
    assert len(journey["requests"]) == 3  # log in, view cart, pay — all visible to Verify


def test_step_headers_query_pause_and_bodyless_methods():
    from perfagent.gitexport.framework import render_export_script

    plan = _plan()
    step = plan["scenarios"][0]["steps"][0]
    step.update(
        method="HEAD",
        headers={"Authorization": "private-demo-credential"},
        query_params={"term": "two words"},
        think_time={"min_seconds": 4, "max_seconds": 5},
    )
    model = LoadModel.model_validate(plan)
    script = _k6(model)
    assert 'http.request("HEAD"' in script
    assert "encodeURIComponent(value)" in script and '"term": "two words"' in script
    assert "perfagentThink(1.0, 4.0)" in script
    exported, secrets, sanitized = render_export_script(model)
    assert secrets and "private-demo-credential" not in exported
    assert "private-demo-credential" not in sanitized.model_dump_json()


@pytest.mark.parametrize("ramp", [False, True])
def test_independent_http_rates_preserve_ordered_journey_pacing(ramp):
    plan = _plan()
    plan["scenarios"][0]["target_request_rate"] = 30
    plan["scenarios"][1]["target_request_rate"] = 95
    profile = plan["load_profile"]
    profile["target_request_rate"] = 125
    if ramp:
        profile["executor_options"] = {
            "executor": "ramping-arrival-rate",
            "rate_stages": [
                {"duration_seconds": seconds, "target_rate": rate} for seconds, rate in [(1, 125), (3, 125), (1, 0)]
            ],
        }
    else:
        profile["arrival_rate"] = 125
    model = LoadModel.model_validate(plan)
    script = _k6(model)
    assert "timeUnit: '3s'" in script and "timeUnit: '1s'" in script
    if ramp:
        assert "target: 95" in script and "target: 30" in script
        assert "steady_http_requests{scenario:browse}" in script and "count>=285" in script
    else:
        assert model.planned_iteration_rate == 105
        assert "rate: 95," in script and "rate: 30," in script
        assert "http_reqs{scenario:browse}" in script and "count>=475" in script
    plan["scenarios"][1]["target_request_rate"] = 96
    with pytest.raises(ValidationError, match="sum must equal"):
        LoadModel.model_validate(plan)


@pytest.mark.k6
def test_ramped_summary_preserves_hold_windows(tmp_path, local_target):
    from perfagent.analyzer.ci_summary import parse_ci_summary
    from perfagent.analyzer.report_evidence import traffic_delivery

    k6 = find_k6()
    if not k6:
        pytest.skip("k6 is not installed")
    base, _ = local_target
    model = LoadModel.model_validate(
        {
            "target_base_url": base,
            "scenarios": [{"name": "browse", "steps": [{"name": "cart", "path": "/cart"}]}],
            "load_profile": {
                "target_request_rate": 3,
                "stages": [{"duration_seconds": 5, "target_users": 10}],
                "executor_options": {
                    "executor": "ramping-arrival-rate",
                    "rate_stages": [
                        {"duration_seconds": length, "target_rate": target}
                        for length, target in [(1, 3), (3, 3), (1, 0)]
                    ],
                },
            },
        }
    )
    (tmp_path / "loadtest.js").write_text(_k6(model))
    proc = subprocess.run(
        [k6, "run", "--quiet", "--address=", "--no-usage-report", "loadtest.js"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert proc.returncode in (0, 99), proc.stderr
    snapshot, _, _ = parse_ci_summary((tmp_path / "summary.json").read_bytes())
    result = traffic_delivery({}, snapshot, [], "finished")["consistency"]
    assert result["covered"] == 3
    assert sum(window["rate"] for window in result["windows"]) == snapshot["steady_requests"]


# ---------- once per virtual user ----------


def _login_per_user_plan(**overrides) -> dict:
    plan = _plan(**overrides)
    plan["scenarios"][0]["steps"][0]["once_per_user"] = True
    return plan


def test_each_virtual_user_signs_in_once_and_keeps_its_token():
    script = _k6(LoadModel.model_validate(_login_per_user_plan()))
    assert "const PERFAGENT_USER = {};" in script and "noCookiesReset: true" in script
    assert "export function setup()" not in script  # nothing is shared between users
    flow = script[script.index("export function checkoutFlow") : script.index("export function browse")]
    assert 'if (PERFAGENT_USER["checkout_flow"]) {' in flow
    assert 'Object.assign(vars, PERFAGENT_USER["checkout_flow"]);' in flow
    # A failed sign-in keeps nothing, so the next iteration signs in again.
    assert 'if (perfagentKept(vars["token"])) PERFAGENT_USER["checkout_flow"] = { "token": vars["token"] };' in flow
    assert flow.index("/login") < flow.index("/cart")


def test_each_virtual_user_signs_in_with_its_own_data_row():
    plan = _login_per_user_plan(data_file={"filename": "users.csv", "fields": ["email", "password"], "row_count": 10})
    plan["scenarios"][0]["steps"][0]["body"] = {"username": "${email}", "password": "${password}"}
    script = _k6(LoadModel.model_validate(plan))
    # Numbered across every machine (F5): __VU starts at 1 on each machine of a split run.
    assert "const row = DATA.length ? DATA[(exec.vu.idInTest - 1) % DATA.length] : {};" in script
    assert "__VU - 1" not in script and "import exec from 'k6/execution';" in script
    unique = {**plan, "data_file": {**plan["data_file"], "row_mode": "unique"}}
    script = _k6(LoadModel.model_validate(unique))
    assert "if (exec.vu.idInTest > DATA.length) {" in script and "DATA[exec.vu.idInTest - 1]" in script


def test_once_per_user_follows_run_once_and_leads_the_rest():
    both = _plan()
    both["scenarios"][0]["steps"][0] |= {"run_once": True, "once_per_user": True}
    with pytest.raises(ValidationError, match="not both"):
        LoadModel.model_validate(both)
    late = _plan()
    late["scenarios"][0]["steps"][1]["once_per_user"] = True
    with pytest.raises(ValidationError, match="must come first"):
        LoadModel.model_validate(late)
    shared_then_user = _plan()
    shared_then_user["scenarios"][0]["steps"][0]["run_once"] = True
    shared_then_user["scenarios"][0]["steps"][1]["once_per_user"] = True
    LoadModel.model_validate(shared_then_user)
    user_then_shared = _plan()
    user_then_shared["scenarios"][0]["steps"][0]["once_per_user"] = True
    user_then_shared["scenarios"][0]["steps"][1]["run_once"] = True
    with pytest.raises(ValidationError, match="must come first"):
        LoadModel.model_validate(user_then_shared)


def test_once_per_user_is_left_out_of_saved_plans_until_used():
    dumped = _model().model_dump(mode="json")
    assert all("once_per_user" not in step for scenario in dumped["scenarios"] for step in scenario["steps"])


def test_request_rate_time_unit_ignores_once_per_user_steps():
    plan = _login_per_user_plan()
    plan["scenarios"] = plan["scenarios"][:1]
    plan["load_profile"] = {
        "stages": [{"duration_seconds": 5, "target_users": 2}],
        "arrival_rate": 4,
        "target_request_rate": 4,
    }
    assert LoadModel.model_validate(plan).iteration_time_unit_seconds == 2


def test_review_suggests_per_user_sign_in_when_a_shared_one_uses_test_accounts():
    plan = _login_once_plan(data_file={"filename": "users.csv", "fields": ["email", "password"], "row_count": 10})
    plan["scenarios"][0]["steps"][0]["body"] = {"username": "${email}", "password": "${password}"}
    findings = [f for f in review_plan(LoadModel.model_validate(plan)) if f.code == "run_once_shared_account"]
    assert findings and "once per virtual user" in findings[0].message
