"""The one-page summary written for the client (G5)."""

from __future__ import annotations

import base64
import hashlib
import re

import pytest

from perfagent.analyzer.client_summary import PRINT_HASH, PRINT_SCRIPT, plain, render_client_summary
from perfagent.runner.k6_binary import find_k6
from tests.test_practice_api_acceptance import _run, shop  # noqa: F401  (fixture)
from tests.test_run_reliability import setup  # noqa: F401  (isolated SQLite app fixture)

PAYLOAD = {
    "target": "https://shop.example.com",
    "verdict": {"overall_passed": True},
    "execution": {"duration_seconds": 300, "test_intent": "peak"},
    "snapshot": {
        "requests": 12840,
        "error_rate": 0.0004,
        "latency": {"p95_ms": 212.4},
        "per_endpoint": [
            {"name": "POST /orders", "requests": 900, "failed": 2, "p95_ms": 480},
            {"name": "<script>alert(1)</script>", "requests": 10, "failed": 0, "p95_ms": 30},
        ],
    },
}
EVIDENCE = {
    "question": {"intent": "peak"},
    "stakeholder_summary": {
        "headline": "All 2 requirements met",
        "tone": "pass",
        "reasons": ["p95 stayed under 800 ms at 4 iterations/s (stage 2)"],
    },
    "capacity": {"answer": "At the target load of 4 iterations/s (stage 1) sampled p95 46 ms and error rate 0.00%."},
    "success_criteria": [
        {"text": "p95 response time under 800 ms", "result": "Met"},
        {"text": "Error rate below 1%", "result": "Met"},
    ],
    "next_experiment": {
        "title": "Find the headroom above 4 iterations/s",
        "why": "Every stage met your requirements.",
    },
}


def test_the_summary_answers_first_in_plain_words():
    page = render_client_summary(PAYLOAD, EVIDENCE, prepared_for="Acme Retail", run_id="abc123def456xyz")
    assert "Prepared for<b>Acme Retail</b>" in page and "shop.example.com" in page
    assert "Can the site handle its busiest time?" in page
    assert "Both requirements met" in page and page.index("Both requirements met") < page.index("Slowest requests")
    assert "95% of responses took 46 ms or less" in page and "journeys per second" in page
    visible = re.sub(r"<style.*?</style>|<[^>]+>", " ", page, flags=re.S)
    assert not re.search(r"\bp95\b|iterations/s|\(stage \d\)", visible)
    assert "12,840" in page and "0.04%" in page and "5.0 min" in page
    assert page.index("POST /orders") < page.index("&lt;script&gt;")  # slowest first
    assert "<script>alert(1)</script>" not in page  # names from the site are escaped
    assert "Run abc123" not in visible  # the run ID stays in a tooltip, not the text


def test_only_the_print_script_may_run():
    page = render_client_summary(PAYLOAD, EVIDENCE, prepared_for="Acme", run_id="r1")
    expected = "sha256-" + base64.b64encode(hashlib.sha256(PRINT_SCRIPT.encode()).digest()).decode()
    assert PRINT_HASH == expected and f"script-src '{expected}'" in page and "default-src 'none'" in page
    assert page.count("<script>") == 1 and f"<script>{PRINT_SCRIPT}</script>" in page
    assert "@page { size:A4" in page and ".print { display:none; }" in page


def test_plain_words():
    assert (
        plain("sampled p95 46 ms at 10 req/s (stage 3)")
        == "95% of responses took 46 ms or less at 10 requests per second"
    )


@pytest.mark.k6
@pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary")
def test_the_summary_route_for_a_real_run(setup, shop):  # noqa: F811
    client, engine, *_ = setup
    run = _run(client, engine, shop, "${randomInt(1,3)}")
    run_id = run["report"]["run_id"]
    page = client.get(f"/api/runs/{run_id}/summary", params={"client": "  Acme   Retail  "})
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert "Prepared for<b>Acme Retail</b>" in page.text and "Requests sent" in page.text
    assert "POST" in page.text or "sign in" in page.text
    default = client.get(f"/api/runs/{run_id}/summary").text
    assert "Prepared for<b>" in default


# ---- F4: executive summary page ------------------------------------------------------------

from datetime import datetime, timezone  # noqa: E402

from perfagent.analyzer.branding import ReportBranding, logo_from_upload  # noqa: E402
from tests.test_report_branding import png  # noqa: E402

WHEN = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
RICH = {
    **PAYLOAD,
    "target": "https://shop.example.com/checkout?token=SECRET-TARGET",
    "execution": {**PAYLOAD["execution"], "environment": "staging", "release_label": "v2.4", "peak_users": 50},
    "snapshot": {
        **PAYLOAD["snapshot"],
        "rps": 42.8,
        "per_endpoint": [
            {"name": "GET /orders?api_key=SECRET-QUERY", "requests": 900, "failed": 0, "p95_ms": 300},
        ],
        "per_region": [
            {"name": "eu-west", "share": 0.6, "requests": 7000, "error_rate": 0, "p95_ms": 120},
            {"name": "us-east", "share": 0.4, "requests": 5840, "error_rate": 0.01, "p95_ms": 600},
        ],
    },
    "logs": ["Authorization: Bearer SECRET-HEADER", "row email=SECRET-DATA@example.test"],
    "diagnostics": {
        "findings": [
            {"severity": "info", "title": "Latency spreads under load", "detail": "x", "recommendation": "info only"},
            {"severity": "medium", "title": "Slower from us-east", "detail": "d", "recommendation": "Compare regions."},
            {
                "severity": "high",
                "title": "The load machine was the bottleneck",
                "detail": "d",
                "recommendation": "Use a bigger machine.",
            },
            {
                "severity": "low",
                "title": "Regions did not start together",
                "detail": "d",
                "recommendation": "Free runners.",
            },
            {"severity": "low", "title": "Fourth finding", "detail": "d", "recommendation": "not shown"},
        ]
    },
}
RULES = {
    **EVIDENCE,
    "thresholds": [
        {"metric": "p95_ms", "op": "<", "target": 800, "actual": 212.4, "passed": True},
        {"metric": "p95_ms", "op": "<", "target": 100, "actual": 480, "passed": False, "endpoint": "POST /orders"},
        {"metric": "error_rate", "op": "<", "target": 0.0001, "actual": 0.0004, "passed": False},
    ],
}


def _page(**kw):
    args = dict(prepared_for="Shop Ltd", run_id="run-1", generated_at=WHEN, run_date=WHEN)
    args.update(kw)
    return render_client_summary(RICH, RULES, **args)


def test_page_one_is_the_executive_summary_in_order():
    page = _page()
    order = [
        "Both requirements met",
        "Rule: under 800 ms · Met",
        "What we found",
        "What was tested",
        "What we recommend",
    ]
    positions = [page.index(text) for text in order]
    assert positions == sorted(positions) and positions[-1] < page.index("Slowest requests")
    assert "Rule: under 0.01% · Not met" in page  # the error-rate rule, not the endpoint's p95 rule
    assert "Rule: under 100" not in page
    assert page.count("class='found'") == 1
    found = page[page.index("What we found") : page.index("What was tested")]
    assert found.index("The load machine was the bottleneck") < found.index("Slower from us-east")
    assert "Latency spreads" not in found and "Fourth finding" not in found
    assert "part of the slowness may come from our test machine" in page
    assert "eu-west and us-east" in page and "<h3>By region</h3>" in page
    assert (
        "up to 50 users for 5.0 minutes (busiest-time test)" in page and "v2.4" in page and "21 December 2026" in page
    )


def test_release_line_only_when_decided():
    assert "Release decision:</strong> ready" in _page(release_readiness={"status": "ready"})
    blocked = _page(release_readiness={"status": "blocked", "explanation": "p95 grew 40% over the baseline."})
    assert "Release decision:</strong> blocked. 95% of responses grew 40%" in blocked
    assert "Release decision" not in _page(release_readiness={"status": "needs_evidence"})


def test_nothing_secret_reaches_the_client_report():
    for page in (_page(), _page(print_button=False)):
        for secret in ("SECRET-TARGET", "SECRET-QUERY", "SECRET-HEADER", "SECRET-DATA", "/checkout"):
            assert secret not in page
        assert "shop.example.com" in page and "GET /orders</th>" in page


def test_branding_shows_logo_names_and_accent():
    plain_page = _page()
    assert "<img" not in plain_page and "--navy:#1b2a4a" in plain_page
    branding = ReportBranding(
        company_name="Acme <QA>",
        prepared_by="Jane Doe",
        footer="Confidential. Prepared for Shop Ltd.",
        accent="#1f4e9c",
        logo=logo_from_upload(png()),
    )
    page = _page(branding=branding)
    assert "src='data:image/png;base64,iVBOR" in page and "Acme &lt;QA&gt;" in page and "<QA>" not in page
    assert "Prepared by Jane Doe" in page and "--navy:#1f4e9c" in page
    assert page.count("Confidential. Prepared for Shop Ltd.") == 2  # on both pages


def test_the_pdf_input_has_no_script_and_output_is_repeatable():
    assert "<script" not in _page(print_button=False) and "Print or save as PDF" not in _page(print_button=False)
    assert _page() == _page()
    assert _page().count('<main class="page') == 2 and ".page + .page {{ break-before:page; }}" not in _page()
    assert ".page + .page { break-before:page; }" in _page()


def test_the_summary_route_names_the_client(setup, monkeypatch):  # noqa: F811
    import perfagent.api.app as module
    from perfagent.analyzer.branding import load_branding

    client, *_ = setup
    branding = load_branding({"company_name": "Acme QA", "client_name": "Shop Ltd"})
    inputs = (PAYLOAD, EVIDENCE, branding, "Project X", None, WHEN)
    monkeypatch.setattr(module, "_client_report_inputs", lambda run_id: inputs)
    page = client.get("/api/runs/any/summary").text
    assert "Prepared for<b>Shop Ltd</b>" in page and "Acme QA" in page
    assert "Prepared for<b>Other Co</b>" in client.get("/api/runs/any/summary", params={"client": "Other Co"}).text
    monkeypatch.setattr(
        module,
        "_client_report_inputs",
        lambda run_id: (PAYLOAD, EVIDENCE, load_branding(None), "Project X", None, WHEN),
    )
    assert "Prepared for<b>Project X</b>" in client.get("/api/runs/any/summary").text


def test_release_budget_names_read_as_plain_sentences():
    """QA C-5: "p95 latency" never becomes "95% of responses latency"."""
    text = plain("The release is blocked. p95 latency breached its release budget.")
    assert text == "The release is blocked. Response time for 95% of requests breached its release budget."
    assert "responses latency" not in plain("p95 change from baseline breached its release budget.")


def test_a_blocked_release_never_leads_with_a_green_met():
    """QA C-5: "Both requirements met" with a tick sat above "Release decision: blocked"."""
    page = render_client_summary(
        PAYLOAD,
        EVIDENCE,
        prepared_for="Acme",
        run_id="r1",
        release_readiness={"status": "blocked", "explanation": "p95 latency breached its release budget."},
    )
    assert 'class="answer fail"' in page and "<h2>Release blocked</h2>" in page
    assert "95% of responses latency" not in page
