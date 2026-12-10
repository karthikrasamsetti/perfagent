"""Migration fidelity: what a k6 script keeps, approximates or drops when it becomes a plan.

Static analysis only; nothing is run and no network is used.
"""

from __future__ import annotations

from perfagent.contracts.artifacts import PlanArtifact
from perfagent.contracts.load_model import (
    Assertion,
    Extract,
    LoadModel,
    LoadProfile,
    Scenario,
    Stage,
    Step,
    ThinkTime,
)
from perfagent.generator import generate_script
from perfagent.importers.k6_script import (
    FIDELITY_AREAS,
    FIDELITY_STATUSES,
    extract_plan,
    extract_plan_report,
    fidelity_summary,
)
from tests.test_ai_assist import api  # noqa: F401  (shared throwaway-database client)

MIGRATE = r"""
import http from 'k6/http';
import ws from 'k6/ws';
import { check, sleep, group } from 'k6';
import { Trend, Rate } from 'k6/metrics';
import { SharedArray } from 'k6/data';
import { findBetween } from 'https://jslib.k6.io/k6-utils/1.4.0/index.js';
const users = new SharedArray('users', () => JSON.parse(open('./users.json')));
const cartTime = new Trend('cart_time');
const errors = new Rate('errors');
export const options = {
  stages: [{ duration: '30s', target: 10 }, { duration: '1m', target: 10 }],
  thresholds: {
    http_req_duration: ['p(95)<500', 'p(75)<300'],
    errors: ['rate<0.05'],
    cart_time: ['p(95)<200'],
    'http_req_duration{name:Cart}': ['p(99)<900'],
  },
  discardResponseBodies: false,
};
export function setup() { http.get('https://shop.test/warmup'); }
export default function () {
  const login = http.post('https://shop.test/login', JSON.stringify({ user: 'a' }), { tags: { name: 'Login' } });
  check(login, {
    'logged in': (r) => r.status === 200,
    'has items': (r) => r.json('items').length > 0,
    'quick': (r) => r.timings.duration <= 300,
    'header': (r) => r.headers['X-A'] === 'b',
  });
  const token = login.json('auth.token');
  const csrf = login.body.match(/name="csrf" value="([^"]+)"/)[1];
  const sid = findBetween(login.body, 'sid=', ';');
  const whole = login.json();
  sleep(1);
  const cart = http.get('https://shop.test/cart', { tags: { name: 'Cart' } });
  cartTime.add(cart.timings.duration);
  check(cart.status, { 'number ok': (s) => s === 200 });
  sleep(2);
  ws.connect('wss://shop.test/live', {}, function (socket) { socket.close(); });
}
"""


def rows(script: str, **kwargs) -> list[dict]:
    return extract_plan_report(script, **kwargs)[2]


def find(fidelity: list[dict], area: str, item: str) -> dict:
    matches = [row for row in fidelity if row["area"] == area and item in row["item"]]
    assert matches, f"no {area} row for {item!r}: {[r['item'] for r in fidelity if r['area'] == area]}"
    return matches[0]


def test_rows_have_the_documented_shape_and_order():
    fidelity = rows(MIGRATE)
    assert fidelity
    for row in fidelity:
        assert set(row) == {"area", "item", "status", "source", "result", "note"}
        assert row["area"] in FIDELITY_AREAS and row["status"] in FIDELITY_STATUSES
        assert row["item"] and row["source"] and row["result"]
        if row["status"] != "preserved":
            assert row["note"] or row["result"], row
    order = [FIDELITY_AREAS.index(row["area"]) for row in fidelity]
    assert order == sorted(order)
    assert rows(MIGRATE) == fidelity  # deterministic


def test_checks_are_preserved_changed_or_unsupported():
    fidelity = rows(MIGRATE)
    exact = find(fidelity, "checks", "Login: logged in")
    assert (exact["status"], exact["result"]) == ("preserved", "Status is 200")
    approximated = find(fidelity, "checks", "Login: has items")
    assert approximated["status"] == "changed" and "present" in approximated["note"]
    assert approximated["result"] == "JSON field items exists"
    at_most = find(fidelity, "checks", "Login: quick")
    assert at_most["status"] == "changed" and at_most["result"] == "Response time under 300 ms"
    header = find(fidelity, "checks", "Login: header")
    assert header["status"] == "unsupported"
    computed = [r for r in fidelity if r["area"] == "checks" and "cart.status" in r["source"]]
    assert computed and computed[0]["status"] == "unsupported"


def test_stages_become_the_load_profile():
    model, _, fidelity = extract_plan_report(MIGRATE)
    load = find(fidelity, "load", "Load profile")
    assert load["status"] == "preserved"
    assert "peak 10" in load["source"] and "peak 10 users" in load["result"]
    assert [s.target_users for s in model.load_profile.stages] == [10, 10]


def test_sleep_preserves_position_and_reports_unrepresentable_pacing():
    fidelity = rows(MIGRATE)
    pacing = find(fidelity, "pacing", "Main journey: think time")
    assert pacing["status"] == "preserved"
    assert "Login: 1 s" in pacing["result"] and "Cart: 2 s" in pacing["result"]

    once = (
        "import http from 'k6/http';\nimport { sleep } from 'k6';\nexport default function () {\n"
        "  http.get('http://h.test/a'); sleep(1);\n  http.get('http://h.test/b'); sleep(1);\n}\n"
    )
    model, _, same = extract_plan_report(once)
    assert find(same, "pacing", "think time")["status"] == "preserved"
    assert model.scenarios[0].think_time == ThinkTime(min_seconds=1, max_seconds=1)

    end_only = (
        "import http from 'k6/http';\nimport { sleep } from 'k6';\nexport default function () {\n"
        "  http.get('http://h.test/a'); http.get('http://h.test/b'); http.get('http://h.test/c');\n"
        "  sleep(3);\n}\n"
    )
    model, _, report = extract_plan_report(end_only)
    assert find(report, "pacing", "think time")["status"] == "preserved"
    assert [step.think_time.max_seconds for step in model.scenarios[0].steps] == [0, 0, 3]
    leading = end_only.replace("  http.get", "  sleep(1); http.get", 1)
    assert find(rows(leading), "pacing", "think time")["status"] == "changed"

    runtime = (
        "import http from 'k6/http';\nimport { sleep } from 'k6';\nexport default function () {\n"
        "  http.get('http://h.test/a'); sleep(pace());\n}\n"
    )
    assert find(rows(runtime), "pacing", "Pause in default")["status"] == "unsupported"


def test_shared_array_and_environment_are_data_rows():
    fidelity = rows(MIGRATE)
    data = find(fidelity, "data", "./users.json")
    assert data["status"] == "unsupported" and "SharedArray" in data["source"]
    assert "upload" in data["result"]
    env = "import http from 'k6/http';\nexport default function () { http.get(`${__ENV.BASE_URL}/x`); }\n"
    assert find(rows(env, target_base_url="http://h.test"), "data", "Environment")["status"] == "changed"


def test_correlation_captures():
    model, _, fidelity = extract_plan_report(MIGRATE)
    login = model.scenarios[0].steps[0]
    assert Extract(var="token", source="json", path="auth.token") in login.extract
    assert Extract(var="csrf", source="regex", path='name="csrf" value="([^"]+)"') in login.extract
    assert Extract(var="sid", source="regex", path="sid=(.*?);") in login.extract
    assert find(fidelity, "correlation", "Login: token")["status"] == "preserved"
    assert find(fidelity, "correlation", "Login: csrf")["status"] == "preserved"
    between = find(fidelity, "correlation", "Login: sid")
    assert between["status"] == "changed" and "regular expression" in between["note"]
    whole = [r for r in fidelity if r["area"] == "correlation" and "login.json()" in r["source"]]
    assert whole and whole[0]["status"] == "unsupported"


def test_unsupported_protocols_metrics_lifecycle_and_options():
    fidelity = rows(MIGRATE)
    assert find(fidelity, "other", "WebSocket")["status"] == "unsupported"
    assert find(fidelity, "other", "Custom Trend 'cart_time'")["status"] == "unsupported"
    assert find(fidelity, "other", "Custom Rate 'errors'")["status"] == "changed"
    assert find(fidelity, "other", "options.discardResponseBodies")["status"] == "unsupported"
    assert find(fidelity, "setup", "setup()")["status"] == "unsupported"
    warmup = find(fidelity, "requests", "GET warmup")
    assert warmup["status"] == "unsupported" and "setup()" in warmup["note"]
    grpc = (
        "import http from 'k6/http';\nimport grpc from 'k6/net/grpc';\n"
        "export default function () { http.get('http://h.test/'); }\n"
    )
    assert find(rows(grpc), "other", "gRPC")["status"] == "unsupported"


def test_thresholds_rows():
    model, _, fidelity = extract_plan_report(MIGRATE)
    statuses = {(r["source"], r["status"]) for r in fidelity if r["area"] == "thresholds"}
    assert statuses == {
        ("http_req_duration: p(95)<500", "preserved"),
        ("http_req_duration: p(75)<300", "unsupported"),
        ("errors: rate<0.05", "changed"),
        ("cart_time: p(95)<200", "unsupported"),
        ("http_req_duration{name:Cart}: p(99)<900", "preserved"),
    }
    assert {(t.metric, t.step) for t in model.thresholds} == {("p95_ms", ""), ("error_rate", ""), ("p99_ms", "Cart")}
    same_metric, _, _ = extract_plan_report(MIGRATE.replace("p(99)<900", "p(95)<900"))
    assert [t.step for t in same_metric.thresholds if t.metric == "p95_ms"] == ["", "Cart"]
    ambiguous = rows(MIGRATE.replace("name: 'Login'", "name: 'Cart'"))
    assert find(ambiguous, "thresholds", "name:Cart")["status"] == "unsupported"


def test_abort_on_fail_is_carried_over():
    script = (
        "import http from 'k6/http';\nexport const options = { thresholds: { http_req_failed: "
        "[{ threshold: 'rate<0.1', abortOnFail: true }] } };\n"
        "export default function () { http.get('http://h.test/'); }\n"
    )
    model, _ = extract_plan(script)
    assert model.thresholds[0].abort_on_fail is True


def test_k6_scenarios_become_weighted_journeys_with_graceful_stop():
    script = """
import http from 'k6/http';
export const options = { scenarios: {
  browse: { executor: 'ramping-vus', exec: 'browse', gracefulStop: '10s', startTime: '30s',
            stages: [{ duration: '1m', target: 30 }] },
  buy: { executor: 'ramping-vus', exec: 'buy', gracefulStop: '20s', stages: [{ duration: '1m', target: 10 }] } } };
export function browse() { http.get('http://shop.test/products'); }
export function buy() { http.post('http://shop.test/orders', JSON.stringify({ sku: 1 })); }
"""
    model, _, fidelity = extract_plan_report(script)
    assert model.load_profile.graceful_stop_seconds == 20
    stop = find(fidelity, "load", "gracefulStop")
    assert stop["status"] == "changed" and "longest" in stop["note"]
    assert find(fidelity, "load", "browse: startTime")["status"] == "unsupported"
    mix = find(fidelity, "journeys", "k6 scenarios")
    assert mix["status"] == "changed" and "browse 30" in mix["result"] and "buy 10" in mix["result"]


def test_groups_requests_and_summary():
    fidelity = rows(MIGRATE)
    assert find(fidelity, "requests", "Login")["status"] == "preserved"
    assert find(fidelity, "requests", "Cart")["status"] == "preserved"
    summary = fidelity_summary(fidelity)
    assert summary["total"] == len(fidelity)
    assert summary["preserved"] + summary["changed"] + summary["unsupported"] == summary["total"]
    assert summary["areas"]["checks"] == {"preserved": 1, "changed": 2, "unsupported": 2}
    grouped = (
        "import http from 'k6/http';\nimport { group } from 'k6';\nexport default function () {\n"
        "  group('Browse', () => { http.get('http://h.test/a'); });\n"
        "  group('Buy', () => { http.post('http://h.test/b', '{}'); });\n}\n"
    )
    assert find(rows(grouped), "journeys", "group('Browse')")["status"] == "changed"


def test_generated_plan_migrates_its_core_without_loss():
    original = LoadModel(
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
                        assertions=[Assertion(kind="status", value="200")],
                    ),
                    Step(name="Browse", path="/products"),
                ],
                think_time=ThinkTime(min_seconds=1, max_seconds=2),
            )
        ],
        load_profile=LoadProfile(stages=[Stage(duration_seconds=60, target_users=10)]),
    )
    script = generate_script(PlanArtifact(load_model=original), tool="k6").content
    fidelity = rows(script)
    core = [r for r in fidelity if r["area"] in ("requests", "checks", "correlation", "pacing", "load")]
    assert core and all(r["status"] == "preserved" for r in core), [r for r in core if r["status"] != "preserved"]


# ------------------------------------------------------------------------------------ API


def test_both_extract_endpoints_return_fidelity(api):  # noqa: F811
    body = api.post("/api/scripts/extract-plan", json={"script": MIGRATE}).json()
    assert body["fidelity"] == rows(MIGRATE)
    summary = body["fidelity_summary"]
    assert summary == fidelity_summary(body["fidelity"]) and summary["unsupported"] > 0
    assert {"load_model", "findings", "errors", "warnings"} <= set(body)

    up = api.post(
        "/api/scripts/upload", json={"content": MIGRATE, "target_base_url": "http://svc.test", "test_name": "Shop"}
    ).json()
    saved = api.post(f"/api/scripts/{up['script_id']}/extract-plan")
    assert saved.status_code == 200, saved.text
    saved_body = saved.json()
    assert saved_body["fidelity"] == body["fidelity"]
    assert saved_body["fidelity_summary"]["total"] == len(body["fidelity"])
    assert "changes" in saved_body and "accept" in saved_body


def test_scenario_check_rate_keeps_journey_and_http_latency_requires_review():
    script = """
import http from 'k6/http';
export const options = {
  scenarios: { cart: {executor:'constant-vus', vus:1, duration:'5s', exec:'browse'} },
  thresholds: {'checks{scenario:cart}':['rate>0.99'], 'http_req_duration{scenario:cart}':['p(95)<300']}
};
export function browse() { http.get('https://shop.test/cart'); }
"""
    model, _, report = extract_plan_report(script)
    assert [(t.metric, t.journey) for t in model.thresholds] == [("checks_rate", "cart")]
    assert find(report, "thresholds", "checks{scenario:cart}")["status"] == "changed"
    row = find(report, "thresholds", "http_req_duration{scenario:cart}")
    assert row["status"] == "unsupported" and "individual HTTP requests" in row["note"]
