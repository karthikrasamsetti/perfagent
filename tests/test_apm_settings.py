"""Project server-metrics settings: keys sealed and never returned, testing, and use in runs."""

from __future__ import annotations

import json

import httpx
import pytest
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from perfagent.api import apm_settings
from perfagent.config import Settings
from perfagent.db import PlanRow
from perfagent.db.models import ProjectRow
from perfagent.observability import correlation
from perfagent.observability import project_settings as apm
from perfagent.observability.sources import prometheus
from tests.test_run_reliability import setup  # noqa: F401

TOKEN = "prom-fixture-token-do-not-show"
PATH = "/api/projects/project/apm"
SETTINGS = {
    "vendor": "prometheus",
    "config": {"url": "https://prom.example.com/", "queries": {"cpu_pct": "avg(rate(cpu[1m]))"}},
    "keys": {"token": TOKEN},
}


@pytest.fixture
def client(setup, monkeypatch):  # noqa: F811
    client, engine, *_ = setup
    with Session(engine) as session:
        session.add(ProjectRow(id="project", name="Client shop", settings_json="{}"))
        session.get(PlanRow, "plan").project_id = "project"
        session.commit()
    key = Fernet.generate_key()
    monkeypatch.setattr(apm, "_key", lambda: key)
    apm_settings._last_test.clear()
    client.engine = engine
    return client


def _stored(client) -> dict:
    with Session(client.engine) as session:
        return json.loads(session.get(ProjectRow, "project").settings_json)


def test_keys_are_sealed_and_never_returned(client):
    saved = client.put(PATH, json=SETTINGS)
    assert saved.status_code == 200, saved.text
    assert saved.json() == {
        "connected": True,
        "vendor": "prometheus",
        "label": "Prometheus",
        "config": {"url": "https://prom.example.com", "queries": {"cpu_pct": "avg(rate(cpu[1m]))"}},
        "saved_keys": ["token"],
    }
    stored = _stored(client)["apm"]
    assert TOKEN not in json.dumps(stored) and stored["sealed_credential"]
    for response in (client.get(PATH), client.get("/api/projects")):
        assert TOKEN not in response.text and "sealed_credential" not in response.text
    assert saved.headers["cache-control"] == "no-store"


def test_saving_the_project_form_keeps_the_settings(client):
    client.put(PATH, json=SETTINGS)
    assert client.put("/api/projects/project", json={"name": "Client shop"}).status_code == 200
    assert _stored(client)["apm"]["vendor"] == "prometheus"


def test_omitted_keys_keep_their_saved_values(client):
    client.put(PATH, json=SETTINGS)
    changed = {**SETTINGS, "config": {**SETTINGS["config"], "url": "https://prom2.example.com"}, "keys": {}}
    assert client.put(PATH, json=changed).json()["saved_keys"] == ["token"]
    assert apm.credentials(_stored(client)["apm"])["token"].get_secret_value() == TOKEN


@pytest.mark.parametrize(
    ("body", "words"),
    [
        ({**SETTINGS, "vendor": "splunk"}, "Choose a monitoring source"),
        ({**SETTINGS, "config": {"url": "ftp://prom.example.com", "queries": {"a": "b"}}}, "url: Enter an http"),
        ({**SETTINGS, "config": {"url": "https://u:p@prom.example.com", "queries": {"a": "b"}}}, "user name"),
        ({**SETTINGS, "config": {"url": "https://prom.example.com", "queries": {}}}, "Add at least one query"),
        ({**SETTINGS, "keys": {"password": TOKEN}}, "does not use a key"),
        ({**SETTINGS, "keys": {"token": TOKEN + " x"}}, "one line"),
    ],
)
def test_bad_settings_are_refused_without_echoing_keys(client, body, words):
    response = client.put(PATH, json=body)
    assert response.status_code == 422 and words in response.text
    assert TOKEN not in response.text


def test_test_connection_queries_without_saving_and_is_limited(client, monkeypatch):
    seen = []

    def handler(request):
        seen.append(request.headers["authorization"])
        return httpx.Response(200, json={"data": {"result": [{"values": [[1, "12.5"], [2, "13"]]}]}})

    real = prometheus.PrometheusSource
    monkeypatch.setitem(
        apm.VENDORS,
        "prometheus",
        apm.VENDORS["prometheus"].__class__(
            **{
                **apm.VENDORS["prometheus"].__dict__,
                "build": lambda config, keys: real(
                    config.url, config.queries, keys.get("token"), transport=httpx.MockTransport(handler)
                ),
            }
        ),
    )
    result = client.post(PATH + "/test", json=SETTINGS)
    assert result.status_code == 200, result.text
    assert result.json() == {
        "ok": True,
        "errors": [],
        "metrics": [{"key": "cpu_pct", "name": "CPU", "unit": "%", "points": 2, "last_value": 13.0}],
    }
    assert seen == [f"Bearer {TOKEN}"] and "apm" not in _stored(client)
    again = client.post(PATH + "/test", json=SETTINGS)
    assert again.status_code == 429 and again.headers["retry-after"]


def test_test_connection_needs_settings(client):
    assert client.post(PATH + "/test").status_code == 409


def test_runs_of_the_project_use_its_source(client):
    client.put(PATH, json=SETTINGS)
    source = correlation.configured_source("http://other-target.test", "project")
    assert isinstance(source, prometheus.PrometheusSource) and source.url == "https://prom.example.com"
    assert TOKEN not in repr(source)
    assert correlation.configured_source("http://other-target.test", "no-such-project") is None


def test_hosted_mode_refuses_and_builds_no_source(client, monkeypatch):
    client.put(PATH, json=SETTINGS)
    managed = Settings(perfagent_access_mode="managed")
    monkeypatch.setattr("perfagent.api.access.get_settings", lambda: managed)
    assert apm.project_source("project") is None
    assert client.delete(PATH).status_code in (401, 403, 503)  # refused before or by the route


def test_disconnect_removes_settings_and_keys(client):
    client.put(PATH, json=SETTINGS)
    assert client.delete(PATH).json() == {"connected": False}
    assert "apm" not in _stored(client)
    assert client.get(PATH).json() == {"connected": False}


DATADOG_API_KEY = "dd-api-fixture-key-do-not-show"
DATADOG_APP_KEY = "dd-app-fixture-key-do-not-show"
DATADOG = {
    "vendor": "datadog",
    "config": {"site": "datadoghq.eu", "queries": {"latency_p95_ms": "p95:trace.http.request{service:shop}"}},
    "keys": {"api_key": DATADOG_API_KEY, "app_key": DATADOG_APP_KEY},
}


def test_datadog_needs_both_keys_and_a_known_site(client):
    missing = client.put(PATH, json={**DATADOG, "keys": {"api_key": DATADOG_API_KEY}})
    assert missing.status_code == 422 and "Enter the application key for Datadog" in missing.text
    elsewhere = client.put(PATH, json={**DATADOG, "config": {**DATADOG["config"], "site": "evil.example.com"}})
    assert elsewhere.status_code == 422 and elsewhere.text.startswith('{"detail":"site:')
    for response in (missing, elsewhere):
        assert DATADOG_API_KEY not in response.text and DATADOG_APP_KEY not in response.text


def test_datadog_is_saved_sealed_and_used_by_runs(client):
    saved = client.put(PATH, json=DATADOG)
    assert saved.status_code == 200, saved.text
    assert saved.json() == {
        "connected": True,
        "vendor": "datadog",
        "label": "Datadog",
        "config": DATADOG["config"],
        "saved_keys": ["api_key", "app_key"],
    }
    stored = json.dumps(_stored(client))
    assert DATADOG_API_KEY not in stored and DATADOG_APP_KEY not in stored
    source = correlation.configured_source("http://other-target.test", "project")
    assert source.vendor == "datadog" and source.site == "datadoghq.eu"
    assert DATADOG_API_KEY not in repr(source) and DATADOG_APP_KEY not in repr(source)


def test_switching_vendor_does_not_reuse_the_other_vendors_key(client):
    client.put(PATH, json=SETTINGS)
    switched = client.put(PATH, json={**DATADOG, "keys": {}})
    assert switched.status_code == 422 and "Enter the API key and application key for Datadog" in switched.text


VENDOR_KEY = "vendor-fixture-key-do-not-show"
VENDOR_SETTINGS = {
    "newrelic": (
        {
            "region": "eu",
            "account_id": "1234567",
            "queries": {"cpu_pct": "SELECT average(cpuPercent) FROM SystemSample"},
        },
        "user_key",
        "NewRelicSource",
    ),
    "dynatrace": (
        {"url": "https://abc12345.live.dynatrace.com", "queries": {"cpu_pct": "builtin:host.cpu.usage:splitBy()"}},
        "token",
        "DynatraceSource",
    ),
    "azure": (
        {
            "tenant_id": "contoso.onmicrosoft.com",
            "client_id": "AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE",
            "workspace_id": "99999999-8888-7777-6666-555555555555",
            "queries": {"cpu_pct": "AppPerformanceCounters | summarize value = avg(Value) by bin(TimeGenerated, 1m)"},
        },
        "client_secret",
        "AzureMonitorSource",
    ),
}


@pytest.mark.parametrize("vendor", sorted(VENDOR_SETTINGS))
def test_each_vendor_is_saved_sealed_and_used_by_runs(client, vendor):
    config, key_name, source_class = VENDOR_SETTINGS[vendor]
    missing = client.put(PATH, json={"vendor": vendor, "config": config, "keys": {}})
    assert missing.status_code == 422 and missing.json()["detail"].startswith("Enter the ")
    saved = client.put(PATH, json={"vendor": vendor, "config": config, "keys": {key_name: VENDOR_KEY}})
    assert saved.status_code == 200, saved.text
    assert saved.json()["saved_keys"] == [key_name] and VENDOR_KEY not in saved.text
    assert VENDOR_KEY not in json.dumps(_stored(client))
    source = correlation.configured_source("http://other-target.test", "project")
    assert type(source).__name__ == source_class and VENDOR_KEY not in repr(source)


def test_azure_ids_are_normalised_and_checked(client):
    config, _, _ = VENDOR_SETTINGS["azure"]
    saved = client.put(PATH, json={"vendor": "azure", "config": config, "keys": {"client_secret": VENDOR_KEY}})
    assert saved.json()["config"]["client_id"] == "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    bad = client.put(
        PATH, json={"vendor": "azure", "config": {**config, "workspace_id": "../other"}, "keys": {"client_secret": "x"}}
    )
    assert bad.status_code == 422 and bad.json()["detail"].startswith("workspace_id: Enter the ID")


@pytest.mark.parametrize("clause", ["SINCE 1 hour ago", "TIMESERIES", "FACET host", "limit 5"])
def test_newrelic_queries_leave_the_window_to_perfagent(client, clause):
    config, _, _ = VENDOR_SETTINGS["newrelic"]
    body = {"vendor": "newrelic", "config": {**config, "queries": {"cpu_pct": f"SELECT 1 FROM X {clause}"}}}
    response = client.put(PATH, json={**body, "keys": {"user_key": VENDOR_KEY}})
    assert response.status_code == 422 and "Leave out" in response.text and VENDOR_KEY not in response.text
