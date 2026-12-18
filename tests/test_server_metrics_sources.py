"""Server-metrics sources: the guarded HTTP helper, Prometheus parsing, and the summary."""

from __future__ import annotations

import ipaddress
import logging

import httpx
import pytest
from pydantic import SecretStr

from perfagent.config import Settings
from perfagent.observability import correlation
from perfagent.observability.sources import Series, SourceError, Window
from perfagent.observability.sources import http as source_http
from perfagent.observability.sources.prometheus import PrometheusSource

WINDOW = Window(baseline_start=880, start=1000, end=1180)
KEY = "sk-very-secret-prometheus-token"


def _prometheus(handler, **kwargs) -> PrometheusSource:
    return PrometheusSource(
        "https://prom.example.com",
        {"cpu_pct": "rate(cpu[1m])"},
        SecretStr(KEY),
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


def test_prometheus_sends_the_token_and_maps_a_standard_name():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["authorization"]
        seen["encoding"] = request.headers["accept-encoding"]
        return httpx.Response(200, json={"data": {"result": [{"values": [[1000, "41.5"], [1060, "NaN"]]}]}})

    [series] = _prometheus(handler).fetch(WINDOW)
    assert seen == {"auth": f"Bearer {KEY}", "encoding": "identity"}
    assert (series.key, series.label, series.unit, series.points) == ("cpu_pct", "CPU", "%", [(1000.0, 41.5)])


@pytest.mark.parametrize(
    ("status", "headers", "words"),
    [
        (401, {}, "refused the key"),
        (403, {}, "refused the key"),
        (429, {"retry-after": "30"}, "in 30 s"),
        (302, {"location": "https://elsewhere.example.com/"}, "redirect"),
        (500, {}, "HTTP 500"),
    ],
)
def test_failures_give_a_safe_reason_without_the_key(status, headers, words, caplog):
    caplog.set_level(logging.DEBUG)
    [series] = _prometheus(lambda request: httpx.Response(status, headers=headers, text=KEY)).fetch(WINDOW)
    assert words in series.error and not series.points
    assert KEY not in series.error and KEY not in caplog.text
    assert KEY not in repr(_prometheus(lambda request: httpx.Response(200)))


def test_large_and_unreadable_replies_are_refused():
    big = httpx.Response(200, content=b"[" + b"0," * (source_http.MAX_REPLY_BYTES // 2) + b"0]")
    [series] = _prometheus(lambda request: big).fetch(WINDOW)
    assert "more than 2 MB" in series.error
    [series] = _prometheus(lambda request: httpx.Response(200, text="<html>")).fetch(WINDOW)
    assert "not JSON" in series.error
    [series] = _prometheus(lambda request: httpx.Response(200, json={"data": {"result": []}})).fetch(WINDOW)
    assert series.error == "The query returned no series."


def test_hosted_mode_refuses_private_addresses_and_pins_public_ones(monkeypatch):
    monkeypatch.setattr(source_http, "get_settings", lambda: Settings(perfagent_access_mode="managed"))
    monkeypatch.setattr(
        "perfagent.api.targets._public_addresses",
        lambda host: [] if host == "prom.internal.example" else [ipaddress.ip_address("93.184.216.34")],
    )
    with pytest.raises(SourceError, match="private address"):
        source_http._pinned("https://prom.internal.example/api", frozenset())
    with pytest.raises(SourceError, match="https only"):
        source_http._pinned("http://prom.example.com/api", frozenset())
    url, headers, extensions = source_http._pinned("https://prom.example.com:9443/api/v1/query", frozenset())
    assert url == "https://93.184.216.34:9443/api/v1/query"
    assert headers == {"Host": "prom.example.com:9443"} and extensions == {"sni_hostname": "prom.example.com"}
    # A vendor's own API host is used as is.
    assert source_http._pinned("https://api.datadoghq.com/api/v1/query", frozenset({"api.datadoghq.com"}))[1] == {}


def test_local_mode_reaches_this_machine(monkeypatch):
    monkeypatch.setattr(source_http, "get_settings", lambda: Settings(perfagent_access_mode="local"))
    assert source_http._pinned("http://127.0.0.1:9090/api", frozenset()) == ("http://127.0.0.1:9090/api", {}, {})


def test_summary_marks_late_data_and_keeps_errors():
    series = [
        Series("latency_p95_ms", "Server p95 response time", "ms", [(900, 100.0), (1010, 200.0), (1070, 300.0)]),
        Series("cpu_pct", "CPU", "%", error="Prometheus answered HTTP 500."),
    ]
    result = correlation.summarise("prometheus", WINDOW, series, [])
    latency, cpu = result["metrics"]
    assert latency["per_minute"] == [{"minute": 0, "value": 200.0}, {"minute": 1, "value": 300.0}]
    assert latency["run_peak"] == 300.0 and latency["baseline_mean"] == 100.0
    assert result["pending"] is True  # nothing after 1120, the run's last minute
    assert cpu["error"] == "Prometheus answered HTTP 500." and cpu["run_mean"] is None


def test_a_source_that_fails_outright_is_reported_not_raised():
    class Broken:
        vendor, baseline_seconds = "datadog", 600

        def fetch(self, window):
            raise SourceError("Datadog refused the key (HTTP 403). Check it and its access.")

    result = correlation.correlate("https://shop.example.com", 1000, 1180, source=Broken())
    assert result["metrics"] == [] and result["errors"] == [
        "Datadog refused the key (HTTP 403). Check it and its access."
    ]
    assert result["baseline_start_ts"] == 400
