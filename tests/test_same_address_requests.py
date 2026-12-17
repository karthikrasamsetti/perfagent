"""Requests that share a method and address (GraphQL) keep their own body, checks and order."""

from __future__ import annotations

import pytest

from perfagent.contracts.load_model import (
    HttpMethod,
    LoadModel,
    LoadProfile,
    LoadProfileType,
    Scenario,
    Stage,
    Step,
)
from perfagent.planner.assumptions import plan_assumptions
from perfagent.planner.planner import DraftEndpointMismatch, draft_plan, draft_plan_without_ai
from perfagent.planner.review_sources import draft_review_sources
from perfagent.planner.spec import EndpointSpec, PlanRequest, step_endpoints

SIGN_IN = {"query": 'mutation { tokenCreate(email: "a@b.c", password: "x") { token } }'}
PRODUCTS = {"query": "{ products(first: 10) { edges { node { id } } } }"}
ME = {"query": "{ me { email } }"}


def _graphql_request(**extra) -> PlanRequest:
    return PlanRequest(
        target_base_url="http://127.0.0.1:8024",
        goal="Shoppers sign in, browse and see their account",
        max_users=5,
        duration_seconds=60,
        endpoints=[
            EndpointSpec(
                method=HttpMethod.POST,
                path="/graphql/",
                description="Sign in",
                example_body=SIGN_IN,
                response_fields=["data.tokenCreate.token"],
            ),
            EndpointSpec(method=HttpMethod.POST, path="/graphql/", description="Products", example_body=PRODUCTS),
            EndpointSpec(
                method=HttpMethod.POST,
                path="/graphql/",
                description="My account",
                example_body=ME,
                headers={"Authorization": "Bearer ${token}"},
            ),
        ],
        **extra,
    )


def _bodies(model: LoadModel) -> list:
    return [step.body for step in model.scenarios[0].steps]


def test_rules_draft_keeps_each_body():
    model = draft_plan_without_ai(_graphql_request()).load_model
    assert _bodies(model) == [SIGN_IN, PRODUCTS, ME]


def test_rate_based_draft_keeps_each_body():
    model = draft_plan_without_ai(_graphql_request(target_request_rate=5)).load_model
    assert _bodies(model) == [SIGN_IN, PRODUCTS, ME]


def test_token_is_captured_from_the_exact_reply_field():
    model = draft_plan_without_ai(_graphql_request()).load_model
    sign_in = model.scenarios[0].steps[0]
    capture = next(e for e in sign_in.extract if e.var == "token")
    assert capture.path == "data.tokenCreate.token"
    assert not capture.inferred


def test_exact_field_capture_for_a_name_without_id_suffix():
    """Juice Shop returns the basket id as authentication.bid."""
    request = PlanRequest(
        target_base_url="http://127.0.0.1:8021",
        goal="Sign in and view the basket",
        max_users=5,
        duration_seconds=60,
        endpoints=[
            EndpointSpec(
                method=HttpMethod.POST,
                path="/rest/user/login",
                example_body={"email": "jim@juice-sh.op", "password": "x"},
                response_fields=["authentication.token", "authentication.bid"],
            ),
            EndpointSpec(method=HttpMethod.GET, path="/rest/basket/${bid}"),
        ],
    )
    model = draft_plan_without_ai(request).load_model
    login = model.scenarios[0].steps[0]
    bid = next(e for e in login.extract if e.var == "bid")
    assert bid.path == "authentication.bid" and not bid.inferred


def test_matcher_uses_names_then_order():
    request = _graphql_request()
    steps = [
        Step(name="My account", method=HttpMethod.POST, path="/graphql/"),
        Step(name="Some AI name", method=HttpMethod.POST, path="/graphql/"),
        Step(name="Sign in (2)", method=HttpMethod.POST, path="/graphql/"),
    ]
    matched = step_endpoints([Scenario(name="j", steps=steps)], request.endpoints)
    descriptions = [matched[id(step)].description for step in steps]
    # Named steps match by name; the unnamed second step falls back to its position.
    assert descriptions == ["My account", "Products", "Sign in"]


def test_review_labels_and_assumptions_follow_each_request():
    request = _graphql_request()
    model = draft_plan_without_ai(request).load_model
    sources = draft_review_sources(request, model)
    assert [step["body"] for step in sources["journeys"][0]["steps"]] == ["user", "user", "user"]
    texts = [item["text"] for item in plan_assumptions(request, model)]
    assert texts  # every step has a supplied request; nothing raised


class _Fake:
    def __init__(self, *models):
        self.models = list(models)
        self.prompts: list[str] = []

    def structured(self, *, response_model, system, user):
        self.prompts.append(user)
        return self.models.pop(0)


def _ai_model(steps: list[Step]) -> LoadModel:
    return LoadModel(
        target_base_url="http://127.0.0.1:8024",
        scenarios=[Scenario(name="Journey", steps=steps)],
        load_profile=LoadProfile(type=LoadProfileType.RAMP, stages=[Stage(duration_seconds=60, target_users=5)]),
    )


def test_ai_draft_that_merges_same_address_requests_is_retried():
    merged = _ai_model([Step(name="GraphQL", method=HttpMethod.POST, path="/graphql/", body=ME)])
    full = _ai_model(
        [
            Step(name="Sign in", method=HttpMethod.POST, path="/graphql/", body={"query": "redacted"}),
            Step(name="Products", method=HttpMethod.POST, path="/graphql/", body={"query": "redacted"}),
            Step(name="My account", method=HttpMethod.POST, path="/graphql/", body={"query": "redacted"}),
        ]
    )
    provider = _Fake(merged, full)
    model = draft_plan(_graphql_request(), provider).load_model
    assert "[step name: Products]" in provider.prompts[0]
    assert "needs 3 steps" in provider.prompts[1]
    assert _bodies(model) == [SIGN_IN, PRODUCTS, ME]


def test_ai_draft_that_keeps_merging_is_refused():
    merged = _ai_model([Step(name="GraphQL", method=HttpMethod.POST, path="/graphql/")])
    with pytest.raises(DraftEndpointMismatch):
        draft_plan(_graphql_request(), _Fake(merged, merged.model_copy(deep=True)))
