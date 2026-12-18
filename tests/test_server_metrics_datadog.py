"""Datadog source: recorded-shape replies (ok, empty, partial, 401, 429) through MockTransport."""

from __future__ import annotations

import logging

import httpx
import pytest
from pydantic import SecretStr

from perfagent.config import Settings
from perfagent.observability import correlation
from perfagent.observability.sources import Window
from perfagent.observability.sources import http as source_http
from perfagent.observability.sources.datadog import API_HOSTS, DatadogSource

WINDOW = Window(baseline_start=400, start=1000, end=1180)
API_KEY = "dd-api-fixture-key-0123456789abcdef"
APP_KEY = "dd-app-fixture-key-0123456789abcdef0123"
SECONDS = [{"family": "time", "name": "second", "scale_factor": 1.0}, None]


def _reply(*series: dict, **extra) -> dict:
    """The v1 query reply as Datadog sends it (trimmed to the fields PerfAgent reads)."""
    return {"status": "ok", "res_type": "time_series", "series": list(series), "from_date": 400000, **extra}


def _series(points, unit=None, scope="service:shop") -> dict:
    return {"metric": "trace.http.request", "scope": scope, "pointlist": points, "unit": unit, "interval": 20}


def _source(handler, queries=None, site="datadoghq.eu") -> DatadogSource:
    return DatadogSource(
        site,
        queries or {"cpu_pct": "avg:system.cpu.user{service:shop}"},
        SecretStr(API_KEY),
        SecretStr(APP_KEY),
        transport=httpx.MockTransport(handler),
    )


def test_sends_both_keys_to_the_sites_api_and_reads_points():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=_reply(_series([[1000000, 41.5], [1060000, None], [1120000, 44.0]])))

    [series] = _source(handler).fetch(WINDOW)
    [request] = seen
    assert request.url.host == "api.datadoghq.eu" and request.url.path == "/api/v1/query"
    assert request.headers["dd-api-key"] == API_KEY and request.headers["dd-application-key"] == APP_KEY
    assert dict(request.url.params) == {"from": "400", "to": "1180", "query": "avg:system.cpu.user{service:shop}"}
    assert (series.key, series.unit, series.points, series.error) == (
        "cpu_pct",
        "%",
        [(1000.0, 41.5), (1120.0, 44.0)],
        "",
    )


def test_trace_durations_in_seconds_become_milliseconds_unless_the_query_scales_them():
    reply = _reply(_series([[1000000, 0.42]], unit=SECONDS))
    plain, scaled, cpu = _source(
        lambda request: httpx.Response(200, json=reply),
        {
            "latency_p95_ms": "p95:trace.http.request{service:shop}",
            "db_time_ms": "avg:trace.postgres.query{service:shop} * 1000",
            "cpu_pct": "avg:system.cpu.user{service:shop}",
        },
    ).fetch(WINDOW)
    assert plain.points == [(1000.0, 420.0)]
    assert scaled.points == [(1000.0, 0.42)]  # the tester's own arithmetic is trusted
    assert cpu.points == [(1000.0, 0.42)]  # not a time metric


def test_empty_partial_and_grouped_replies_say_what_to_change():
    def handler(request):
        query = request.url.params["query"]
        if "missing" in query:
            return httpx.Response(200, json=_reply())
        if " by " in query:
            return httpx.Response(
                200, json=_reply(_series([[1000000, 1]], scope="host:a"), _series([], scope="host:b"))
            )
        if "bad" in query:
            return httpx.Response(
                200, json={"status": "error", "error": "Rule 'scope_expr' didn't match", "series": []}
            )
        return httpx.Response(200, json=_reply(_series([[1000000, 5]])))

    ok, empty, grouped, bad = _source(
        handler,
        {
            "throughput_rpm": "sum:trace.http.request.hits{service:shop}.as_rate()",
            "memory_pct": "avg:missing.metric{*}",
            "cpu_pct": "avg:system.cpu.user{*} by {host}",
            "error_rate_pct": "bad{",
        },
    ).fetch(WINDOW)
    assert ok.points == [(1000.0, 5.0)]
    assert empty.error == "The query returned no series."
    assert "more than one series" in grouped.error and "Aggregate" in grouped.error
    assert bad.error == "Datadog could not run the query: Rule 'scope_expr' didn't match"
    result = correlation.summarise("datadog", WINDOW, [ok, empty, grouped, bad], [])
    assert [m["error"] for m in result["metrics"][1:]] == [empty.error, grouped.error, bad.error]


@pytest.mark.parametrize(
    ("status", "headers", "words"),
    [
        (401, {}, "Datadog refused the key (HTTP 401)"),
        (403, {}, "Datadog refused the key (HTTP 403)"),
        (429, {"retry-after": "12"}, "Datadog is limiting requests. Try again in 12 s."),
        (400, {}, "Datadog refused the request (HTTP 400). Check the query."),
    ],
)
def test_refusals_give_a_safe_reason_without_the_keys(status, headers, words, caplog):
    caplog.set_level(logging.DEBUG)
    body = {"errors": [f"Forbidden for {API_KEY} / {APP_KEY}"]}
    [series] = _source(lambda request: httpx.Response(status, headers=headers, json=body)).fetch(WINDOW)
    assert series.error.startswith(words) and not series.points
    for key in (API_KEY, APP_KEY):
        assert key not in series.error and key not in caplog.text
        assert key not in repr(_source(lambda request: httpx.Response(200)))


def test_unreadable_reply_is_reported():
    [series] = _source(lambda request: httpx.Response(200, json={"status": "ok"})).fetch(WINDOW)
    assert series.error == "Datadog sent a reply PerfAgent could not read."


def test_only_datadog_sites_are_accepted_and_used_as_is_when_hosted(monkeypatch):
    with pytest.raises(ValueError, match="Datadog site"):
        _source(lambda request: httpx.Response(200), site="evil.example.com")
    assert "api.datadoghq.com" in API_HOSTS and "api.ddog-gov.com" in API_HOSTS
    monkeypatch.setattr(source_http, "get_settings", lambda: Settings(perfagent_access_mode="managed"))
    monkeypatch.setattr("perfagent.api.targets._public_addresses", lambda host: pytest.fail("no lookup for a vendor"))
    assert source_http._pinned("https://api.us5.datadoghq.com/api/v1/query", API_HOSTS)[1:] == ({}, {})


def test_baseline_is_ten_minutes():
    result = correlation.correlate(
        "https://shop.example.com",
        1000,
        1180,
        source=_source(lambda request: httpx.Response(200, json=_reply(_series([[500000, 10], [1060000, 50]])))),
    )
    assert result["source"] == "datadog" and result["baseline_seconds"] == 600
    [cpu] = result["metrics"]
    assert cpu["baseline_mean"] == 10.0 and cpu["run_mean"] == 50.0
