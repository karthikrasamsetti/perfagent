"""Bot protection (F6 batch 2): bypass headers by hidden value, and blocks named for what they are."""

from __future__ import annotations

import json

import httpx
import pytest

from perfagent.contracts.load_model import LoadModel, header_env_names
from perfagent.generator import render
from perfagent.generator.k6_bot import abort_vendor
from perfagent.practice_api import app as practice
from perfagent.runner.k6_binary import find_k6
from perfagent.runner.process_environment import browser_fill_environment
from perfagent.stats.aggregator import Aggregator
from tests.test_practice_api_acceptance import shop  # noqa: F401
from tests.test_run_reliability import setup  # noqa: F401

BASE = {
    "target_base_url": "https://shop.example.test",
    "scenarios": [{"name": "browse", "steps": [{"name": "Products", "method": "GET", "path": "/products"}]}],
    "load_profile": {"start_users": 1, "stages": [{"duration_seconds": 10, "target_users": 1}]},
}
BYPASS = {"bypass_header": {"name": "X-Load-Test", "env": "PERF_FILL_BOT_BYPASS"}}


def test_access_is_left_out_until_set_so_old_plans_keep_their_form():
    assert "access" not in LoadModel.model_validate(BASE).model_dump(mode="json")
    model = LoadModel.model_validate(BASE | {"access": BYPASS})
    assert model.model_dump(mode="json")["access"] == BYPASS


@pytest.mark.parametrize(
    ("bypass", "problem"),
    [
        ({"name": "X Load", "env": "PERF_FILL_A"}, "letters, digits and -"),
        ({"name": "Authorization", "env": "PERF_FILL_A"}, "cannot be the bypass header"),
        ({"name": "X-Load-Test", "env": "BOT_SECRET"}, "PERF_FILL_BOT_BYPASS"),
    ],
)
def test_bypass_header_is_checked(bypass, problem):
    with pytest.raises(ValueError, match=problem):
        LoadModel.model_validate(BASE | {"access": {"bypass_header": bypass}})


def test_the_script_names_the_hidden_value_and_never_holds_it(monkeypatch):
    model = LoadModel.model_validate(
        BASE | {"access": BYPASS, "headers": {"X-Api-Key": "${env:PERF_FILL_API_KEY}", "Accept": "application/json"}}
    )
    assert header_env_names(model) == {"PERF_FILL_BOT_BYPASS", "PERF_FILL_API_KEY"}
    script = render(model, "k6")[1]
    assert "\"X-Load-Test\": (__ENV.PERF_FILL_BOT_BYPASS || '')" in script
    assert "\"X-Api-Key\": (__ENV.PERF_FILL_API_KEY || '')" in script and '"Accept": "application/json"' in script
    assert 'perfagentBotCheck(res, "Products")' in script
    monkeypatch.setenv("PERF_FILL_BOT_BYPASS", "s3cret-bypass")
    monkeypatch.delenv("PERF_FILL_API_KEY", raising=False)
    assert browser_fill_environment(model) == {"PERF_FILL_BOT_BYPASS": "s3cret-bypass"}
    assert "s3cret-bypass" not in render(model, "k6")[1]


def test_the_bypass_header_replaces_a_typed_one_of_the_same_name():
    model = LoadModel.model_validate(BASE | {"access": BYPASS, "headers": {"x-load-test": "typed-in"}})
    script = render(model, "k6")[1]
    assert "typed-in" not in script and "PERF_FILL_BOT_BYPASS" in script


def test_blocked_responses_are_counted_by_vendor_and_request():
    agg = Aggregator()
    for vendor, name in [("cloudflare", "Products"), ("cloudflare", "Products"), ("akamai", "Search")]:
        agg.add_point(
            {
                "type": "Point",
                "metric": "perfagent_bot_blocked",
                "data": {"value": 1, "tags": {"vendor": vendor, "name": name}},
            }
        )
    assert agg.snapshot()["bot_blocked"] == [
        {"vendor": "cloudflare", "name": "Products", "requests": 2},
        {"vendor": "akamai", "name": "Search", "requests": 1},
    ]
    assert "bot_blocked" not in Aggregator().snapshot()


def test_the_stop_names_the_vendor():
    logs = ["ok", 'level=error msg="test aborted: Blocked by bot protection (AWS WAF) at perfagentBotCheck"']
    assert abort_vendor(logs) == "AWS WAF"
    assert abort_vendor(["Data file exhausted"]) is None


needs_k6 = pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary")


@pytest.mark.k6
@needs_k6
def test_real_k6_stops_at_a_cloudflare_challenge_and_passes_with_the_bypass_header(setup, shop, monkeypatch):  # noqa: F811
    from tests.test_practice_api_acceptance import _run

    def cloudflare():
        httpx.post(
            shop + "/practice/bot",
            json={"mode": "cloudflare", "bypass_header": "X-Load-Test", "bypass_value": "let-me-in"},
        )

    steps = [{"name": "Products", "method": "GET", "path": "/products"}]
    client, engine, *_ = setup
    blocked = _run(client, engine, shop, steps=steps, after_reset=cloudflare)
    report = blocked["report"]
    assert report["execution"].get("stopped_reason") == "bot_protection", report["execution"]
    assert report["snapshot"]["bot_blocked"][0]["vendor"] == "cloudflare"
    assert blocked["stats"]["bot_blocked"] >= 20
    assert any("Blocked by bot protection (Cloudflare)" in line for line in report.get("logs") or [])
    assert "Blocked by bot protection" in json.dumps(report.get("diagnostics") or report)

    monkeypatch.setenv("PERF_FILL_BOT_BYPASS", "let-me-in")
    passed = _run(client, engine, shop, steps=steps, after_reset=cloudflare, extra={"access": BYPASS})
    assert passed["stats"]["bot_blocked"] == 0, passed["stats"]
    assert passed["report"]["verdict"]["overall_passed"] is True
    assert "bot_blocked" not in passed["report"]["snapshot"]
    assert "let-me-in" not in passed["script"]
    assert not any("let-me-in" in line for line in passed["report"].get("logs") or [])
    practice.STATE.bot = {"mode": "off"}


def test_the_report_names_the_block_and_the_client_summary_warns():
    from perfagent.analyzer.diagnostics import bot_finding, diagnose

    snapshot = {
        "error_rate": 0.4,
        "per_endpoint": [{"name": "Search", "requests": 4000, "failed": 312}],
        "bot_blocked": [{"vendor": "cloudflare", "name": "Search", "requests": 312}],
    }
    finding = bot_finding(snapshot)
    assert finding.title == "Blocked by bot protection"
    assert finding.detail.startswith("Cloudflare blocked 312 of 4,000 requests on Search.")
    assert "bypass header" in finding.recommendation
    assert any(f.title == "Blocked by bot protection" for f in diagnose(snapshot).findings)
    assert bot_finding({"per_endpoint": []}) is None


def test_verify_tags_a_blocked_reply_and_no_ai_fix_is_offered():
    from urllib.parse import quote

    from perfagent.planner.verify_diagnosis import blocked_message, journey_from_run
    from perfagent.verify_reply import attach_replies

    reply = {
        "name": "Products",
        "status": 403,
        "type": "text/html",
        "body": "Just a moment...",
        "size": 16,
        "blocked_by": "cloudflare",
    }
    journeys = [{"name": "browse", "requests": [{"name": "Products", "status": 403, "ok": False}]}]
    attach_replies(journeys, "[PA_REPLY] " + quote(json.dumps(reply), safe=""), [])
    assert journeys[0]["blocked_by"] == "Cloudflare" and journeys[0]["requests"][0]["blocked_by"] == "Cloudflare"
    assert "bot protection (Cloudflare)" in blocked_message(journeys[0])
    assert blocked_message({"requests": [{"name": "x", "ok": False}]}) is None
    run = journey_from_run({"snapshot": {"bot_blocked": [{"vendor": "akamai", "name": "x", "requests": 3}]}})
    assert run["blocked_by"] == "Akamai"
