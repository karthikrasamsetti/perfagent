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
    "capacity": {
        "answer": "At the target load of 4 iterations/s (stage 1) sampled p95 46 ms and error rate 0.00%."
    },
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
    page = render_client_summary(
        PAYLOAD, EVIDENCE, prepared_for="Acme Retail", run_id="abc123def456xyz"
    )
    assert "Prepared for<b>Acme Retail</b>" in page and "shop.example.com" in page
    assert "Can the site handle its busiest time?" in page
    assert "Both requirements met" in page and page.index("Both requirements met") < page.index(
        "Slowest requests"
    )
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
    assert (
        PRINT_HASH == expected
        and f"script-src '{expected}'" in page
        and "default-src 'none'" in page
    )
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
