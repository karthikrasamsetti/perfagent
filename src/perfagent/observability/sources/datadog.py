"""Datadog: the tester's own metric queries, by name, through the v1 query API.

One ``GET https://api.<site>/api/v1/query`` per query, with the API key and the
application key in headers. The host comes from a fixed list of Datadog sites, so a
saved setting can never send the keys anywhere else.
"""

from __future__ import annotations

from math import isfinite

import httpx
from pydantic import SecretStr

from perfagent.observability.sources.base import STANDARD_METRICS, Series, SourceError, Window
from perfagent.observability.sources.http import request_json

# Datadog site (as shown in the Datadog address bar) -> the region name Datadog uses.
SITES: dict[str, str] = {
    "datadoghq.com": "US1",
    "us3.datadoghq.com": "US3",
    "us5.datadoghq.com": "US5",
    "datadoghq.eu": "EU1",
    "ap1.datadoghq.com": "AP1",
    "ap2.datadoghq.com": "AP2",
    "ddog-gov.com": "US1-FED",
}
API_HOSTS = frozenset("api." + site for site in SITES)

# Datadog reports trace durations in seconds; the standard names are in milliseconds.
_TO_MS = {"second": 1000.0, "millisecond": 1.0, "microsecond": 0.001, "nanosecond": 0.000001}
_MS_METRICS = {"latency_p95_ms", "db_time_ms"}


def _scale(key: str, query: str, unit: object) -> float:
    """Convert a plain time query to ms. A query with its own arithmetic is left alone."""
    if key not in _MS_METRICS or "*" in query or "/" in query or not isinstance(unit, list) or not unit:
        return 1.0
    first = unit[0] if isinstance(unit[0], dict) else {}
    if first.get("family") != "time":
        return 1.0
    return _TO_MS.get(str(first.get("name", "")), 1.0)


class DatadogSource:
    vendor = "datadog"
    baseline_seconds = 600  # vendor data is coarser and often late, so ten minutes

    def __init__(
        self,
        site: str,
        queries: dict[str, str],
        api_key: SecretStr,
        app_key: SecretStr,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if site not in SITES:
            raise ValueError("Choose a Datadog site from the list.")
        self.site = site
        self.queries = dict(queries)
        self._api_key = api_key
        self._app_key = app_key
        self._transport = transport

    def __repr__(self) -> str:  # never show the keys
        return f"DatadogSource({self.site!r}, {len(self.queries)} queries)"

    def fetch(self, window: Window) -> list[Series]:
        headers = {
            "DD-API-KEY": self._api_key.get_secret_value(),
            "DD-APPLICATION-KEY": self._app_key.get_secret_value(),
        }
        out = []
        for name, query in self.queries.items():
            label, unit = STANDARD_METRICS.get(name, (name, ""))
            series = Series(key=name, label=label, unit=unit)
            try:
                reply = request_json(
                    "GET",
                    f"https://api.{self.site}/api/v1/query",
                    headers=headers,
                    params={"from": int(window.baseline_start), "to": int(window.end), "query": query},
                    fixed_hosts=API_HOSTS,
                    transport=self._transport,
                    what="Datadog",
                )
                if reply.get("status") == "error":
                    reason = str(reply.get("error") or "").strip()[:200]
                    series.error = "Datadog could not run the query" + (f": {reason}" if reason else ".")
                    out.append(series)
                    continue
                found = reply["series"]
                if len(found) != 1:
                    series.error = (
                        "The query returned no series."
                        if not found
                        else "The query returned more than one series. Aggregate it (avg:, sum:) without by {…}."
                    )
                else:
                    scale = _scale(name, query, found[0].get("unit"))
                    for timestamp, raw in found[0]["pointlist"]:
                        if raw is None:
                            continue
                        value = float(raw) * scale
                        if isfinite(value):
                            series.points.append((float(timestamp) / 1000.0, value))
            except SourceError as error:
                series.error = error.safe_message
            except (KeyError, TypeError, ValueError, IndexError, AttributeError):
                series.error = "Datadog sent a reply PerfAgent could not read."
            out.append(series)
        return out
