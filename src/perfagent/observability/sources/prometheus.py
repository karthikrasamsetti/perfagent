"""Prometheus: the tester's own PromQL queries, by name."""

from __future__ import annotations

from math import isfinite

import httpx
from pydantic import SecretStr

from perfagent.observability.sources.base import STANDARD_METRICS, Series, SourceError, Window
from perfagent.observability.sources.http import request_json

MAX_POINTS = 600


class PrometheusSource:
    vendor = "prometheus"
    baseline_seconds = 120  # Prometheus scrapes every few seconds, so two minutes is enough

    def __init__(
        self,
        url: str,
        queries: dict[str, str],
        token: SecretStr | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.url = url.rstrip("/")
        self.queries = dict(queries)
        self._token = token or SecretStr("")
        self._transport = transport

    def __repr__(self) -> str:  # never show the token
        return f"PrometheusSource({self.url!r}, {len(self.queries)} queries)"

    def fetch(self, window: Window) -> list[Series]:
        token = self._token.get_secret_value()
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        step = max(1.0, (window.end - window.baseline_start) / MAX_POINTS)
        out = []
        for name, query in self.queries.items():
            label, unit = STANDARD_METRICS.get(name, (name, ""))
            series = Series(key=name, label=label, unit=unit)
            try:
                reply = request_json(
                    "GET",
                    self.url + "/api/v1/query_range",
                    headers=headers,
                    params={"query": query, "start": window.baseline_start, "end": window.end, "step": step},
                    transport=self._transport,
                    what="Prometheus",
                )
                results = reply["data"]["result"]
                if len(results) != 1:
                    series.error = (
                        "The query returned no series." if not results else "The query returned more than one series."
                    )
                else:
                    for timestamp, raw in results[0]["values"]:
                        value = float(raw)
                        if isfinite(value):
                            series.points.append((float(timestamp), value))
            except SourceError as error:
                series.error = error.safe_message
            except (KeyError, TypeError, ValueError, IndexError):
                series.error = "Prometheus sent a reply PerfAgent could not read."
            out.append(series)
        return out
