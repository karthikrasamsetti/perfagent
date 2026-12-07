"""Starting requirement lines for each test intent chosen in Describe.

Describe pre-fills "What must be true for this release?" with these lines when the
tester picks what the test must prove. They are worded so ``criteria.py`` links them
to pass rules (latency, error rate) or the traffic target. ``{rate}`` is replaced by
the requests-per-second target; a line with ``{rate}`` is dropped when there is none.

frontend/src/workspace/testIntents.ts keeps an identical copy (tests/test_test_intent.py
asserts they match), so edit both together.
"""

from __future__ import annotations

INTENT_TEMPLATES: dict[str, list[str]] = {
    "release": ["p95 under 800 ms", "Error rate below 1%"],
    "peak": ["Sustains {rate} req/s", "p95 under 1000 ms at the peak rate", "Error rate below 1% at the peak rate"],
    "breaking_point": ["p95 under 800 ms", "Error rate below 1%"],
    "spike": ["p95 under 1500 ms during the spike", "Error rate below 2%"],
    "endurance": ["p95 under 800 ms", "p99 under 2000 ms", "Error rate below 0.5%"],
    "rate_limit": ["p95 under 1000 ms", "Throttled requests return 429 once the limit is reached"],
    "smoke": ["No errors", "p95 under 2000 ms"],
}
