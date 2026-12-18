"""New Relic, Dynatrace and Azure Monitor: recorded-shape replies through MockTransport.

Each vendor: ok, empty, partial or split, 401 and 429, and the keys never leave the request.
"""

from __future__ import annotations

import json
import logging
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr

from perfagent.config import Settings
from perfagent.observability import correlation
from perfagent.observability.sources import Window
from perfagent.observability.sources import http as source_http
from perfagent.observability.sources.azure import API_HOSTS as AZURE_HOSTS
from perfagent.observability.sources.azure import AzureMonitorSource
from perfagent.observability.sources.dynatrace import DynatraceSource
from perfagent.observability.sources.newrelic import API_HOSTS as NEWRELIC_HOSTS
from perfagent.observability.sources.newrelic import NewRelicSource

WINDOW = Window(baseline_start=400, start=1000, end=1180)
KEY = "vendor-fixture-secret-0123456789"
TENANT = "11111111-2222-3333-4444-555555555555"
CLIENT = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
WORKSPACE = "99999999-8888-7777-6666-555555555555"


# --- New Relic ---------------------------------------------------------------------------


def _nerdgraph(results=None, errors=None) -> dict:
    if errors:
        return {"data": {"actor": {"account": None}}, "errors": [{"message": errors}]}
    return {"data": {"actor": {"account": {"nrql": {"results": results}}}}}


def _newrelic(handler, queries=None, region="eu") -> NewRelicSource:
    return NewRelicSource(
        region,
        1234567,
        queries or {"latency_p95_ms": "SELECT percentile(duration, 95) FROM Transaction WHERE appName = 'shop'"},
        SecretStr(KEY),
        transport=httpx.MockTransport(handler),
    )


def test_newrelic_sends_nrql_as_a_variable_with_the_window_and_converts_seconds():
    seen = []

    def handler(request):
        seen.append(request)
        rows = [
            {"beginTimeSeconds": 1000, "endTimeSeconds": 1060, "percentile.duration": {"95": 0.42}},
            {"beginTimeSeconds": 1060, "endTimeSeconds": 1120, "percentile.duration": {"95": None}},
        ]
        return httpx.Response(200, json=_nerdgraph(rows))

    [series] = _newrelic(handler).fetch(WINDOW)
    [request] = seen
    body = json.loads(request.content)
    assert request.url.host == "api.eu.newrelic.com" and request.url.path == "/graphql"
    assert request.headers["api-key"] == KEY
    assert "Transaction" not in body["query"]  # the NRQL is never pasted into the GraphQL text
    assert body["variables"] == {
        "account": 1234567,
        "nrql": "SELECT percentile(duration, 95) FROM Transaction WHERE appName = 'shop'"
        " SINCE 400000 UNTIL 1180000 TIMESERIES 1 minute",
    }
    assert series.points == [(1000.0, 420.0)] and series.error == ""


def test_newrelic_long_runs_use_wider_buckets_and_scaled_queries_are_trusted():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content)["variables"]["nrql"])
        return httpx.Response(200, json=_nerdgraph([{"beginTimeSeconds": 1000, "endTimeSeconds": 1060, "x": 250}]))

    [series] = _newrelic(handler, {"latency_p95_ms": "SELECT percentile(duration, 95) * 1000 FROM Transaction"}).fetch(
        Window(baseline_start=0, start=600, end=8 * 3600)
    )
    assert seen[0].endswith("TIMESERIES 2 minutes") and series.points == [(1000.0, 250.0)]


def test_newrelic_empty_faceted_and_failed_queries_say_why():
    def handler(request):
        nrql = json.loads(request.content)["variables"]["nrql"]
        if "Nothing" in nrql:
            return httpx.Response(200, json=_nerdgraph([]))
        if "a, b" in nrql:
            return httpx.Response(200, json=_nerdgraph([{"beginTimeSeconds": 1, "endTimeSeconds": 2, "a": 1, "b": 2}]))
        return httpx.Response(200, json=_nerdgraph(errors="NRQL Syntax Error: Error at line 1"))

    empty, split, failed = _newrelic(
        handler,
        {"cpu_pct": "SELECT average(cpuPercent) FROM Nothing", "two": "SELECT a, b FROM X", "bad": "SELEC"},
    ).fetch(WINDOW)
    assert empty.error == "The query returned no series."
    assert split.error == "Select one value per query, without FACET."
    assert failed.error == "New Relic could not run the query: NRQL Syntax Error: Error at line 1"


# --- Dynatrace ---------------------------------------------------------------------------


def _metrics(*data, results=1) -> dict:
    return {
        "totalCount": 1,
        "resolution": "1m",
        "result": [{"metricId": "builtin:service.response.time:percentile(95)", "data": list(data)}] * results,
    }


def _dynatrace(handler, queries=None) -> DynatraceSource:
    return DynatraceSource(
        "https://abc12345.live.dynatrace.com/",
        queries or {"latency_p95_ms": "builtin:service.response.time:percentile(95):splitBy()"},
        SecretStr(KEY),
        transport=httpx.MockTransport(handler),
    )


def test_dynatrace_reads_one_minute_points_and_converts_microseconds():
    seen = []

    def handler(request):
        seen.append(request)
        data = {"dimensions": [], "timestamps": [1000000, 1060000, 1120000], "values": [420000, None, 380000]}
        return httpx.Response(200, json=_metrics(data))

    latency, own, cpu = _dynatrace(
        handler,
        {
            "latency_p95_ms": "builtin:service.response.time:percentile(95):splitBy()",
            "db_time_ms": "builtin:service.dbChildCallTime:splitBy():toUnit(MicroSecond,MilliSecond)",
            "cpu_pct": "builtin:host.cpu.usage:splitBy()",
        },
    ).fetch(WINDOW)
    request = seen[0]
    assert request.url.host == "abc12345.live.dynatrace.com" and request.url.path == "/api/v2/metrics/query"
    assert request.headers["authorization"] == f"Api-Token {KEY}"
    assert parse_qs(request.url.query.decode())["resolution"] == ["1m"]
    assert (request.url.params["from"], request.url.params["to"]) == ("400000", "1180000")
    assert latency.points == [(1000.0, 420.0), (1120.0, 380.0)]
    assert own.points == [(1000.0, 420000.0), (1120.0, 380000.0)]  # :toUnit is trusted
    assert cpu.points[0] == (1000.0, 420000.0)


def test_dynatrace_empty_and_split_selectors_say_what_to_change():
    def handler(request):
        if "missing" in request.url.params["metricSelector"]:
            return httpx.Response(200, json=_metrics())
        point = {"timestamps": [1000000], "values": [1]}
        return httpx.Response(200, json=_metrics(point, point))

    empty, split = _dynatrace(handler, {"memory_pct": "missing", "cpu_pct": "builtin:host.cpu.usage"}).fetch(WINDOW)
    assert empty.error == "The query returned no series."
    assert "more than one series" in split.error and ":splitBy()" in split.error


# --- Azure Monitor -----------------------------------------------------------------------


def _table(rows, columns=None) -> dict:
    columns = columns or [{"name": "TimeGenerated", "type": "datetime"}, {"name": "value", "type": "real"}]
    return {"tables": [{"name": "PrimaryResult", "columns": columns, "rows": rows}]}


def _azure(handler, queries=None) -> AzureMonitorSource:
    return AzureMonitorSource(
        TENANT,
        CLIENT,
        WORKSPACE,
        queries
        or {"latency_p95_ms": "AppRequests | summarize value = percentile(DurationMs, 95) by bin(TimeGenerated, 1m)"},
        SecretStr(KEY),
        transport=httpx.MockTransport(handler),
    )


def _signed_in(query_handler):
    def handler(request):
        if request.url.host == "login.microsoftonline.com":
            return httpx.Response(200, json={"token_type": "Bearer", "expires_in": 3599, "access_token": "azure-token"})
        return query_handler(request)

    return handler


def test_azure_signs_in_once_and_runs_each_query_over_the_window():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=_table([["1970-01-01T00:17:40Z", 180.5], ["1970-01-01T00:16:40Z", 120]]))

    latency, cpu = _azure(
        _signed_in(handler),
        {
            "latency_p95_ms": "AppRequests | summarize value = percentile(DurationMs, 95) by bin(TimeGenerated, 1m)",
            "cpu_pct": "AppPerformanceCounters | summarize avg(Value) by bin(TimeGenerated, 1m)",
        },
    ).fetch(WINDOW)
    assert [r.url.path for r in seen] == [f"/v1/workspaces/{WORKSPACE}/query"] * 2
    assert seen[0].headers["authorization"] == "Bearer azure-token"
    assert json.loads(seen[0].content)["timespan"] == "1970-01-01T00:06:40Z/1970-01-01T00:19:40Z"
    assert latency.points == [(1000.0, 120.0), (1060.0, 180.5)]  # sorted, already in ms
    assert cpu.points == latency.points


def test_azure_sign_in_sends_the_secret_only_to_microsoft_login():
    seen = []

    def handler(request):
        seen.append(request)
        return _signed_in(lambda r: httpx.Response(200, json=_table([])))(request)

    [series] = _azure(handler).fetch(WINDOW)
    login, query = seen
    assert login.url.host == "login.microsoftonline.com" and login.url.path == f"/{TENANT}/oauth2/v2.0/token"
    form = parse_qs(login.content.decode())
    assert form["client_secret"] == [KEY] and form["scope"] == ["https://api.loganalytics.io/.default"]
    assert KEY not in query.content.decode() and KEY not in str(query.headers)
    assert series.error == "The query returned no series."


def test_azure_split_and_shapeless_queries_say_what_to_change():
    def handler(request):
        query = json.loads(request.content)["query"]
        if "by Role" in query:
            return httpx.Response(200, json=_table([["1970-01-01T00:16:40Z", 1], ["1970-01-01T00:16:40Z", 2]]))
        return httpx.Response(200, json=_table([["shop"]], [{"name": "AppRoleName", "type": "string"}]))

    split, shapeless = _azure(
        _signed_in(handler), {"cpu_pct": "X | summarize avg(V) by bin(TimeGenerated, 1m), by Role", "own": "X | take 1"}
    ).fetch(WINDOW)
    assert "more than one series" in split.error and not split.points
    assert "Return a time column and a number" in shapeless.error


def test_azure_refused_sign_in_names_the_settings_to_check():
    result = correlation.correlate(
        "https://shop.example.com",
        1000,
        1180,
        source=_azure(lambda request: httpx.Response(401, json={"error": "invalid_client", "secret": KEY})),
    )
    [error] = result["errors"]
    assert error.startswith("Azure sign-in failed. Check the tenant ID, client ID and client secret")
    assert KEY not in error and result["baseline_seconds"] == 600


def test_azure_ids_are_checked_before_any_request():
    with pytest.raises(ValueError, match="IDs"):
        AzureMonitorSource("contoso.onmicrosoft.com", "not-a-guid", WORKSPACE, {"a": "b"}, SecretStr(KEY))
    assert AzureMonitorSource("contoso.onmicrosoft.com", CLIENT, WORKSPACE, {"a": "b"}, SecretStr(KEY))


# --- Shared ------------------------------------------------------------------------------


def _all(handler):
    return [_newrelic(handler), _dynatrace(handler), _azure(_signed_in(handler))]


@pytest.mark.parametrize(
    ("status", "headers", "words"),
    [(401, {}, "refused the key (HTTP 401)"), (429, {"retry-after": "20"}, "limiting requests. Try again in 20 s.")],
)
def test_refusals_are_safe_for_every_vendor(status, headers, words, caplog):
    caplog.set_level(logging.DEBUG)
    for source in _all(lambda request: httpx.Response(status, headers=headers, text=f"denied {KEY}")):
        [series] = source.fetch(WINDOW)
        assert words in series.error and not series.points, (source, series.error)
        assert KEY not in series.error and KEY not in repr(source)
    assert KEY not in caplog.text


def test_unreadable_replies_are_reported_for_every_vendor():
    for source in _all(lambda request: httpx.Response(200, json={"unexpected": True})):
        [series] = source.fetch(WINDOW)
        assert series.error.endswith("sent a reply PerfAgent could not read."), series.error


def test_hosted_mode_uses_fixed_vendor_hosts_and_pins_dynatrace(monkeypatch):
    monkeypatch.setattr(source_http, "get_settings", lambda: Settings(perfagent_access_mode="managed"))
    for host in ("api.newrelic.com", "api.eu.newrelic.com"):
        assert host in NEWRELIC_HOSTS
    assert {"login.microsoftonline.com", "api.loganalytics.io"} == AZURE_HOSTS
    monkeypatch.setattr("perfagent.api.targets._public_addresses", lambda host: [])
    [series] = _dynatrace(lambda request: httpx.Response(200)).fetch(WINDOW)
    assert "private address" in series.error


def test_vendor_baselines_are_ten_minutes():
    for source in _all(lambda request: httpx.Response(200)):
        assert source.baseline_seconds == 600
