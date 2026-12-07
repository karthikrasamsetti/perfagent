"""R2 part A: delivery tolerance, wait-until and repeated steps, random list items,
and the OAuth2 client-credentials sign-in helper."""

from __future__ import annotations

import json
import re

import pytest
from pydantic import ValidationError

from perfagent.contracts.load_model import LoadModel
from perfagent.generator.k6_renderer import (
    journey_request_tolerance,
    render_k6,
    steady_request_tolerance,
)
from perfagent.planner.review import review_plan

HOLD = {
    "executor": "ramping-arrival-rate",
    "rate_stages": [
        {"duration_seconds": 4, "target_rate": 3},
        {"duration_seconds": 12, "target_rate": 3},
        {"duration_seconds": 4, "target_rate": 0},
    ],
}


def _plan(steps=None, **overrides) -> dict:
    plan = {
        "target_base_url": "http://127.0.0.1:8111",
        "scenarios": [
            {
                "name": "shop",
                "think_time": {"min_seconds": 1, "max_seconds": 3},
                "steps": steps
                or [
                    {"name": "list", "path": "/products"},
                    {"name": "view", "path": "/products/1"},
                    {"name": "cart", "path": "/carts/1"},
                ],
            }
        ],
        "load_profile": {
            "target_request_rate": 3,
            "stages": [{"duration_seconds": 20, "target_users": 10}],
            "executor_options": HOLD,
        },
        "thresholds": [
            {"metric": "p95_ms", "op": "<", "value": 500},
            {"metric": "error_rate", "op": "<", "value": 0.01},
        ],
    }
    plan.update(overrides)
    return plan


def _codes(model) -> set[str]:
    return {finding.code for finding in review_plan(model)}


# ---------- 1. delivery tolerance ----------


def test_steady_state_check_allows_one_journey_per_user_in_flight():
    # 3 req/s over a 3-request journey = 1 journey/s; two pauses of 2 s on average
    # keep about 4 users in flight, so 4 journeys x 3 requests may fall outside the hold.
    model = LoadModel.model_validate(_plan())
    assert journey_request_tolerance(model, model.scenarios[0]) == 12
    script = render_k6(model)
    assert "'steady_http_requests': ['count>=24']" in script  # planned 36 over 12 s
    assert "recordSteadyResponse(3);" in script and "steady_target_rps" in script


def test_no_allowance_for_single_requests_or_journeys_without_pauses():
    single = LoadModel.model_validate(_plan([{"name": "list", "path": "/products"}]))
    assert steady_request_tolerance(single) == 0
    assert "'steady_http_requests': ['count>=36']" in render_k6(single)
    plan = _plan()
    plan["scenarios"][0]["think_time"] = {"min_seconds": 0, "max_seconds": 0}
    assert steady_request_tolerance(LoadModel.model_validate(plan)) == 0
    # Without a hold the whole-run count stays exact (graceful stop lets journeys finish).
    plan = _plan()
    plan["load_profile"] = {
        "target_request_rate": 3,
        "arrival_rate": 3,
        "stages": [{"duration_seconds": 10, "target_users": 5}],
    }
    assert "'http_reqs': ['count>=30']" in render_k6(LoadModel.model_validate(plan))


def test_allowance_never_drops_the_pass_mark_below_half():
    plan = _plan()
    plan["scenarios"][0]["think_time"] = {"min_seconds": 20, "max_seconds": 30}
    script = render_k6(LoadModel.model_validate(plan))
    assert "'steady_http_requests': ['count>=18']" in script


def test_each_journey_gets_its_own_allowance():
    plan = _plan()
    plan["scenarios"][0]["target_request_rate"] = 2
    plan["scenarios"].append({"name": "browse", "target_request_rate": 1, "steps": [{"name": "home", "path": "/"}]})
    model = LoadModel.model_validate(plan)
    script = render_k6(model)
    # shop: 2/3 journeys/s x 4 s = 3 in flight x 3 requests = 9 of 24.
    assert "\"steady_http_requests{scenario:shop}\": ['count>=15']" in script
    assert "\"steady_http_requests{scenario:browse}\": ['count>=12']" in script
    assert "'steady_http_requests': ['count>=27']" in script
    assert '"steady_target_rps{scenario:shop}": []' in script


def _summary(steady_count, threshold, **extra):
    metrics = {
        "http_reqs": {"count": 50, "rate": 2.5},
        "http_req_duration": {"p(95)": 20},
        "http_req_failed": {"value": 0, "passes": 0, "fails": 50},
        "steady_http_requests": {"count": steady_count, "thresholds": {f"count>={threshold}": False}},
        "steady_window_seconds": {"value": 12},
        **extra,
    }
    return json.dumps({"metrics": metrics}).encode()


def test_ci_report_keeps_the_planned_goal_and_meets_it_within_the_allowance():
    from perfagent.analyzer.ci_summary import parse_ci_summary
    from perfagent.analyzer.report_evidence import traffic_delivery

    snapshot, verdict, _ = parse_ci_summary(_summary(33, 24, steady_target_rps={"value": 3}))
    assert verdict["overall_passed"] is True
    assert snapshot["steady_target_rps"] == 3 and snapshot["steady_request_tolerance"] == 12
    delivery = traffic_delivery({}, snapshot, [], "finished")
    assert delivery["rates"][0]["target"] == 3
    assert delivery["objective"].startswith("Target met within the allowance of 12 requests")
    # Older scripts without the gauge: the goal is read from the pass mark, as before.
    old, _, _ = parse_ci_summary(_summary(36, 36))
    assert old["steady_target_rps"] == 3 and "steady_request_tolerance" not in old
    below, _, _ = parse_ci_summary(_summary(20, 24, steady_target_rps={"value": 3}))
    assert traffic_delivery({}, below, [], "finished")["objective"].startswith("Below target")


def test_local_runs_record_the_allowance():
    from perfagent.analyzer.report_evidence import traffic_delivery
    from perfagent.api.run_inputs import planned_phases

    model = LoadModel.model_validate(_plan())
    phases = planned_phases(model)
    execution = {"planned_phases": phases, "steady_request_tolerance": steady_request_tolerance(model)}
    met = traffic_delivery(execution, {"steady_requests": 33}, [], "finished")
    assert met["objective"].startswith("Target met within the allowance")
    exact = traffic_delivery(execution, {"steady_requests": 36}, [], "finished")
    assert exact["objective"].startswith("Target met ·")


# ---------- 2. wait-until steps and loops ----------

WAIT = {"kind": "json_path", "path": "status", "value": "completed", "max_attempts": 6, "interval_seconds": 0.5}


def test_wait_until_and_repeat_are_validated():
    with pytest.raises(ValidationError, match="not both"):
        LoadModel.model_validate(_plan([{"name": "a", "path": "/a", "repeat": 2, "wait_until": WAIT}]))
    for bad, message in [
        ({"kind": "response_time", "value": "100"}, "not a response time"),
        ({"kind": "json_path", "value": "x"}, "JSON field"),
        ({"kind": "status", "value": "ok"}, "status code"),
        ({"kind": "body_contains"}, "text to wait for"),
        ({**WAIT, "max_attempts": 1}, "greater than or equal to 2"),
        ({**WAIT, "interval_seconds": 61}, "less than or equal to 60"),
    ]:
        with pytest.raises(ValidationError, match=message):
            LoadModel.model_validate(_plan([{"name": "a", "path": "/a", "wait_until": bad}]))
    with pytest.raises(ValidationError):
        LoadModel.model_validate(_plan([{"name": "a", "path": "/a", "repeat": 0}]))


def test_plans_without_the_new_options_serialize_as_before():
    model = LoadModel.model_validate(_plan())
    dumped = model.model_dump()
    step = dumped["scenarios"][0]["steps"][0]
    assert "wait_until" not in step and "repeat" not in step and "auth" not in dumped
    plan = _plan(
        [
            {"name": "list", "path": "/products", "extract": [{"var": "id", "path": "items[0].id"}]},
            {"name": "view", "path": "/products/${id}"},
        ]
    )
    capture = LoadModel.model_validate(plan).model_dump()["scenarios"][0]["steps"][0]["extract"][0]
    assert capture == {"var": "id", "source": "json", "path": "items[0].id"}


def test_wait_until_renders_a_polling_loop_with_one_check():
    model = LoadModel.model_validate(
        _plan(
            [
                {
                    "name": "place order",
                    "method": "POST",
                    "path": "/orders",
                    "extract": [{"var": "order_id", "path": "id"}],
                },
                {"name": "check order", "path": "/orders/${order_id}", "wait_until": WAIT},
            ]
        )
    )
    script = render_k6(model)
    assert "for (let attempt = 1; attempt <= 6; attempt++) {" in script
    assert "res = http.get(`${BASE_URL}/orders/${vars.order_id}`" in script
    assert 'String(field) === "completed"' in script and "sleep(0.5);" in script
    assert "if (waitMet || attempt === 6) break;" in script
    assert '"check order waited until status eq completed": () => waitMet' in script
    # Every attempt is a request and counts towards the steady state.
    loop = script[script.index("let waitMet") : script.index('const ok = check(res, { "check order')]
    assert "responsePhase = recordSteadyResponse(3);" in loop


@pytest.mark.parametrize(
    "wait,expected",
    [
        ({"kind": "status", "value": "200", "max_attempts": 3, "interval_seconds": 1}, "r.status === 200"),
        ({"kind": "body_contains", "value": "ready", "max_attempts": 3}, 'r.body.includes("ready")'),
        ({"kind": "json_path", "op": "exists", "path": "receipt.id", "max_attempts": 3}, 'r.json("receipt.id")'),
    ],
)
def test_wait_until_condition_kinds(wait, expected):
    script = render_k6(LoadModel.model_validate(_plan([{"name": "a", "path": "/a", "wait_until": wait}])))
    condition = next(line for line in script.splitlines() if "waitMet = Boolean" in line)
    assert expected in condition


def test_repeat_sends_a_step_n_times_and_counts_its_requests():
    model = LoadModel.model_validate(
        _plan([{"name": "list", "path": "/products"}, {"name": "view", "path": "/products/1", "repeat": 4}])
    )
    assert model.scenarios[0].iteration_requests == 5 and model.iteration_time_unit_seconds == 5
    script = render_k6(model)
    assert "for (let repeat = 0; repeat < 4; repeat++) {" in script
    assert "timeUnit: '5s'" in script
    # One pause after the repeated step, not one per repetition.
    view = script[script.index("for (let repeat") :]
    assert view[: view.index("journeyDuration.add")].count("perfagentThink") == 0


def test_review_flags_misconfigured_waits_and_loops():
    def codes(**wait):
        return _codes(LoadModel.model_validate(_plan([{"name": "a", "path": "/a", "wait_until": {**WAIT, **wait}}])))

    assert "wait_without_pause" in codes(interval_seconds=0)
    assert "wait_too_long" in codes(max_attempts=100, interval_seconds=5)
    assert "wait_without_value" in codes(value="")
    assert "wait_not_a_number" in codes(op="gt", value="soon")
    assert "wait_adds_requests" in codes()
    good = codes()
    assert not {"wait_without_pause", "wait_too_long", "wait_without_value", "wait_not_a_number"} & good
    once = LoadModel.model_validate(
        _plan([{"name": "sign in", "path": "/login", "once_per_user": True, "repeat": 3}, {"name": "a", "path": "/a"}])
    )
    assert "repeat_runs_once" in _codes(once)
    finding = next(f for f in review_plan(once) if f.code == "repeat_runs_once")
    assert finding.severity == "warning" and (finding.scenario, finding.step) == (0, 0)


# ---------- 3. random item from a response list ----------


def test_random_item_capture_is_validated():
    with pytest.raises(ValidationError, match="JSON list"):
        LoadModel.model_validate(
            _plan(
                [
                    {
                        "name": "a",
                        "path": "/a",
                        "extract": [{"var": "x", "source": "header", "path": "X", "pick": "random"}],
                    }
                ]
            )
        )
    with pytest.raises(ValidationError, match="only used when picking"):
        LoadModel.model_validate(
            _plan([{"name": "a", "path": "/a", "extract": [{"var": "x", "path": "items", "item_field": "id"}]}])
        )


def test_random_item_renders_a_pick_from_the_list():
    model = LoadModel.model_validate(
        _plan(
            [
                {
                    "name": "list",
                    "path": "/products",
                    "extract": [
                        {"var": "product_id", "path": "items", "pick": "random", "item_field": "id"},
                        {"var": "anything", "path": "", "pick": "random"},
                    ],
                },
                {"name": "view", "path": "/products/${product_id}"},
            ]
        )
    )
    script = render_k6(model)
    assert 'const _list_product_id = res.json("items");' in script
    assert "Math.floor(Math.random() * _list_product_id.length)" in script
    assert '["id"].reduce(' in script
    assert "const _list_anything = res.json();" in script and "[].reduce(" in script
    assert "random_item_whole" in _codes(model)
    assert model.model_dump()["scenarios"][0]["steps"][0]["extract"][0]["pick"] == "random"


# ---------- 4. OAuth2 client credentials ----------

AUTH = {"token_url": "/oauth/token", "client_id": "practice-client", "client_secret": "Very-secret-123"}


def _auth_model(**auth) -> LoadModel:
    return LoadModel.model_validate(_plan([{"name": "me", "path": "/me"}], auth={**AUTH, **auth}))


def test_client_credentials_helper_fetches_and_refreshes_a_token():
    script = render_k6(_auth_model(refresh_before_seconds=20, scope="orders:read"))
    assert (
        'http.post(BASE_URL + "/oauth/token", perfagentAuthForm(Object.assign({"grant_type": "client_credentials", "scope": "orders:read"}'
        in script
    )
    assert "client_secret: PERFAGENT_CLIENT_SECRET" in script
    assert "const early = Math.min(20, seconds / 2);" in script
    assert "vars.token = perfagentAuthToken();" in script
    assert '"Authorization": `Bearer ${vars.token}`' in script
    assert "k6/encoding" not in script
    basic = render_k6(_auth_model(send_credentials="basic", token_url="https://id.example.test/token"))
    assert "import encoding from 'k6/encoding';" in basic
    assert "'Basic ' + encoding.b64encode(" in basic and 'http.post("https://id.example.test/token"' in basic


def test_an_existing_authorization_header_is_kept():
    model = LoadModel.model_validate(
        _plan(
            [{"name": "me", "path": "/me"}],
            auth={**AUTH, "var": "access"},
            headers={"Authorization": "Token ${access}"},
        )
    )
    script = render_k6(model)
    assert '"Authorization": `Token ${vars.access}`' in script
    assert "unresolved_value" not in _codes(model)


def test_review_checks_the_sign_in_helper():
    assert "unresolved_value" not in _codes(
        LoadModel.model_validate(_plan([{"name": "me", "path": "/me", "headers": {"X-Token": "${token}"}}], auth=AUTH))
    )
    assert "auth_token_unused" in _codes(_auth_model(add_header=False))
    assert "auth_token_url_insecure" in _codes(_auth_model(token_url="http://id.example.test/token"))
    overwritten = LoadModel.model_validate(
        _plan([{"name": "me", "path": "/me", "extract": [{"var": "token", "path": "t"}]}], auth=AUTH)
    )
    assert "auth_token_overwritten" in _codes(overwritten)
    with pytest.raises(ValidationError, match="token URL"):
        _auth_model(token_url="oauth/token")


def test_client_secret_is_masked_in_exports_logs_and_ai_text():
    from perfagent.gitexport.framework import render_export_script
    from perfagent.guardrails.redaction import redact_text
    from perfagent.runner.k6_runner import _request_log_secrets

    model = _auth_model()
    script, secrets, sanitized = render_export_script(model)
    assert "Very-secret-123" not in script and "Very-secret-123" not in sanitized.model_dump_json()
    assert "PERF_OAUTH_CLIENT_SECRET" in secrets
    assert "const PERFAGENT_CLIENT_SECRET = (__ENV.PERF_OAUTH_CLIENT_SECRET || '');" in script
    assert sanitized.auth.client_secret == "<from environment variable PERF_OAUTH_CLIENT_SECRET>"
    assert "Very-secret-123" in _request_log_secrets(model.model_dump_json())
    assert "Very-secret-123" not in redact_text(model.model_dump_json())


def test_unused_auth_fields_do_not_leak_into_review_text():
    findings = json.dumps([f.to_dict() for f in review_plan(_auth_model(add_header=False))])
    assert not re.search("Very-secret-123", findings)
