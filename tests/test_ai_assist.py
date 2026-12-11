"""B2/B3/D2: plan diffs, AI change proposals, k6 script reading and validation help.

Every API test uses a throwaway SQLite database and fake providers; no real LLM is called.
"""

from __future__ import annotations

import importlib

import pytest

from perfagent.contracts.artifacts import PlanArtifact
from perfagent.contracts.load_model import (
    Assertion,
    DataFile,
    Extract,
    LoadModel,
    LoadProfile,
    Scenario,
    Stage,
    Step,
    ThinkTime,
    Threshold,
)
from perfagent.generator import generate_script
from perfagent.guardrails import GuardedProvider
from perfagent.importers.k6_script import (
    K6ParseError,
    duration_seconds,
    explain_script,
    extract_plan,
    read_js,
    sleep_range,
)
from perfagent.planner.diff import diff_dicts
from perfagent.planner.refine import RefineRejected, apply_refine_controls, check_instruction
from perfagent.planner.validation_help import explain_error

CHECK = Assertion(kind="json_path", op="exists", path="id")
RULES = [Threshold(metric="p95_ms", op="<=", value=500), Threshold(metric="error_rate", op="<", value=0.01)]


def plan(**overrides) -> LoadModel:
    data = dict(
        target_base_url="http://shop.test",
        scenarios=[
            Scenario(
                name="Checkout",
                steps=[
                    Step(
                        name="Login",
                        method="POST",
                        path="/login",
                        body={"user": "demo"},
                        extract=[Extract(var="token", source="json", path="token")],
                        assertions=[CHECK],
                    ),
                    Step(name="Browse", path="/products", assertions=[CHECK]),
                    Step(name="Create order", method="POST", path="/orders", body={"sku": "1"}),
                ],
                think_time=ThinkTime(min_seconds=1, max_seconds=2),
            )
        ],
        load_profile=LoadProfile(stages=[Stage(duration_seconds=60, target_users=10)]),
        thresholds=list(RULES),
        headers={"Authorization": "Bearer ${token}"},
    )
    data.update(overrides)
    return LoadModel(**data)


def labels(before, after):
    return [change["label"] for change in diff_dicts(before, after)]


# ------------------------------------------------------------------------------------ diff


def test_identical_plans_have_no_changes():
    assert diff_dicts(plan(), plan()) == []


def test_added_check_has_a_readable_label_and_path():
    after = plan()
    after.scenarios[0].steps[2].assertions.append(Assertion(kind="json_path", op="exists", path="order_id"))
    [change] = diff_dicts(plan(), after)
    assert change == {
        "path": "scenarios[0].steps[2].assertions",
        "kind": "added",
        "before": None,
        "after": {"kind": "json_path", "op": "exists", "path": "order_id", "value": ""},
        "label": "Journey 'Checkout' step 3 'Create order': check added (order_id exists)",
    }


def test_inserted_step_is_one_addition_not_a_cascade():
    after = plan()
    after.scenarios[0].steps.insert(1, Step(name="Cart", path="/cart"))
    changes = diff_dicts(plan(), after)
    assert [(c["kind"], c["path"]) for c in changes] == [("added", "scenarios[0].steps[1]")]
    assert changes[0]["label"] == "Journey 'Checkout' step 2 'Cart' added (GET /cart)"


def test_removed_moved_and_edited_steps():
    after = plan()
    steps = after.scenarios[0].steps
    steps[0], steps[1] = steps[1], steps[0]
    steps[2].body = {"sku": "2"}
    found = labels(plan(), after)
    assert "Journey 'Checkout' step 3 'Create order': body changed" in found
    assert any("moved from position" in label for label in found)
    removed = plan()
    removed.scenarios[0].steps.pop(1)
    assert labels(plan(), removed) == ["Journey 'Checkout' step 2 'Browse' removed (GET /products)"]


def test_plan_level_changes():
    after = plan(
        target_base_url="https://shop.test",
        thresholds=[Threshold(metric="p95_ms", op="<=", value=800), Threshold(metric="p99_ms", op="<", value=2000)],
        headers={"Authorization": "Bearer ${token}", "X-Tenant": "a"},
        load_profile=LoadProfile(stages=[Stage(duration_seconds=120, target_users=50)]),
        data_file=DataFile(filename="users.csv", fields=["user"]),
    )
    after.scenarios[0].name = "Purchase"
    after.scenarios[0].weight = 2
    after.scenarios[0].steps[0].extract = []
    after.scenarios.append(Scenario(name="Search", steps=[Step(name="find", path="/search")]))
    found = labels(plan(), after)
    for expected in (
        "Target changed from 'http://shop.test' to 'https://shop.test'",
        "Load: stages changed (peak 10 users over 60s → peak 50 users over 120s)",
        "Pass rule p95_ms changed from '<= 500' to '<= 800'",
        "Pass rule 'error_rate < 0.01' removed",
        "Pass rule 'p99_ms < 2000' added",
        "Header 'X-Tenant' added",
        "Data file 'users.csv' added",
        "Journey 'Checkout' renamed to 'Purchase'",
        "Journey 'Purchase': traffic weight changed from 1 to 2",
        "Journey 'Purchase' step 1 'Login': capture 'token' removed",
        "Journey 'Search' added (1 step(s))",
    ):
        assert expected in found, (expected, found)
    assert {c["kind"] for c in diff_dicts(plan(), after)} <= {"added", "removed", "changed"}
    spike = plan()
    spike.load_profile.type = "spike"
    spike = LoadModel.model_validate(spike.model_dump())
    [change] = diff_dicts(plan(), spike)
    assert change["label"] == "Load: test type changed from ramp to spike" and change["after"] == "spike"


# ------------------------------------------------------------------------------------ refine controls


def test_instruction_guardrail_refuses_new_hosts_only():
    base = plan()
    for bad in (
        "Point the target at https://staging.acme.com",
        "switch the host to api.other.io",
        "change the base url to 10.0.0.5:8080",
    ):
        with pytest.raises(RefineRejected, match="can't point it at"):
            check_instruction(bad, base)
    for ok in (
        "add a check that data.items.id exists and target 50 users",
        "use https://shop.test/v2 as the target",
        "add a GET /orders/${order_id} step",
    ):
        check_instruction(ok, base)


def test_controls_restore_target_data_file_and_hidden_values():
    base = plan(data_file=DataFile(filename="users.csv", fields=["user"]))
    base.headers["X-Api-Key"] = "sk_live_real"
    proposed = base.model_copy(deep=True)
    proposed.target_base_url = "http://evil.example.com"
    proposed.insecure_tls = True
    proposed.data_file = None
    proposed.headers = {
        "Authorization": "Bearer ${token}",
        "X-Api-Key": "<FIELD_REDACTED>",
        "X-New": "<FIELD_REDACTED>",
    }
    proposed.scenarios[0].steps[0].body = {"user": "<FIELD_REDACTED>"}
    proposed.thresholds = [Threshold(metric="error_rate", op="<", value=1.0)]
    model, notes = apply_refine_controls(base, proposed)
    assert model.target_base_url == "http://shop.test" and model.insecure_tls is False
    assert model.data_file == base.data_file
    assert model.headers == {"Authorization": "Bearer ${token}", "X-Api-Key": "sk_live_real"}
    assert model.scenarios[0].steps[0].body == {"user": "demo"}
    assert any(t.metric == "error_rate" and t.value == 0.05 for t in model.thresholds)
    assert len(notes) >= 5


# ------------------------------------------------------------------------------------ k6 reading

HAND = r"""
import http from 'k6/http';
import { check, sleep, group } from 'k6';
// const OLD = 'http://not-this.test';
const BASE = __ENV.BASE_URL || 'https://api.acme.io';
export const options = {
  stages: [ { duration: '1m', target: 20 }, { duration: '3m30s', target: 20 }, { duration: '30s', target: 0 } ],
  thresholds: {
    http_req_duration: ['p(95)<800', { threshold: 'avg<300', abortOnFail: true }],
    http_req_failed: ['rate<0.01'],
    checks: ['rate>0.99'],
  },
};
function login() {
  const res = http.post(`${BASE}/auth/login`, JSON.stringify({ user: __ENV.USER || 'demo', pass: 'x' }),
    { headers: { 'Content-Type': 'application/json' }, tags: { name: 'Login' } });
  check(res, { 'is 200': (r) => r.status === 200, 'has token': (r) => r.json('access_token') !== undefined });
  return res.json('access_token');
}
export default function () {
  const token = login();
  const params = { headers: { Authorization: `Bearer ${token}` } };
  group('Shop', function () {
    let list = http.get(BASE + '/products?page=1', params);
    check(list, { 'list ok': (r) => r.status == 200, 'has items': (r) => r.body.includes('items'),
                  'fast': r => r.timings.duration < 400, 'no error': (r) => !r.body.includes('error') });
    const id = list.json().items[0].id;
    sleep(Math.random() * 3 + 1);
    http.del(`${BASE}/cart/${id}`, null, params);
    http.head(`${BASE}/health`);
  });
  sleep(1);
}
"""


def test_js_reader_and_helpers():
    assert read_js("__ENV.BASE || 'http://x'") == "http://x"
    assert read_js("`${A}/p/${vars.order_id}`", {"A": "http://h"}) == "http://h/p/${order_id}"
    assert read_js("{a: 1, 'b': [true, null], c: {d: 'e'}}") == {"a": 1, "b": [True, None], "c": {"d": "e"}}
    assert duration_seconds("1m30s") == 90 and duration_seconds("500ms") == 1 and duration_seconds("x") is None
    assert sleep_range("Math.random() * 2 + 1", {}) == (1.0, 3.0) and sleep_range("0.5", {}) == (0.5, 0.5)


def test_explain_reads_requests_load_and_rules():
    result = explain_script(HAND)
    assert result["target"] == "https://api.acme.io"
    assert [(r["method"], r["url"]) for r in result["requests"]] == [
        ("POST", "https://api.acme.io/auth/login"),
        ("GET", "https://api.acme.io/products?page=1"),
        ("DELETE", "https://api.acme.io/cart/${id}"),
        ("HEAD", "https://api.acme.io/health"),
    ]
    assert result["requests"][0]["name"] == "Login"
    assert result["load"]["peak_users"] == 20 and result["load"]["total_seconds"] == 300
    assert [t["condition"] for t in result["thresholds"]] == ["p(95)<800", "avg<300", "rate<0.01", "rate>0.99"]
    assert result["thresholds"][0]["meaning"] == "95% of requests finish in under 800 ms."
    assert "4 requests" in result["summary"] and "peak 20" in result["summary"]
    assert any("BASE_URL" in note for note in result["notes"])


def test_extract_plan_from_a_hand_written_script():
    model, warnings = extract_plan(HAND, test_name="Shop")
    assert model.target_base_url == "https://api.acme.io" and model.test_name == "Shop"
    [journey] = model.scenarios
    assert [(s.method.value, s.path) for s in journey.steps] == [
        ("POST", "/auth/login"),
        ("GET", "/products?page=1"),
        ("DELETE", "/cart/${id}"),
        ("HEAD", "/health"),
    ]
    login, products, _, _ = journey.steps
    assert login.body == {"user": "demo", "pass": "x"}
    assert login.extract == [Extract(var="token", source="json", path="access_token")]
    assert products.extract == [Extract(var="id", source="json", path="items[0].id")]
    assert {(a.kind, a.value) for a in products.assertions} == {
        ("status", "200"),
        ("body_contains", "items"),
        ("response_time", "400"),
        ("not_contains", "error"),
    }
    assert model.headers == {}
    assert products.headers == {"Authorization": "Bearer ${token}"}
    assert journey.steps[-1].headers == {}
    assert (journey.think_time.min_seconds, journey.think_time.max_seconds) == (1.0, 4.0)
    assert [s.target_users for s in model.load_profile.stages] == [20, 20, 0]
    assert {t.metric for t in model.thresholds} == {"p95_ms", "avg_ms", "error_rate", "checks_rate"}
    assert all("HEAD /health" not in w for w in warnings)
    assert all("checks: rate>0.99" not in w for w in warnings)


def test_generated_scripts_round_trip():
    original = plan()
    script = generate_script(PlanArtifact(load_model=original), tool="k6").content
    model, _ = extract_plan(script)
    assert diff_dicts(original, model) == []


@pytest.mark.parametrize(
    "options, expected",
    [
        ("{ vus: 5, duration: '2m' }", ("constant-vus", 5, 120)),
        (
            "{ scenarios: { s: { executor: 'constant-arrival-rate', rate: 20, timeUnit: '1s', duration: '1m', "
            "preAllocatedVUs: 15 } } }",
            ("constant-arrival-rate", 15, 60),
        ),
        ("{ iterations: 50, vus: 5 }", ("shared-iterations", 5, 600)),
        (
            "{ scenarios: { a: { executor: 'ramping-arrival-rate', startRate: 1, preAllocatedVUs: 4, "
            "stages: [{ duration: '30s', target: 10 }] } } }",
            ("ramping-arrival-rate", 4, 30),
        ),
    ],
)
def test_extract_plan_reads_executors(options, expected):
    script = (
        "import http from 'k6/http';\nexport const options = "
        + options
        + ";\nexport default function () { http.get('http://h.test/'); }"
    )
    model, _ = extract_plan(script)
    profile = model.load_profile
    assert (profile.executor, profile.peak_users, profile.total_seconds) == expected


def test_extract_plan_uses_k6_scenarios_as_journeys():
    script = """
import http from 'k6/http';
export const options = { scenarios: {
  browse: { executor: 'ramping-vus', exec: 'browse', stages: [{ duration: '1m', target: 30 }] },
  buy: { executor: 'ramping-vus', exec: 'buy', stages: [{ duration: '1m', target: 10 }] } } };
export function browse() { http.get(`${__ENV.BASE_URL}/products`); }
export function buy() { http.post(`${__ENV.BASE_URL}/orders`, JSON.stringify({ sku: 1 })); }
"""
    model, warnings = extract_plan(script, target_base_url="http://shop.test")
    assert [(s.name, s.weight) for s in model.scenarios] == [("browse", 30.0), ("buy", 10.0)]
    assert model.load_profile.peak_users == 40 and model.target_base_url == "http://shop.test"
    no_host, warnings = extract_plan(script)
    assert no_host.target_base_url == "http://localhost" and any("BASE_URL" in w for w in warnings)


def test_scripts_without_requests_are_refused():
    with pytest.raises(K6ParseError, match="No HTTP requests"):
        extract_plan("export default function () { console.log('hi') }")


# ------------------------------------------------------------------------------------ validation help


def test_known_validation_messages_are_explained():
    path = explain_error("path must start with '/': got 'orders'")
    assert path["suggested_fix"] == "Change it to “/orders”." and path["source"] == "rules"
    missing = explain_error(
        {"loc": ["body", "load_model", "scenarios", 0, "steps", 1, "path"], "msg": "Field required", "type": "missing"},
        plan().model_dump(mode="json"),
    )
    assert missing["location"] == "Journey 1 “Checkout”, step 2 “Browse”, path"
    assert "missing" in missing["explanation"]
    review = explain_error(
        "Fix this before approving: ${coupon} in body.coupon has no source, so it would "
        "be sent empty. Capture it ... (2 more problems in Review.)"
    )
    assert "coupon" in review["suggested_fix"] and review["error"].startswith("${coupon}")
    unknown = explain_error("Something odd happened")
    assert unknown["source"] == "unknown" and unknown["suggested_fix"] is None


# ------------------------------------------------------------------------------------ API


class Fake:
    """A provider double that answers by response model; records what it was asked."""

    name = "fake"

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def structured(self, *, response_model, system, user):
        self.calls.append((response_model.__name__, user))
        return self.answer(response_model, user)


@pytest.fixture()
def api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from perfagent.api import assist_routes
    from perfagent.db import models as dbmodels
    from tests.test_api import FakeProvider, _make_engine

    # A throwaway database: never the workspace configured in .env.
    dbmodels._engine = None
    url = f"sqlite:///{tmp_path / 'assist.db'}"
    monkeypatch.setattr(dbmodels, "get_engine", lambda *_a, **_k: _make_engine(url))
    from perfagent.api import app as appmod

    importlib.reload(appmod)
    monkeypatch.setattr(appmod, "build_provider", lambda *_a, **_k: FakeProvider())
    state = {"provider": None}

    def provider():
        if state["provider"] is None:
            raise ValueError("OPENAI_API_KEY is not set (see .env).")
        return state["provider"]

    monkeypatch.setattr(assist_routes, "build_provider", provider)
    client = TestClient(appmod.app)
    client.state = state
    return client


def _saved_plan(api) -> str:
    from tests.test_api import _plan_body

    return api.post("/api/plan", json=_plan_body()).json()["plan_id"]


def test_plan_diff_endpoint(api):
    after = plan()
    after.scenarios[0].steps[1].assertions = []
    body = api.post(
        "/api/plan-diff", json={"before": plan().model_dump(mode="json"), "after": after.model_dump(mode="json")}
    ).json()
    assert body["counts"] == {"added": 0, "removed": 1, "changed": 0}
    assert body["changes"][0]["label"] == "Journey 'Checkout' step 2 'Browse': check removed (id exists)"


def test_ai_draft_is_kept_and_compared_after_edits(api, monkeypatch):
    from perfagent.api import app as appmod
    from tests.test_api import _plan_body

    drafted = api.post("/api/plan", json=_plan_body()).json()
    assert drafted["drafted_by"] == "ai" and drafted["ai_draft"]["scenarios"] == drafted["load_model"]["scenarios"]
    plan_id = drafted["plan_id"]
    assert api.get(f"/api/plans/{plan_id}").json()["changes_from_ai_draft"] == []

    edited = drafted["load_model"]
    edited["scenarios"][0]["steps"][0]["assertions"] = [{"kind": "status", "op": "eq", "value": "200"}]
    assert api.post(f"/api/plan/{plan_id}/generate", json={"tool": "k6", "load_model": edited}).status_code == 200
    saved = api.get(f"/api/plans/{plan_id}").json()
    assert [c["label"] for c in saved["changes_from_ai_draft"]] == [
        "Journey 'browse' step 1 'list': check added (status eq 200)"
    ]
    assert saved["ai_draft"] == drafted["ai_draft"]

    monkeypatch.setattr(appmod, "build_provider", lambda *_a, **_k: (_ for _ in ()).throw(ValueError("no key")))
    rules = api.post("/api/plan", json=_plan_body()).json()
    assert rules["drafted_by"] == "rules" and rules["ai_draft"] is None
    assert api.get(f"/api/plans/{rules['plan_id']}").json()["ai_draft"] is None


def _refine_answer(change):
    from perfagent.planner.refine import RefinedPlan

    def answer(response_model, user):
        assert response_model is RefinedPlan
        return RefinedPlan(load_model=change(), explanation="Added a check on the order id.")

    return answer


def test_refine_proposes_without_saving(api):
    plan_id = _saved_plan(api)
    before = api.get(f"/api/plans/{plan_id}").json()["load_model"]

    def change():
        model = LoadModel.model_validate(before)
        model.target_base_url = "http://<HOST_1>"  # what the AI saw; the guard restores it
        model.scenarios[1].steps[0].assertions.append(Assertion(kind="json_path", op="exists", path="order_id"))
        return model

    fake = Fake(_refine_answer(change))
    api.state["provider"] = GuardedProvider(fake)
    response = api.post(f"/api/plan/{plan_id}/refine", json={"instruction": "check that checkout returns an order id"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["proposed"]["target_base_url"] == before["target_base_url"]
    assert [c["label"] for c in body["changes"]] == ["Journey 'checkout' step 1 'pay': check added (order_id exists)"]
    assert body["explanation"] == "Added a check on the order id." and body["unchanged"] is False
    assert isinstance(body["findings"], list) and body["errors"] == 0
    assert "<HOST_1>" in fake.calls[0][1] and "127.0.0.1" not in fake.calls[0][1]
    assert api.get(f"/api/plans/{plan_id}").json()["load_model"] == before  # nothing saved

    # The edited plan in the browser is the base when it is sent along.
    edited = LoadModel.model_validate(before)
    edited.scenarios[1].steps[0].name = "Pay now"
    api.state["provider"] = Fake(_refine_answer(lambda: edited))
    body = api.post(
        f"/api/plan/{plan_id}/refine",
        json={"instruction": "keep it as is", "load_model": edited.model_dump(mode="json")},
    ).json()
    assert body["changes"] == [] and body["unchanged"] is True


def test_refine_refuses_new_hosts_and_needs_ai(api):
    plan_id = _saved_plan(api)
    fake = Fake(lambda *_: pytest.fail("the provider must not be called"))
    api.state["provider"] = fake
    refused = api.post(f"/api/plan/{plan_id}/refine", json={"instruction": "point the target at https://prod.acme.com"})
    assert refused.status_code == 400 and "prod.acme.com" in refused.json()["detail"]
    assert fake.calls == []

    api.state["provider"] = None
    missing = api.post(f"/api/plan/{plan_id}/refine", json={"instruction": "add think time"})
    assert missing.status_code == 503 and "AI is not set up" in missing.json()["detail"]
    assert api.post("/api/plan/nope/refine", json={"instruction": "x"}).status_code == 404

    def broken(*_):
        raise RuntimeError("network down")

    api.state["provider"] = Fake(broken)
    failed = api.post(f"/api/plan/{plan_id}/refine", json={"instruction": "add think time"})
    assert failed.status_code == 502 and "Try again" in failed.json()["detail"]


def test_refine_reverts_an_ai_host_change(api):
    plan_id = _saved_plan(api)
    before = api.get(f"/api/plans/{plan_id}").json()["load_model"]

    def change():
        model = LoadModel.model_validate(before)
        model.target_base_url = "https://elsewhere.example.com"
        return model

    api.state["provider"] = Fake(_refine_answer(change))
    body = api.post(f"/api/plan/{plan_id}/refine", json={"instruction": "tidy the plan"}).json()
    assert body["proposed"]["target_base_url"] == before["target_base_url"] and body["changes"] == []
    assert any("elsewhere.example.com" in note for note in body["notes"])


def test_explain_script_endpoint(api):
    from perfagent.api.assist_routes import ScriptNarrative

    plain = api.post("/api/scripts/explain", json={"script": HAND}).json()
    assert plain["ai_summary"] is None and plain["provider"] == "rules"
    assert plain["requests"][0] == {
        "method": "POST",
        "url": "https://api.acme.io/auth/login",
        "name": "Login",
        "function": "login",
    }
    fake = Fake(
        lambda model, user: ScriptNarrative(
            summary="Logs in, lists products, empties the cart.", risks=["A password is hard-coded."]
        )
    )
    api.state["provider"] = GuardedProvider(fake)
    enriched = api.post("/api/scripts/explain", json={"script": HAND}).json()
    assert enriched["ai_summary"] == "Logs in, lists products, empties the cart."
    assert enriched["ai_notes"] == ["A password is hard-coded."] and enriched["summary"] == plain["summary"]
    assert fake.calls[0][0] == "ScriptNarrative"

    api.state["provider"] = Fake(lambda *_: (_ for _ in ()).throw(RuntimeError("down")))
    fallback = api.post("/api/scripts/explain", json={"script": HAND}).json()
    assert fallback["ai_summary"] is None and any("unavailable" in n for n in fallback["notes"])
    assert api.post("/api/scripts/explain", json={"script": HAND, "kind": "locust"}).status_code == 400


def test_extract_plan_endpoint(api):
    body = api.post("/api/scripts/extract-plan", json={"script": HAND, "test_name": "Shop"}).json()
    assert body["load_model"]["test_name"] == "Shop" and len(body["load_model"]["scenarios"][0]["steps"]) == 4
    assert isinstance(body["findings"], list) and isinstance(body["warnings"], list)
    empty = api.post("/api/scripts/extract-plan", json={"script": "export default function () {}"})
    assert empty.status_code == 422 and "No HTTP requests" in empty.json()["detail"]
    bad = api.post("/api/scripts/extract-plan", json={"script": HAND, "target_base_url": "shop.test"})
    assert bad.status_code == 400


def test_uploaded_script_becomes_an_exportable_plan(api):
    script = (
        "import http from 'k6/http';\nimport { check } from 'k6';\n"
        "export const options = { vus: 2, duration: '30s', thresholds: { http_req_failed: ['rate<0.02'] } };\n"
        "export default function () {\n  const res = http.get(`${__ENV.BASE_URL}/health`);\n"
        "  check(res, { ok: (r) => r.status === 200 });\n}\n"
    )
    up = api.post(
        "/api/scripts/upload", json={"content": script, "target_base_url": "http://svc.test", "test_name": "Health"}
    ).json()
    proposal = api.post(f"/api/scripts/{up['script_id']}/extract-plan")
    assert proposal.status_code == 200, proposal.text
    body = proposal.json()
    assert body["plan_id"] == up["plan_id"] and body["accept"]["path"] == f"/api/plan/{up['plan_id']}/generate"
    model = body["load_model"]
    assert model["target_base_url"] == "http://svc.test" and model["test_name"] == "Health"
    assert model["scenarios"][0]["steps"][0]["path"] == "/health"
    assert "Journey 'uploaded' renamed to 'Main journey'" in [c["label"] for c in body["changes"]]
    # Nothing is saved until the plan is approved.
    assert api.get(f"/api/plans/{up['plan_id']}").json()["load_model"]["scenarios"][0]["name"] == "uploaded"

    approved = api.post(f"/api/plan/{up['plan_id']}/generate", json={"tool": "k6", "load_model": model})
    assert approved.status_code == 200, approved.text
    exported = api.post(
        f"/api/scripts/{approved.json()['script_id']}/export/zip", json={"framework_name": "fw", "test_name": "health"}
    )
    assert exported.status_code == 200, exported.text
    # The original upload still cannot be exported.
    original = api.post(f"/api/scripts/{up['script_id']}/export/zip", json={"framework_name": "fw", "test_name": "t"})
    assert original.status_code == 400 and "uploaded scripts" in original.json()["detail"]
    # Refining the placeholder plan of an upload is refused with a pointer to conversion.
    other = api.post("/api/scripts/upload", json={"content": script, "target_base_url": "http://svc.test"}).json()
    api.state["provider"] = Fake(lambda *_: pytest.fail("not called"))
    assert api.post(f"/api/plan/{other['plan_id']}/refine", json={"instruction": "x"}).status_code == 400


def test_validation_explain_endpoint(api):
    from perfagent.planner.validation_help import AiErrorHelp, AiValidationHelp

    errors = ["path must start with '/': got 'orders'", "Totally new problem"]
    plain = api.post("/api/validation/explain", json={"errors": errors}).json()
    assert [item["source"] for item in plain["items"]] == ["rules", "unknown"] and plain["ai_used"] is False

    fake = Fake(
        lambda model, user: AiValidationHelp(
            items=[AiErrorHelp(index=2, explanation="It is new.", suggested_fix="Do the new thing.")]
        )
    )
    api.state["provider"] = fake
    enriched = api.post(
        "/api/validation/explain", json={"errors": errors, "load_model": plan().model_dump(mode="json")}
    ).json()
    assert enriched["ai_used"] is True
    assert enriched["items"][1] | {} == {
        "error": "Totally new problem",
        "location": None,
        "explanation": "It is new.",
        "suggested_fix": "Do the new thing.",
        "source": "ai",
    }
    assert enriched["items"][0]["source"] == "rules"
    assert "2. Totally new problem" in fake.calls[0][1] and "1. path" not in fake.calls[0][1]
    assert api.post("/api/validation/explain", json={"errors": []}).status_code == 422


def test_assist_routes_are_registered_for_managed_workspaces():
    from perfagent.api.project_access import _PROJECT_ROUTES, _WORKSPACE_ROUTES

    for path in ("/api/plan-diff", "/api/scripts/explain", "/api/scripts/extract-plan", "/api/validation/explain"):
        assert ("POST", path) in _WORKSPACE_ROUTES
    assert _PROJECT_ROUTES[("POST", "/api/plan/{plan_id}/refine")] == ("plan_id", "editor")
    assert _PROJECT_ROUTES[("POST", "/api/scripts/{script_id}/extract-plan")] == ("script_id", "editor")


# ------------------------------------------------------------------ plain load changes (no AI)


def _rate_plan(rate=50, seconds=300) -> LoadModel:
    from perfagent.contracts.load_model import ExecutorOptions, RateStage

    ramp = seconds // 5
    return plan(
        load_profile=LoadProfile(
            stages=[Stage(duration_seconds=seconds, target_users=rate)],
            target_request_rate=rate,
            pre_allocated_vus=rate,
            executor_options=ExecutorOptions(
                executor="ramping-arrival-rate",
                rate_stages=[
                    RateStage(duration_seconds=ramp, target_rate=rate),
                    RateStage(duration_seconds=seconds - 2 * ramp, target_rate=rate),
                    RateStage(duration_seconds=ramp, target_rate=0),
                ],
            ),
        ),
        success_criteria=[{"text": "Sustains 50 req/s", "links": ["traffic"]}],
    )


def test_a_plain_rate_change_is_made_by_code():
    from perfagent.planner.refine import load_change

    model, explanation = load_change(_rate_plan(), "Run at 5 requests per second for 30 seconds.")
    profile = model.load_profile
    assert profile.target_request_rate == 5 and profile.total_seconds == 30
    assert [(s.duration_seconds, s.target_rate) for s in profile.executor_options.rate_stages] == [
        (6, 5),
        (18, 5),
        (6, 0),
    ]
    assert model.success_criteria[0].text == "Sustains 5 req/s"
    assert explanation.startswith("Changed the load to 5 requests per second for 30 s")
    assert model.scenarios == _rate_plan().scenarios and model.thresholds == _rate_plan().thresholds
    assert labels(_rate_plan(), model) == [
        "Load: length changed from 5 min to 30 s",
        "Load: requests per second changed from 50 to 5",
        "Load: shape changed from ramp to 50/s over 60 s, hold 50/s for 3 min, ramp down over 60 s"
        " to ramp to 5/s over 6 s, hold 5/s for 18 s, ramp down over 6 s",
    ]

    only_length = load_change(_rate_plan(), "make it 2 minutes")[0].load_profile
    assert only_length.target_request_rate == 50 and only_length.total_seconds == 120
    assert load_change(_rate_plan(), "20 rps")[0].load_profile.total_seconds == 300

    with pytest.raises(RefineRejected, match="at least 5 seconds"):
        load_change(_rate_plan(), "5 requests per second for 2 seconds")


def test_a_plain_user_change_keeps_the_ramp_shape():
    from perfagent.planner.refine import load_change

    base = plan(
        load_profile=LoadProfile(
            stages=[
                Stage(duration_seconds=60, target_users=10),
                Stage(duration_seconds=240, target_users=10),
                Stage(duration_seconds=60, target_users=0),
            ]
        )
    )
    model, explanation = load_change(base, "20 users for 6 minutes")
    assert [(s.duration_seconds, s.target_users) for s in model.load_profile.stages] == [(60, 20), (240, 20), (60, 0)]
    assert "up to 20 virtual users for 6 min" in explanation


def test_anything_more_than_load_goes_to_the_ai():
    from perfagent.planner.refine import load_change

    for instruction in (
        "add think time",
        "5 requests per second and add a check on the order id",
        "remove step 3 and run for 30 seconds",
        "keep it as is",
    ):
        assert load_change(_rate_plan(), instruction) is None, instruction
    # Users on a requests-per-second test is a different kind of test: the AI explains it.
    assert load_change(_rate_plan(), "50 users") is None


def test_refine_route_changes_load_without_the_ai(api):
    plan_id = _saved_plan(api)
    before = api.get(f"/api/plans/{plan_id}").json()["load_model"]
    api.state["provider"] = None  # works with no AI set up
    body = api.post(f"/api/plan/{plan_id}/refine", json={"instruction": "20 users for 2 minutes"})
    assert body.status_code == 200, body.text
    data = body.json()
    assert data["proposed"]["load_profile"]["stages"][-1]["target_users"] >= 0
    assert data["provider"] == "" and data["changes"] and data["explanation"].startswith("Changed the load")
    assert api.get(f"/api/plans/{plan_id}").json()["load_model"] == before  # nothing saved


def test_script_upload_and_edit_refuse_oversized_content(api):
    from perfagent.api.app import MAX_SCRIPT_BODY_CHARS

    huge = "//" + "x" * MAX_SCRIPT_BODY_CHARS
    assert (
        api.post("/api/scripts/upload", json={"content": huge, "target_base_url": "http://svc.test"}).status_code == 422
    )
    assert api.post("/api/scripts/any-id/edit", json={"content": huge}).status_code == 422
