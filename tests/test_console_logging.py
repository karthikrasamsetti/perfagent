"""Test that generated scripts log on check/request failure (for live logs)."""

from __future__ import annotations

from perfagent.contracts.load_model import (
    Assertion,
    LoadModel,
    LoadProfile,
    LoadProfileType,
    Scenario,
    Stage,
    Step,
)
from perfagent.generator.k6_renderer import render_k6


def _model():
    return LoadModel(
        target_base_url="https://x.com",
        scenarios=[
            Scenario(
                name="s",
                steps=[
                    Step(
                        name="get rates",
                        method="GET",
                        path="/rates",
                        assertions=[Assertion(kind="not_contains", value="Invalid")],
                    )
                ],
            )
        ],
        load_profile=LoadProfile(type=LoadProfileType.RAMP, stages=[Stage(duration_seconds=5, target_users=3)]),
    )


def test_logs_on_failure():
    s = render_k6(_model())
    assert "console.error" in s
    assert "[FAIL][VU" in s
    assert "get rates" in s  # the step name is in the log


def test_logs_include_status_without_response_body():
    s = render_k6(_model())
    assert "status ${res.status}" in s
    # The reply body is read only by the Verify helper, and only Verify calls it
    # (PerfAgent masks what it prints before showing it). A load run never logs a body.
    # The bot protection check (F6) reads the start of a blocked reply to name the vendor; it logs nothing.
    bot_start = s.index("function perfagentBotVendor(res) {")
    bot_end = s.index("\n}", s.index("function perfagentBotCheck(res, name) {")) + 2
    assert "console." not in s[bot_start:bot_end]
    s = s[:bot_start] + s[bot_end:]
    helper, _, rest = s.partition("function perfagentFailedReply(name, res) {")
    assert "res.body" not in helper
    body_reads = rest.split("\n}", 1)
    assert "res.body" not in body_reads[1]
    calls = [line for line in s.splitlines() if "perfagentFailedReply(" in line and "function" not in line]
    assert calls and all("__ENV.PERFAGENT_VERIFY === '1'" in line for line in calls)


def test_no_log_without_failure_path():
    # the log is guarded by the failure condition, not unconditional
    s = render_k6(_model())
    assert "if (res.status >= 400 || !ok) {" in s
