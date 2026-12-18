"""F2: multi-step browser journeys (sign in, search, buy) beside the API load."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from perfagent.contracts.load_model import BrowserJourney, BrowserStep, LoadModel, Threshold, fill_source
from perfagent.planner.diff import diff_models
from perfagent.planner.planner import _sanitize_thresholds

BASE = {
    "target_base_url": "http://localhost:8010",
    "scenarios": [{"name": "Shop", "steps": [{"name": "List", "path": "/api/products"}]}],
    "load_profile": {"stages": [{"duration_seconds": 30, "target_users": 2}]},
}
DATA = {"filename": "users.csv", "fields": ["email", "password"], "row_count": 20}
BUY = {
    "name": "Buy",
    "steps": [
        {"kind": "goto", "name": "Open sign in", "path": "/shop/login"},
        {"kind": "fill", "selector": 'input[name="email"]', "value": "${email}"},
        {"kind": "fill", "name": "Password", "selector": "#password", "value": "${env:PERF_FILL_SHOP_PASSWORD}"},
        {"kind": "click", "name": "Sign in", "selector": "button[type=submit]", "navigates": True},
        {"kind": "fill", "selector": "#q", "value": "lamp"},
        {"kind": "press", "selector": "#q", "key": "Enter"},
        {"kind": "expect_text", "name": "Results", "selector": "h1", "text": "Results"},
    ],
}
RULES = [
    {"metric": "journey_p95_ms", "op": "<", "value": 8000, "browser_journey": "Buy"},
    {"metric": "journey_error_rate", "op": "<", "value": 0.05, "browser_journey": "Buy"},
    {"metric": "step_p95_ms", "op": "<", "value": 2000, "browser_journey": "Buy", "browser_step": "Sign in"},
    {"metric": "lcp_p75_ms", "op": "<", "value": 2500, "browser_journey": "Buy"},
]


def _model(journeys=None, **over) -> LoadModel:
    browser = {"journeys": [BUY] if journeys is None else journeys}
    return LoadModel.model_validate({**BASE, "data_file": DATA, "browser": browser, "thresholds": RULES, **over})


def test_a_journey_with_rules_validates_and_names_its_steps():
    model = _model()
    journey = model.browser.journeys[0]
    assert journey.step_names() == ["Open sign in", "Step 2", "Password", "Sign in", "Step 5", "Step 6", "Results"]
    assert model.browser_vus == 1 and model.browser.pages == []
    assert [fill_source(step.value) for step in journey.steps if step.kind == "fill"] == [
        ("column", "email"),
        ("env", "PERF_FILL_SHOP_PASSWORD"),
        ("text", "lamp"),
    ]


def test_saved_plans_without_journeys_serialize_as_before():
    model = LoadModel.model_validate({**BASE, "browser": {"pages": [{"name": "Home", "path": "/shop"}]}})
    assert model.model_dump()["browser"] == {"pages": [{"name": "Home", "path": "/shop"}]}
    dumped = _model().model_dump()["browser"]["journeys"][0]
    assert dumped["steps"][0] == {"kind": "goto", "name": "Open sign in", "path": "/shop/login"}
    assert "vus" not in dumped and "think_seconds" not in dumped
    assert LoadModel.model_validate(json.loads(json.dumps(_model().model_dump()))) == _model()


@pytest.mark.parametrize(
    ("step", "words"),
    [
        ({"kind": "hover", "selector": "a"}, "one of: goto"),
        ({"kind": "click"}, "needs: selector"),
        ({"kind": "click", "selector": "a", "value": "x"}, "does not use: value"),
        ({"kind": "goto", "path": "https://evil.test/"}, "page path starts with /"),
        ({"kind": "goto", "path": "/a", "navigates": True}, "Only a click"),
        ({"kind": "press", "selector": "#q", "key": "F12"}, "press step uses one of"),
        ({"kind": "fill", "selector": "#a\nb", "value": "x"}, "CSS selector on one line"),
        ({"kind": "click", "selector": "xpath=//button"}, "XPath is not used"),
        ({"kind": "fill", "selector": "#loginPassword", "value": "hunter2"}, "not stored in the plan"),
        ({"kind": "fill", "name": "Secret code", "selector": "#c", "value": "1234"}, "not stored in the plan"),
        ({"kind": "fill", "selector": "#a", "value": "${env:HOME}"}, "${env:PERF_FILL_NAME}"),
        ({"kind": "fill", "selector": "#a", "value": "line\nbreak"}, "one line"),
    ],
)
def test_bad_steps_are_refused_with_a_reason(step, words):
    with pytest.raises(ValidationError, match=words.replace("$", r"\$").replace("{", r"\{").replace("}", r"\}")):
        BrowserStep.model_validate(step)


def test_plain_text_is_fine_for_fields_that_are_not_secret():
    assert BrowserStep(kind="fill", selector="#footprint-search", value="lamp").value == "lamp"
    assert BrowserStep(kind="fill", selector="#compass", value="north").value == "north"


def test_journey_shape_and_plan_limits():
    with pytest.raises(ValidationError, match="must start by opening a page"):
        BrowserJourney(name="Buy", steps=[{"kind": "click", "selector": "a"}])
    with pytest.raises(ValidationError, match="too alike"):
        BrowserJourney(
            name="Buy",
            steps=[{"kind": "goto", "path": "/", "name": "Open"}, {"kind": "click", "selector": "a", "name": "open"}],
        )
    with pytest.raises(ValidationError, match="named 'buy' or too alike"):
        LoadModel.model_validate(
            {**BASE, "browser": {"pages": [{"name": "Buy", "path": "/"}], "journeys": [{**BUY, "name": "buy"}]}}
        )
    with pytest.raises(ValidationError, match="Add a page or a journey"):
        LoadModel.model_validate({**BASE, "browser": {"pages": []}})
    many = [{**BUY, "name": f"Buy {n}", "vus": 2} for n in range(3)]
    pages = {"pages": [{"name": f"Page {n}", "path": "/"} for n in range(5)], "vus_per_page": 1}
    with pytest.raises(ValidationError, match="At most 10 browsers"):
        LoadModel.model_validate({**BASE, "data_file": DATA, "browser": {**pages, "journeys": many}})
    with pytest.raises(ValidationError, match="List should have at most 15"):
        BrowserJourney(name="Long", steps=[{"kind": "goto", "path": "/"}] * 16)


def test_fill_columns_must_be_in_the_data_file():
    with pytest.raises(ValidationError, match="data column 'email'"):
        _model(data_file=None)


@pytest.mark.parametrize(
    ("rule", "words"),
    [
        ({"metric": "journey_p95_ms", "op": "<", "value": 1}, "need a browser journey"),
        ({"metric": "step_p95_ms", "op": "<", "value": 1, "browser_journey": "Buy"}, "need a step"),
        ({"metric": "p95_ms", "op": "<", "value": 1, "browser_journey": "Buy"}, "journey or step time"),
        ({"metric": "journey_error_rate", "op": "<", "value": 5, "browser_journey": "Buy"}, "between 0 and 1"),
        ({"metric": "p95_ms", "op": "<", "value": 1, "browser_step": "Sign in"}, "also names its journey"),
        ({"metric": "journey_p95_ms", "op": "<", "value": 1, "browser_journey": "Buy", "page": "Home"}, "not more"),
    ],
)
def test_journey_rules_are_checked(rule, words):
    with pytest.raises(ValidationError, match=words):
        Threshold.model_validate(rule)


def test_rules_must_point_at_a_journey_and_step_in_the_plan():
    with pytest.raises(ValidationError, match="No browser journey is named 'Pay'"):
        _model(thresholds=[{"metric": "journey_p95_ms", "op": "<", "value": 1, "browser_journey": "Pay"}])
    with pytest.raises(ValidationError, match="has no step 'Checkout'"):
        _model(
            thresholds=[
                {"metric": "step_p95_ms", "op": "<", "value": 1, "browser_journey": "Buy", "browser_step": "Checkout"}
            ]
        )
    assert _model(
        thresholds=[
            {"metric": "step_p75_ms", "op": "<", "value": 900, "browser_journey": "Buy", "browser_step": "Step 5"}
        ]
    )


def test_planner_keeps_sound_journey_rules_and_drops_the_rest():
    model = _model()
    model.thresholds.append(Threshold(metric="journey_error_rate", op=">", value=0.5, browser_journey="Buy"))
    kept = _sanitize_thresholds(model).thresholds
    assert [(rule.metric, rule.browser_step) for rule in kept if rule.browser_journey] == [
        ("journey_p95_ms", ""),
        ("journey_error_rate", ""),
        ("step_p95_ms", "Sign in"),
        ("lcp_p75_ms", ""),
    ]


def test_plan_diff_lists_added_changed_and_removed_journeys():
    before = _model()
    changed = {**BUY, "steps": BUY["steps"][:2]}
    after = _model(journeys=[changed, {**BUY, "name": "Browse"}], thresholds=[])
    changes = {(change.path, change.kind) for change in diff_models(before, after)}
    assert ("browser.journeys.Buy", "changed") in changes
    assert ("browser.journeys.Browse", "added") in changes
    gone = {(c.path, c.kind) for c in diff_models(after, _model(journeys=[{**BUY, "name": "Browse"}], thresholds=[]))}
    assert ("browser.journeys.Buy", "removed") in gone
