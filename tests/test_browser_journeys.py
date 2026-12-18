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


# --- k6 script (batch 2) -------------------------------------------------------------------


def _script(model: LoadModel) -> str:
    from perfagent.generator import render

    return render(model)[1]


def test_each_journey_gets_its_own_browser_scenario_and_timed_steps():
    script = _script(_model())
    assert "pa_flow_0: {" in script and "tags: { pa_flow: 'buy' }," in script and "exec: 'paFlow0'," in script
    assert 'timed += await perfagentStep(page, 0, 3, "Sign in", "sign_in", async () => {' in script
    assert "page.waitForNavigation({ waitUntil: 'load', timeout: 30000 })" in script
    assert script.count("await page.waitForTimeout(1000);") == 6  # one pause between each pair of steps
    assert "\"browser_journey_duration{pa_flow:buy}\": ['p(95)<8000']" in script
    assert "\"browser_step_duration{pa_flow:buy,pa_step:sign_in}\": ['p(95)<2000']" in script
    assert "\"browser_web_vital_lcp{pa_flow:buy}\": ['p(75)<2500']" in script
    assert '"browser_step_duration{pa_flow:buy,pa_step:step_6}": []' in script  # every step is summarised


def test_journeys_never_run_without_the_same_origin_block():
    script = _script(_model())
    assert "await perfagentSameOriginStrict(page);" in script
    assert "throw new Error('This k6 cannot keep the browser on the site under test." in script
    assert "if (!perfagentOnSite(page.url())) throw new Error('Left the site under test.');" in script


def test_values_reach_the_script_only_as_json_strings():
    hostile = 'a"); globalThis.x = 1; ("'
    journey = {
        "name": "Odd",
        "steps": [
            {"kind": "goto", "path": "/shop?q=1"},
            {"kind": "click", "selector": hostile},
            {"kind": "fill", "selector": "#q", "value": "</script>'`x`"},
            {"kind": "expect_text", "selector": "h1", "text": 'It\'s "done"'},
        ],
    }
    script = _script(_model(journeys=[journey], thresholds=[]))
    assert f"page.locator({json.dumps(hostile)}).click(" in script
    assert json.dumps("</script>'`x`") in script
    assert json.dumps('It\'s "done"') in script
    assert hostile not in script.replace(json.dumps(hostile), "")


def test_secrets_come_from_the_environment_or_the_data_file_and_text_cannot_fill_a_password():
    script = _script(_model())
    assert 'fill(perfagentFillEnv("PERF_FILL_SHOP_PASSWORD"),' in script
    assert "fill(String(row[\"email\"] ?? ''), " in script
    assert "const row = DATA[(exec.vu.idInTest - 1) % DATA.length];" in script
    assert "import exec from 'k6/execution';" in script and "new SharedArray('data'" in script
    # The guard runs before typed text only, never before a column or environment value.
    assert script.count("await perfagentNoPlainPassword(") == 1
    assert 'await perfagentNoPlainPassword(page, "#q", 30000);' in script


def test_plans_without_journeys_render_without_journey_code():
    model = LoadModel.model_validate({**BASE, "browser": {"pages": [{"name": "Home", "path": "/shop"}]}})
    script = _script(model)
    assert "perfagentStep" not in script and "browser_journey" not in script and "pa_flow" not in script
    assert "paPage0" in script


def test_k6_accepts_the_journey_script(tmp_path):
    import shutil
    import subprocess

    k6 = shutil.which("k6")
    if not k6:
        pytest.skip("k6 is not installed")
    (tmp_path / "loadtest.js").write_text(_script(_model()))
    (tmp_path / "users.csv").write_text("email,password\na@b.test,x\n")
    inspected = subprocess.run([k6, "inspect", "loadtest.js"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert inspected.returncode == 0, inspected.stderr
    assert json.loads(inspected.stdout)["scenarios"]["pa_flow_0"]["exec"] == "paFlow0"


def test_journey_points_stay_out_of_the_api_numbers():
    from perfagent.stats.aggregator import Aggregator

    def point(metric, value, **tags):
        return {
            "type": "Point",
            "metric": metric,
            "data": {"time": "2026-12-18T00:00:00Z", "value": value, "tags": tags},
        }

    agg = Aggregator()
    agg.add_point(point("http_reqs", 1, name="List", scenario="shop", status="200"))
    agg.add_point(point("iterations", 1, scenario="shop"))
    for metric in ("iterations", "browser_step_duration", "browser_journey_failed", "browser_http_req_duration"):
        agg.add_point(point(metric, 1, pa_flow="buy", scenario="pa_flow_0", pa_step="sign_in"))
    snap = agg.snapshot()
    assert snap["iterations"] == 1 and snap["requests"] == 1
    assert [journey["name"] for journey in snap["per_journey"]] == ["shop"]


# --- runner and export (batch 3) ---------------------------------------------------------------


def test_only_the_referenced_fill_variables_reach_k6(monkeypatch, tmp_path):
    from perfagent.runner.process_environment import browser_fill_environment, k6_process_environment

    monkeypatch.setenv("PERF_FILL_SHOP_PASSWORD", "s3cret-value")
    monkeypatch.setenv("PERF_FILL_OTHER", "not-referenced")
    monkeypatch.setenv("PERFAGENT_SECRET_KEY", "server-secret")
    fills = browser_fill_environment(_model())
    assert fills == {"PERF_FILL_SHOP_PASSWORD": "s3cret-value"}
    env = k6_process_environment(tmp_path, fill_env={**fills, "PATH": "/evil"})
    assert env["PERF_FILL_SHOP_PASSWORD"] == "s3cret-value"
    assert "PERF_FILL_OTHER" not in env and "PERFAGENT_SECRET_KEY" not in env and env.get("PATH") != "/evil"
    monkeypatch.delenv("PERF_FILL_SHOP_PASSWORD")
    assert browser_fill_environment(_model()) == {}  # the step then fails with "is not set"
    assert browser_fill_environment(LoadModel.model_validate(BASE)) == {}


def test_ci_export_leaves_browser_checks_out_but_keeps_them_in_the_plan():
    from perfagent.gitexport.framework import render_export_script

    script, _secrets, portable = render_export_script(_model())
    assert "k6/browser" not in script and "pa_flow" not in script and "browser_journey" not in script
    assert "Browser page and journey checks are left out" in script
    assert portable.browser and portable.browser.journeys[0].name == "Buy"
    assert any(rule.browser_journey for rule in portable.thresholds)


def test_hosted_mode_refuses_journeys():
    from perfagent.runner.admission import admission_checks

    checks = admission_checks(
        _model(), {}, ["http://localhost:8010"], max_vus=50, max_seconds=600, max_requests_per_second=100
    )
    assert any(check["name"] == "Page speed" and not check["ok"] for check in checks)


# --- results (batch 4) -------------------------------------------------------------------------


def _flow_point(metric, value, **tags):
    tags = {"pa_flow": "buy", "scenario": "pa_flow_0", **tags}
    return {"type": "Point", "metric": metric, "data": {"time": "2026-12-18T00:00:00Z", "value": value, "tags": tags}}


def _flow_snapshot():
    from perfagent.stats.aggregator import Aggregator

    agg = Aggregator()
    for ms in (3000, 3400, 5200):
        agg.add_point(_flow_point("browser_journey_duration", ms))
        agg.add_point(_flow_point("browser_journey_failed", 0))
        agg.add_point(_flow_point("browser_step_duration", ms / 3, pa_step="open_sign_in"))
        agg.add_point(_flow_point("browser_step_duration", ms / 2, pa_step="sign_in"))
    agg.add_point(_flow_point("browser_journey_failed", 1))
    agg.add_point(_flow_point("browser_web_vital_lcp", 1500))
    return agg.snapshot()


def test_aggregator_builds_a_breakdown_per_journey_and_step():
    [flow] = _flow_snapshot()["per_flow"]
    assert flow["journey"] == "buy" and flow["runs"] == 4 and flow["failed"] == 1
    assert flow["p95_ms"] == 5020.0 and flow["lcp_p75_ms"] == 1500.0
    assert [(step["step"], step["count"]) for step in flow["steps"]] == [("open_sign_in", 3), ("sign_in", 3)]
    assert flow["steps"][1]["p95_ms"] == 2510.0


def test_live_verdict_reads_journey_and_step_rules():
    from perfagent.analyzer.verdict import evaluate, threshold_label

    verdict = evaluate(_model(), _flow_snapshot())
    checks = {(c["metric"], c.get("browser_step", "")): c for c in verdict["checks"]}
    assert checks[("journey_p95_ms", "")]["actual"] == 5020.0 and checks[("journey_p95_ms", "")]["passed"] is True
    assert (
        checks[("journey_error_rate", "")]["actual"] == 0.25 and checks[("journey_error_rate", "")]["passed"] is False
    )
    assert checks[("step_p95_ms", "Sign in")]["actual"] == 2510.0
    assert threshold_label(checks[("step_p95_ms", "Sign in")]) == "Step p95 for step 'Sign in' of browser journey 'Buy'"
    assert threshold_label(checks[("journey_error_rate", "")]) == "Failed journeys for browser journey 'Buy'"


def test_k6_summary_rules_carry_the_plan_names():
    from perfagent.analyzer.verdict import evaluate_k6_summary
    from perfagent.contracts.load_model import journey_names

    metrics = {
        "browser_journey_failed{pa_flow:buy}": {
            "type": "rate",
            "values": {"rate": 0.25, "passes": 1, "fails": 3},
            "thresholds": {"rate<0.05": {"ok": False}},
        },
        "browser_step_duration{pa_flow:buy,pa_step:sign_in}": {
            "type": "trend",
            "values": {"avg": 1800, "p(95)": 2510, "count": 3},
            "thresholds": {"p(95)<2000": {"ok": False}},
        },
        "browser_journey_duration{pa_flow:buy}": {
            "type": "trend",
            "values": {"avg": 0, "p(95)": 0, "count": 0},
            "thresholds": {"p(95)<8000": {"ok": True}},
        },
    }
    checks = evaluate_k6_summary(metrics, {}, journey_names(_model()))["checks"]
    by_metric = {check["metric"]: check for check in checks}
    assert by_metric["journey_error_rate"] == {
        "metric": "journey_error_rate",
        "op": "<",
        "target": 0.05,
        "actual": 0.25,
        "passed": False,
        "reason": "",
        "browser_journey": "Buy",
    }
    assert by_metric["step_p95_ms"]["browser_step"] == "Sign in" and by_metric["step_p95_ms"]["actual"] == 2510
    # A journey that never finished has no time: k6 passes its rule on zeros, PerfAgent does not.
    assert by_metric["journey_p95_ms"]["passed"] is None


def test_report_has_a_browser_journeys_section_only_when_journeys_ran():
    from perfagent.analyzer.narrator import Narrative
    from perfagent.analyzer.report import render_report_html

    narrative = Narrative(headline="ok", summary="ok", findings=[], recommendations=[])
    kwargs = {"target": "http://localhost:8010", "tool": "k6", "verdict": {"checks": []}, "narrative": narrative}
    snapshot = _flow_snapshot()
    snapshot["per_flow"][0]["name"] = "Buy <script>"
    snapshot["per_flow"][0]["steps"][1]["name"] = "Sign in"
    html = render_report_html(snapshot=snapshot, **kwargs)
    assert '<h2 id="browser-journeys">Browser journeys</h2>' in html
    assert "Buy &lt;script&gt;" in html and "1 of 4" in html and "Sign in" in html
    assert "browser-journeys" not in render_report_html(snapshot={}, **kwargs)
