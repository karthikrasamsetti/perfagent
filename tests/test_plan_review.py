"""Server-side review findings and drafting without an AI provider."""

from perfagent.contracts.load_model import (
    Assertion,
    DataFile,
    Extract,
    LoadModel,
    LoadProfileType,
    Scenario,
    Step,
    ThinkTime,
    Threshold,
)
from perfagent.planner.planner import draft_plan_without_ai
from perfagent.planner.profile import build_profile
from perfagent.planner.review import blocking, review_plan
from perfagent.planner.spec import EndpointSpec, PlanRequest

CHECK = [Assertion(kind="json_path", op="exists", path="id")]
RULES = [Threshold(metric="p95_ms", op="<=", value=500), Threshold(metric="error_rate", op="<", value=0.01)]


def model(*steps, headers=None, data=None, thresholds=RULES, think=1.0):
    return LoadModel(
        target_base_url="http://shop.test",
        scenarios=[
            Scenario(name="Checkout", steps=list(steps), think_time=ThinkTime(min_seconds=think, max_seconds=think))
        ],
        load_profile=build_profile(LoadProfileType.RAMP, 5, 30),
        thresholds=thresholds,
        headers=headers or {},
        data_file=data,
    )


def codes(findings):
    return {finding.code for finding in findings}


def test_a_clean_plan_has_no_findings():
    login = Step(
        name="login",
        method="POST",
        path="/login",
        body={"user": "${username}"},
        extract=[Extract(var="token", source="json", path="token")],
        assertions=CHECK,
    )
    order = Step(name="order", method="POST", path="/orders/${token}", body={"id": "${uuid}"}, assertions=CHECK)
    data = DataFile(filename="users.csv", fields=["username"], row_count=3)
    assert review_plan(model(login, order, data=data)) == []


def test_unknown_and_late_values_block_approval():
    early = Step(name="cart", method="POST", path="/cart/${cart_id}", body={"coupon": "${coupon}"}, assertions=CHECK)
    late = Step(
        name="create cart",
        method="POST",
        path="/carts",
        assertions=CHECK,
        extract=[Extract(var="cart_id", source="json", path="id")],
    )
    findings = review_plan(model(early, late))
    errors = blocking(findings)
    assert {finding.code for finding in errors} == {"capture_order", "unresolved_value"}
    assert any("${coupon}" in finding.message and finding.field == "body.coupon" for finding in errors)
    assert all(finding.step == 0 for finding in errors)


def test_header_tokens_follow_the_login_pattern():
    login = Step(
        name="login",
        method="POST",
        path="/login",
        assertions=CHECK,
        extract=[Extract(var="token", source="json", path="token")],
    )
    home = Step(name="home", path="/home", assertions=CHECK)
    findings = review_plan(model(login, home, headers={"Authorization": "Bearer ${token}"}))
    assert not findings  # the login step itself sends it empty: nothing to look at
    before = review_plan(model(home, login, headers={"Authorization": "Bearer ${token}"}))
    assert codes(before) == {"header_before_capture"} and not blocking(before)
    missing = review_plan(model(home, headers={"X-Api-Key": "${api_key}"}))
    assert [finding.code for finding in blocking(missing)] == ["unresolved_value"]


def test_quality_warnings_explain_what_to_add():
    bare = Step(name="pay", method="POST", path="/pay")
    get = Step(name="pay", path="/status", body={"x": 1})
    findings = review_plan(model(bare, get, thresholds=[], think=0))
    assert {"no_checks", "duplicate_step_name", "body_on_get", "no_pass_rules", "no_think_time"} <= codes(findings)
    assert not blocking(findings)
    unused = Step(
        name="list", path="/items", assertions=CHECK, extract=[Extract(var="first", source="json", path="0.id")]
    )
    assert "unused_capture" in codes(review_plan(model(unused)))


def test_plan_without_ai_keeps_the_requests_in_order():
    request = PlanRequest(
        target_base_url="http://shop.test",
        max_users=5,
        duration_seconds=60,
        endpoints=[
            EndpointSpec(method="GET", path="/products"),
            EndpointSpec(method="POST", path="/cart", example_body={"sku": "1"}, assertions=CHECK),
            EndpointSpec(method="GET", path="/products"),
        ],
    )
    plan = draft_plan_without_ai(request).load_model
    steps = plan.scenarios[0].steps
    assert [(step.method.value, step.path) for step in steps] == [
        ("GET", "/products"),
        ("POST", "/cart"),
        ("GET", "/products"),
    ]
    assert steps[1].body == {"sku": "1"} and steps[1].assertions == CHECK
    assert steps[0].name != steps[2].name
    assert plan.thresholds and plan.target_base_url == "http://shop.test"


def test_api_drafts_without_a_provider_and_reviews_edits(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from perfagent.api import app as appmod
    from perfagent.db import models as dbmodels
    from tests.test_api import _make_engine

    # A throwaway database: never the workspace configured in .env.
    dbmodels._engine = None
    monkeypatch.setattr(dbmodels, "get_engine", lambda *_a, **_k: _make_engine(f"sqlite:///{tmp_path / 'review.db'}"))

    def no_provider(*_args, **_kwargs):
        raise ValueError("OPENAI_API_KEY is not set (see .env).")

    monkeypatch.setattr(appmod, "build_provider", no_provider)
    client = TestClient(appmod.app)
    response = client.post(
        "/api/plan",
        json={
            "target_base_url": "http://shop.test",
            "max_users": 2,
            "duration_seconds": 30,
            "endpoints": [{"method": "GET", "path": "/"}],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["drafted_by"] == "rules" and body["provider"] == "rules"
    assert any(finding["code"] == "no_checks" for finding in body["findings"])
    edited = body["load_model"]
    edited["scenarios"][0]["steps"][0]["path"] = "/items/${missing}"
    review = client.post("/api/plan-review", json={"load_model": edited}).json()
    assert review["errors"] == 1
    approve = client.post(f"/api/plan/{body['plan_id']}/generate", json={"tool": "k6", "load_model": edited})
    assert approve.status_code == 422 and "${missing}" in approve.json()["detail"]


def test_a_numeric_check_with_text_is_a_must_fix():
    from perfagent.contracts.load_model import LoadModel
    from perfagent.planner.review import review_plan

    model = LoadModel.model_validate(
        {
            "target_base_url": "https://x.test",
            "load_profile": {"stages": [{"duration_seconds": 10, "target_users": 1}]},
            "scenarios": [
                {
                    "name": "J",
                    "weight": 1,
                    "steps": [
                        {
                            "name": "S",
                            "method": "GET",
                            "path": "/",
                            "assertions": [
                                {"kind": "response_time", "op": "lt", "value": "abc"},
                                {"kind": "status", "op": "eq", "value": "200"},
                            ],
                        }
                    ],
                }
            ],
        }
    )
    codes = [(f.code, f.severity, f.field) for f in review_plan(model)]
    assert ("check_not_a_number", "error", "assertions[0].value") in codes
    assert not any(code == "check_not_a_number" and field == "assertions[1].value" for code, _, field in codes)


def test_a_rate_test_shorter_than_a_few_journeys_is_flagged():
    from perfagent.contracts.load_model import LoadModel
    from perfagent.planner.review import review_plan

    steps = [{"name": f"step {i}", "method": "GET", "path": f"/p{i}"} for i in range(6)]
    base = LoadModel.model_validate(
        {
            "target_base_url": "http://localhost:8010",
            "scenarios": [{"name": "Shop", "steps": steps, "think_time": {"min_seconds": 1, "max_seconds": 3}}],
            "load_profile": {"stages": [{"duration_seconds": 300, "target_users": 50}]},
            "thresholds": [
                {"metric": "p95_ms", "op": "<", "value": 1000},
                {"metric": "error_rate", "op": "<", "value": 0.01},
            ],
        }
    )
    # The real run: 5 req/s for 30 s, ramped, six steps with 1-3 s pauses.
    from perfagent.contracts.load_model import ExecutorOptions, LoadProfile, RateStage, Stage

    def ramped(seconds):
        ramp = seconds // 5
        return LoadProfile(
            stages=[Stage(duration_seconds=seconds, target_users=5)],
            target_request_rate=5,
            pre_allocated_vus=5,
            executor_options=ExecutorOptions(
                executor="ramping-arrival-rate",
                rate_stages=[
                    RateStage(duration_seconds=ramp, target_rate=5),
                    RateStage(duration_seconds=seconds - 2 * ramp, target_rate=5),
                    RateStage(duration_seconds=ramp, target_rate=0),
                ],
            ),
        )

    short = base.model_copy(update={"load_profile": ramped(30)})
    (finding,) = [f for f in review_plan(short) if f.code == "short_rate_hold"]
    assert finding.severity == "warning"
    assert "about 10 s" in finding.message and "held for only 18 s" in finding.message
    assert finding.message.endswith("Run for at least 1 min.")
    assert not [
        f for f in review_plan(base.model_copy(update={"load_profile": ramped(300)})) if f.code == "short_rate_hold"
    ]
    assert not [f for f in review_plan(base) if f.code == "short_rate_hold"]  # users, not a rate
