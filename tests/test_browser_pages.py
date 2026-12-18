"""R3: pages timed in a real browser (k6 browser) beside the API load, with page speed rules."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest
from pydantic import ValidationError

from perfagent.analyzer.k6_summary import metric_values
from perfagent.analyzer.report import render_report_html
from perfagent.analyzer.requirements import approved_requirements
from perfagent.analyzer.rule_library import rule_label
from perfagent.analyzer.verdict import evaluate, evaluate_k6_summary, threshold_label
from perfagent.contracts.load_model import LoadModel, Threshold, page_key, page_names
from perfagent.generator import render
from perfagent.planner.diff import diff_models
from perfagent.runner import browser_binary
from perfagent.runner.admission import admission_checks
from perfagent.runner.process_environment import k6_process_environment
from perfagent.stats.aggregator import Aggregator

BASE = {
    "target_base_url": "http://localhost:8010",
    "scenarios": [{"name": "Shop", "steps": [{"name": "List", "path": "/api/products"}]}],
    "load_profile": {"stages": [{"duration_seconds": 30, "target_users": 2}]},
}
PAGES = {"pages": [{"name": "Home page", "path": "/shop", "wait_for": "h1"}, {"name": "Product", "path": "/shop/1"}]}
PAGE_RULES = [
    {"metric": "lcp_p75_ms", "op": "<", "value": 2500, "page": "Home page"},
    {"metric": "page_error_rate", "op": "<", "value": 0.05, "page": "Home page"},
]


def _model(**over) -> LoadModel:
    return LoadModel.model_validate({**BASE, "browser": PAGES, "thresholds": PAGE_RULES, **over})


def _point(metric: str, value, **tags) -> dict:
    return {"type": "Point", "metric": metric, "data": {"value": value, "tags": tags}}


def test_browser_plan_validation():
    with pytest.raises(ValidationError, match="page path starts with /"):
        _model(browser={"pages": [{"name": "Home", "path": "//evil.test/x"}]}, thresholds=[])
    with pytest.raises(ValidationError, match="page path starts with /"):
        _model(browser={"pages": [{"name": "Home", "path": "https://evil.test"}]}, thresholds=[])
    with pytest.raises(ValidationError, match="too alike"):
        _model(browser={"pages": [{"name": "Home", "path": "/a"}, {"name": "home", "path": "/b"}]}, thresholds=[])
    with pytest.raises(ValidationError, match="CSS selector on one line"):
        _model(browser={"pages": [{"name": "Home", "path": "/a", "wait_for": "a\n'); x('"}]}, thresholds=[])
    with pytest.raises(ValidationError, match="XPath is not used"):
        _model(browser={"pages": [{"name": "Home", "path": "/a", "wait_for": "//div[@id='x']"}]}, thresholds=[])
    quoted = _model(browser={"pages": [{"name": "Home", "path": "/a", "wait_for": 'input[name="q"]'}]}, thresholds=[])
    assert quoted.browser.pages[0].wait_for == 'input[name="q"]'  # json.dumps makes quotes safe in the script
    with pytest.raises(ValidationError, match="need a page"):
        Threshold(metric="lcp_p75_ms", op="<", value=2500)
    with pytest.raises(ValidationError, match="need a page"):
        Threshold(metric="p95_ms", op="<", value=500, page="Home page")
    with pytest.raises(ValidationError, match="one tag or one page"):
        Threshold(metric="lcp_p75_ms", op="<", value=2500, page="Home page", step="List")
    with pytest.raises(ValidationError, match="No browser page is named"):
        _model(thresholds=[{"metric": "lcp_p75_ms", "op": "<", "value": 2500, "page": "Checkout"}])
    with pytest.raises(ValidationError):
        _model(browser={"pages": [{"name": f"P{i}", "path": "/"} for i in range(6)]}, thresholds=[])
    assert _model().browser_vus == 2
    assert page_names(_model()) == {"home_page": "Home page", "product": "Product"}


def test_plans_without_pages_serialize_unchanged():
    plain = LoadModel.model_validate(BASE)
    dumped = plain.model_dump()
    assert "browser" not in dumped and plain.browser_vus == 0
    rule = Threshold(metric="p95_ms", op="<", value=500).model_dump()
    assert "page" not in rule
    assert _model().model_dump()["browser"]["pages"][1] == {"name": "Product", "path": "/shop/1"}


def test_script_without_pages_is_unchanged():
    _, script = render(LoadModel.model_validate(BASE), "k6")
    assert "k6/browser" not in script and "pa_page" not in script and "summaryTrendStats" not in script


def test_k6_renders_one_browser_scenario_per_page():
    _, script = render(_model(), "k6")
    assert "import { browser } from 'k6/browser';" in script
    assert "pa_page_0: {" in script and "pa_page_1: {" in script
    assert "tags: { pa_page: 'home_page' }" in script
    assert "options: { browser: { type: 'chromium' } }" in script
    assert "export async function paPage0()" in script
    assert 'page.goto(BASE_URL + "/shop"' in script
    assert 'page.locator("h1").waitFor' in script
    assert "perfagentSameOriginOnly(page)" in script and "route.abort()" in script
    assert "'p(75)'" in script


def test_page_rules_render_tag_filtered_thresholds():
    _, script = render(_model(), "k6")
    assert "\"browser_web_vital_lcp{pa_page:home_page}\": ['p(75)<2500']" in script
    assert "\"page_visit_failed{pa_page:home_page}\": ['rate<0.05']" in script
    # every page reports its numbers even without a rule
    assert '"browser_web_vital_fcp{pa_page:product}": []' in script


def test_aggregator_builds_per_page_and_keeps_browser_out_of_api_numbers():
    agg = Aggregator()
    agg.add_point(_point("http_req_duration", 100, name="List", scenario="shop", status="200"))
    agg.add_point(_point("http_reqs", 1, name="List", scenario="shop", status="200"))
    agg.add_point(_point("iterations", 1, scenario="shop"))
    for lcp in (1000, 1200, 1400, 3000):
        agg.add_point(_point("browser_web_vital_lcp", lcp, pa_page="home_page", scenario="pa_page_0"))
        agg.add_point(_point("iterations", 1, pa_page="home_page", scenario="pa_page_0"))
    agg.add_point(_point("browser_web_vital_cls", 0.05, pa_page="home_page", scenario="pa_page_0"))
    agg.add_point(_point("page_visit_failed", 0, pa_page="home_page", scenario="pa_page_0"))
    agg.add_point(_point("page_visit_failed", 1, pa_page="home_page", scenario="pa_page_0"))
    snap = agg.snapshot()
    assert snap["iterations"] == 1 and snap["requests"] == 1
    assert [journey["name"] for journey in snap["per_journey"]] == ["shop"]
    page = snap["per_page"][0]
    assert page["page"] == "home_page" and page["visits"] == 2 and page["failed"] == 1
    assert page["lcp_p75_ms"] == 1800.0 and page["cls_p75"] == 0.05 and page["inp_p75_ms"] is None
    assert "per_page" not in Aggregator().snapshot()


def test_verdict_judges_page_rules_from_snapshot():
    snapshot = {"per_page": [{"page": "home_page", "visits": 20, "failed": 2, "lcp_p75_ms": 1800.0}]}
    verdict = evaluate(_model(), snapshot)
    lcp, errors = verdict["checks"]
    assert lcp["passed"] is True and lcp["page"] == "Home page" and lcp["actual"] == 1800.0
    assert errors["passed"] is False and errors["actual"] == 0.1
    missing = evaluate(_model(), {})
    assert missing["overall_passed"] is None


def test_k6_summary_labels_page_thresholds():
    metrics = {
        "browser_web_vital_lcp{pa_page:home_page}": {
            "p(75)": 1800.0,
            "thresholds": {"p(75)<2500": False},  # k6 summary-export: false = not crossed
        },
        "page_visit_failed{pa_page:home_page}": {"value": 0.1, "thresholds": {"rate<0.05": True}},
        "browser_web_vital_fcp{pa_page:product}": {"p(75)": 900.0},
    }
    verdict = evaluate_k6_summary(metrics, page_names(_model()))
    by_metric = {check["metric"]: check for check in verdict["checks"]}
    assert set(by_metric) == {"lcp_p75_ms", "page_error_rate"}
    assert by_metric["lcp_p75_ms"]["page"] == "Home page" and by_metric["lcp_p75_ms"]["actual"] == 1800.0
    assert threshold_label(by_metric["lcp_p75_ms"]) == "LCP p75 for page 'Home page'"


def test_page_rules_in_requirements_library_and_diff():
    rows = approved_requirements(_model())
    assert rows[0]["page"] == "Home page" and rows[0]["ref"] == "threshold:lcp_p75_ms:page:Home page"
    assert rule_label({"metric": "lcp_p75_ms", "op": "<", "value": 2500, "page": "Home"}) == (
        "LCP p75 < 2500 ms for page Home"
    )
    assert rule_label({"metric": "page_error_rate", "op": "<", "value": 0.05, "page": "Home"}).startswith(
        "page errors < 5%"
    )
    changes = diff_models(LoadModel.model_validate(BASE), _model(thresholds=[]))
    assert {change.label for change in changes} >= {"Added page 'Home page'", "Added page 'Product'"}


def test_requirement_ids_unchanged_without_page():
    rule = {"metric": "p95_ms", "op": "<", "value": 500}
    before = approved_requirements(LoadModel.model_validate({**BASE, "thresholds": [rule]}))
    after = approved_requirements(LoadModel.model_validate({**BASE, "thresholds": [rule], "browser": PAGES}))
    assert before[0]["id"] == after[0]["id"]


def test_report_html_has_page_speed_section_only_with_pages():
    from perfagent.analyzer.narrator import Narrative

    narrative = Narrative(headline="ok", summary="ok", findings=[], recommendations=[])
    kwargs = {"target": "http://localhost:8010", "tool": "k6", "verdict": {"checks": []}, "narrative": narrative}
    page = {"page": "home_page", "name": "Home page", "visits": 3, "failed": 0, "lcp_p75_ms": 1200.0}
    with_pages = render_report_html(snapshot={"per_page": [page]}, **kwargs)
    assert 'id="page-speed"' in with_pages and "Home page" in with_pages and "1200.0 ms" in with_pages
    assert 'id="page-speed"' not in render_report_html(snapshot={}, **kwargs)


def test_managed_admission_refuses_pages():
    checks = admission_checks(_model(), {}, [], max_vus=10, max_seconds=60, max_requests_per_second=5)
    assert {"name": "Page speed", "ok": False, "detail": "Use local k6 for page speed checks."} in checks
    plain = admission_checks(
        LoadModel.model_validate(BASE), {}, [], max_vus=10, max_seconds=60, max_requests_per_second=5
    )
    assert all(check["name"] != "Page speed" for check in plain)


def test_run_refused_without_browser(monkeypatch):
    from perfagent.runner import k6_runner

    monkeypatch.setattr(k6_runner, "find_browser", lambda: None)
    with pytest.raises(ValueError, match="need Chrome or Chromium"):
        k6_runner.start_run(
            run_id="r-browser-missing",
            script_id="s",
            tool="k6",
            target="http://localhost:8010",
            content="",
            load_model_json=_model().model_dump_json(),
        )
    assert k6_runner.get_run("r-browser-missing") is None


def test_find_browser_order(monkeypatch, tmp_path):
    first, second = tmp_path / "configured", tmp_path / "k6env"
    for path in (first, second):
        path.write_text("#!/bin/sh\n")
        path.chmod(0o755)

    class Settings:
        perfagent_browser_path = str(first)

    monkeypatch.setattr(browser_binary, "get_settings", lambda: Settings)
    monkeypatch.setenv("K6_BROWSER_EXECUTABLE_PATH", str(second))
    assert browser_binary.find_browser() == str(first)
    Settings.perfagent_browser_path = str(tmp_path / "missing")
    assert browser_binary.find_browser() == str(second)


def test_browser_path_reaches_k6_environment(tmp_path):
    env = k6_process_environment(tmp_path, browser_path="/opt/chrome")
    assert env["K6_BROWSER_EXECUTABLE_PATH"] == "/opt/chrome" and env["K6_BROWSER_HEADLESS"] == "true"
    assert "K6_BROWSER_EXECUTABLE_PATH" not in k6_process_environment(tmp_path)


def test_other_renderers_skip_pages_with_note():
    for tool in ("locust", "jmeter", "gatling"):
        _, script = render(_model(), tool)
        assert "Page speed checks (browser pages and their pass rules) are only in the k6 script." in script
        assert "lcp_p75_ms" not in script and "/shop/1" not in script


def test_page_key():
    assert page_key("Product page!") == "product_page"


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_rendered_browser_script_passes_k6_inspect(tmp_path):
    script = tmp_path / "pages.js"
    script.write_text(render(_model(), "k6")[1])
    result = subprocess.run(
        [shutil.which("k6"), "inspect", str(script)], capture_output=True, text=True, timeout=60, cwd=tmp_path
    )
    assert result.returncode == 0, result.stderr
    options = json.loads(result.stdout)
    assert options["scenarios"]["pa_page_0"]["options"] == {"browser": {"type": "chromium"}}
    assert options["scenarios"]["pa_page_1"]["tags"] == {"pa_page": "product"}
    assert "browser_web_vital_lcp{pa_page:home_page}" in options["thresholds"]


def test_preflight_checks_pages_return_html(monkeypatch):
    import httpx

    from perfagent import preflight as preflight_module

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/shop":
            return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text="<h1>x</h1>")
        if request.url.path == "/shop/1":
            return httpx.Response(200, json={"not": "html"})
        return httpx.Response(200, json={})

    real = httpx.Client
    monkeypatch.setattr(
        preflight_module.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
    )
    result = preflight_module.preflight(_model())
    pages = {row["page"]: row for row in result["results"] if row.get("page")}
    assert pages["Home page"]["ok"] is True
    assert pages["Product"]["ok"] is False and pages["Product"]["error"] == "Page Product did not return HTML."
    assert result["all_ok"] is False


def test_verify_skips_browser_page_scenarios():
    """Verify replays API journeys; page speed scenarios only run in Chrome during a load test."""
    from perfagent.runner.validator import _VERIFICATION_WRAPPER

    assert "!(scenario.options && scenario.options.browser)" in _VERIFICATION_WRAPPER


def test_empty_k6_metric_is_not_a_pass():
    """k6 prints zeros for a metric with no values and passes its threshold; PerfAgent reports it unjudged."""
    empty = {
        "browser_web_vital_lcp{pa_page:home_page}": {
            "type": "trend",
            "values": {"avg": 0, "min": 0, "max": 0, "p(75)": 0, "count": 0},
            "thresholds": {"p(75)<2500": {"ok": True}},
        },
        "page_visit_failed{pa_page:home_page}": {
            "type": "rate",
            "values": {"rate": 0, "passes": 0, "fails": 17},
            "thresholds": {"rate<0.05": {"ok": True}},
        },
    }
    verdict = evaluate_k6_summary(empty, {"home_page": "Home page"})
    lcp = next(c for c in verdict["checks"] if c["metric"] == "lcp_p75_ms")
    visits = next(c for c in verdict["checks"] if c["metric"] == "page_error_rate")
    assert lcp["passed"] is None and lcp["actual"] is None and "No values" in lcp["reason"]
    assert visits["passed"] is True
    assert verdict["overall_passed"] is None
    # An older script without a count: all-zero browser timings mean nothing was measured.
    old = {
        "browser_web_vital_fcp{pa_page:home_page}": {
            "values": {"avg": 0, "min": 0, "max": 0, "p(75)": 0},
            "thresholds": {"p(75)<1800": {"ok": True}},
        }
    }
    assert evaluate_k6_summary(old)["checks"][0]["passed"] is None


def test_page_script_waits_for_first_paint():
    script = render(_model(), "k6")[1]
    assert "await perfagentAwaitPaint(page);" in script
    assert "'count']" in script


@pytest.mark.k6
@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_k6_browser_records_paint_timings(tmp_path):
    """A real Chrome visit to a tiny page records First paint and Largest paint (the page used to close first)."""
    browser = browser_binary.find_browser()
    if not browser:
        pytest.skip("no Chrome or Chromium installed")
    uvicorn = pytest.importorskip("uvicorn")
    import threading
    import time

    from fastapi import FastAPI
    from fastapi.responses import HTMLResponse

    app = FastAPI()

    @app.get("/shop", response_class=HTMLResponse)
    def shop() -> str:
        return "<!doctype html><html><head><title>Shop</title></head><body><h1>Shop</h1><p>Two items.</p></body></html>"

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        port = server.servers[0].sockets[0].getsockname()[1]
        model = LoadModel.model_validate(
            {
                "target_base_url": f"http://127.0.0.1:{port}",
                "scenarios": [{"name": "Shop", "steps": [{"name": "Shop", "path": "/shop"}]}],
                "load_profile": {"stages": [{"duration_seconds": 6, "target_users": 1}]},
                "browser": {"pages": [{"name": "Home page", "path": "/shop"}]},
                "thresholds": PAGE_RULES,
            }
        )
        script = tmp_path / "pages.js"
        script.write_text(render(model, "k6")[1])
        summary = tmp_path / "summary.json"
        result = subprocess.run(
            [shutil.which("k6"), "run", "--quiet", "--summary-export", str(summary), str(script)],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=tmp_path,
            env=k6_process_environment(tmp_path, browser_path=browser),
        )
        assert summary.exists(), result.stderr[-2000:]
        metrics = json.loads(summary.read_text())["metrics"]
        lcp = metric_values(metrics["browser_web_vital_lcp{pa_page:home_page}"])
        fcp = metric_values(metrics["browser_web_vital_fcp{pa_page:home_page}"])
        assert lcp.get("count", 0) > 0 and lcp["p(75)"] > 0, lcp
        assert fcp.get("count", 0) > 0, fcp
    finally:
        server.should_exit = True
        thread.join(timeout=5)
