"""Where each ${value} comes from: bound from evidence, guessed with a Review warning, and
kept in the tester's order (the five AI capture cases from the evaluation)."""

from __future__ import annotations

from perfagent.contracts.load_model import Extract
from perfagent.planner.evidence import infer_captures
from perfagent.planner.planner import draft_plan_without_ai
from perfagent.planner.review import blocking, review_plan
from perfagent.planner.spec import PlanRequest


def _request(endpoints, **extra) -> PlanRequest:
    return PlanRequest(
        target_base_url="https://shop.example.test",
        goal="g",
        max_users=5,
        duration_seconds=60,
        endpoints=endpoints,
        **extra,
    )


def _captures(model):
    return {e.var: (st.method.value + " " + st.path, e) for st in model.scenarios[0].steps for e in st.extract}


def test_documented_fields_are_bound_without_a_warning():
    request = _request(
        [
            {"method": "GET", "path": "/products", "response_fields": ["items[].id", "items[].name"]},
            {
                "method": "POST",
                "path": "/cart",
                "example_body": {"sku": "${product_id}"},
                "response_fields": ["cart_id", "total"],
            },
            {"method": "POST", "path": "/checkout", "example_body": {"cart_id": "${cart_id}"}},
        ]
    )
    model = draft_plan_without_ai(request).load_model
    caps = _captures(model)
    assert caps["product_id"][0] == "GET /products"
    assert (caps["product_id"][1].path, caps["product_id"][1].pick, caps["product_id"][1].item_field) == (
        "items",
        "random",
        "id",
    )
    assert caps["cart_id"][0] == "POST /cart" and caps["cart_id"][1].path == "cart_id"
    assert not any(e.inferred for _, e in caps.values())
    assert not [f for f in review_plan(model) if f.code == "inferred_capture"]


def test_a_tester_check_counts_as_evidence():
    request = _request(
        [
            {
                "method": "POST",
                "path": "/devices/register",
                "example_body": {"serial": "${uuid}"},
                "assertions": [{"kind": "json_path", "op": "exists", "path": "device_id"}],
            },
            {"method": "POST", "path": "/telemetry", "example_body": {"device_id": "${device_id}"}},
        ]
    )
    caps = _captures(draft_plan_without_ai(request).load_model)
    assert caps["device_id"][1].path == "device_id" and not caps["device_id"][1].inferred


def test_guesses_are_marked_and_reviewed_but_do_not_block():
    request = _request(
        [
            {"method": "GET", "path": "/flights/search?from=LHR&to=JFK"},
            {"method": "POST", "path": "/bookings", "example_body": {"flight_id": "${flight_id}"}},
            {"method": "GET", "path": "/bookings/${booking_id}"},
        ]
    )
    model = draft_plan_without_ai(request).load_model
    caps = _captures(model)
    assert caps["flight_id"][0].startswith("GET /flights/search") and caps["flight_id"][1].inferred
    assert caps["booking_id"][0] == "POST /bookings" and caps["booking_id"][1].path == "id"
    findings = review_plan(model)
    warned = [f for f in findings if f.code == "inferred_capture"]
    assert len(warned) == 2 and all(f.severity == "warning" for f in warned)
    assert "guess" in warned[0].message and not blocking(findings)
    # the saved plan keeps the mark; a confirmed capture drops it from the saved form
    assert caps["booking_id"][1].model_dump()["inferred"] is True
    assert "inferred" not in Extract(var="x", path="id").model_dump()


def test_a_request_that_uses_the_value_is_never_its_source():
    request = _request(
        [
            {"method": "GET", "path": "/clinics"},
            {"method": "GET", "path": "/clinics/${clinic_id}/slots"},
            {"method": "POST", "path": "/appointments", "example_body": {"slot_id": "${slot_id}"}},
        ]
    )
    caps = _captures(draft_plan_without_ai(request).load_model)
    assert caps["clinic_id"][0] == "GET /clinics"
    assert caps["slot_id"][0] == "GET /clinics/${clinic_id}/slots"


def test_sign_in_token_becomes_the_authorization_header_unless_auth_is_already_set():
    endpoints = [
        {"method": "POST", "path": "/login", "example_body": {"email": "a@b.test"}},
        {"method": "GET", "path": "/courses"},
    ]
    model = draft_plan_without_ai(_request(endpoints)).load_model
    assert model.headers.get("Authorization") == "Bearer ${token}"
    assert "cookie" in next(f.message for f in review_plan(model) if f.code == "inferred_capture")
    model = (
        draft_plan_without_ai(_request(endpoints, headers={"Cookie": "session=abc"})).load_model
        if "headers" in PlanRequest.model_fields
        else None
    )
    if model is not None:
        assert "token" not in _captures(model)


def test_a_journey_that_uses_a_value_too_early_goes_back_to_the_tester_order():
    request = _request(
        [
            {"method": "POST", "path": "/devices/register", "response_fields": ["device_id"]},
            {"method": "POST", "path": "/telemetry", "example_body": {"device_id": "${device_id}"}},
        ]
    )
    model = draft_plan_without_ai(request).load_model
    steps = model.scenarios[0].steps
    steps.reverse()  # as an AI draft might return them
    infer_captures(model, request)
    assert [s.path for s in model.scenarios[0].steps] == ["/devices/register", "/telemetry"]
    assert not [f for f in review_plan(model) if f.code == "capture_order"]


def test_writes_always_get_a_response_check():
    request = _request([{"method": "POST", "path": "/appointments", "example_body": {"a": 1}}])
    step = draft_plan_without_ai(request).load_model.scenarios[0].steps[0]
    assert [(a.kind, a.op, a.value) for a in step.assertions] == [("status", "lt", "400")]


def test_a_split_draft_still_runs_the_whole_flow_in_one_journey():
    """The AI split checkout into Browse and Checkout and left the product page out of
    Checkout; the Checkout journey gets it back, in the tester's order."""
    from perfagent.contracts.load_model import Scenario

    request = _request(
        [
            {"method": "GET", "path": "/products"},
            {"method": "GET", "path": "/products/${product_id}"},
            {"method": "POST", "path": "/cart", "example_body": {"sku": "${product_id}"}},
            {"method": "POST", "path": "/checkout", "example_body": {"cart_id": "${cart_id}"}},
        ]
    )
    model = draft_plan_without_ai(request).load_model
    full = model.scenarios[0]
    browse = Scenario(
        name="Browse", weight=0.8, think_time=full.think_time, steps=[s.model_copy(deep=True) for s in full.steps[:2]]
    )
    buy = Scenario(
        name="Checkout",
        weight=0.2,
        think_time=full.think_time,
        steps=[full.steps[i].model_copy(deep=True) for i in (0, 2, 3)],
    )
    model.scenarios = [browse, buy]
    infer_captures(model, request)
    assert [s.path for s in model.scenarios[1].steps] == ["/products", "/products/${product_id}", "/cart", "/checkout"]
    assert [s.path for s in model.scenarios[0].steps] == ["/products", "/products/${product_id}"]
