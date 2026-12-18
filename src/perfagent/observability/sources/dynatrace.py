"""Dynatrace: the tester's own metric selectors, by name, through Metrics API v2.

One ``GET <environment>/api/v2/metrics/query`` per selector at one-minute resolution, with
an API token that has the ``metrics.read`` scope. The environment address is the client's
own, so hosted mode pins it to a checked public address like any other address.
"""

from __future__ import annotations

from math import isfinite

import httpx
from pydantic import SecretStr

from perfagent.observability.sources.base import STANDARD_METRICS, Series, SourceError, Window, wants_ms
from perfagent.observability.sources.http import request_json


def _scale(key: str, selector: str) -> float:
    """Dynatrace's built-in service times are in microseconds; ``:toUnit(…)`` is trusted."""
    if not wants_ms(key, selector) or "toUnit" in selector:
        return 1.0
    return 0.001 if selector.strip().startswith("builtin:service.") else 1.0


class DynatraceSource:
    vendor = "dynatrace"
    baseline_seconds = 600

    def __init__(
        self,
        url: str,
        queries: dict[str, str],
        token: SecretStr,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.url = url.rstrip("/")
        self.queries = dict(queries)
        self._token = token
        self._transport = transport

    def __repr__(self) -> str:  # never show the token
        return f"DynatraceSource({self.url!r}, {len(self.queries)} queries)"

    def fetch(self, window: Window) -> list[Series]:
        headers = {"Authorization": f"Api-Token {self._token.get_secret_value()}"}
        out = []
        for name, selector in self.queries.items():
            label, unit = STANDARD_METRICS.get(name, (name, ""))
            series = Series(key=name, label=label, unit=unit)
            try:
                reply = request_json(
                    "GET",
                    self.url + "/api/v2/metrics/query",
                    headers=headers,
                    params={
                        "metricSelector": selector,
                        "from": int(window.baseline_start * 1000),
                        "to": int(window.end * 1000),
                        "resolution": "1m",
                    },
                    transport=self._transport,
                    what="Dynatrace",
                )
                results = reply["result"]
                data = results[0]["data"] if len(results) == 1 else []
                if len(results) > 1:
                    series.error = "Use one metric per query."
                elif len(data) != 1:
                    series.error = (
                        "The query returned no series."
                        if not data
                        else "The query returned more than one series. Add :splitBy() to combine them."
                    )
                else:
                    scale = _scale(name, selector)
                    for timestamp, raw in zip(data[0]["timestamps"], data[0]["values"], strict=True):
                        if raw is None:
                            continue
                        value = float(raw) * scale
                        if isfinite(value):
                            series.points.append((float(timestamp) / 1000.0, value))
            except SourceError as error:
                series.error = error.safe_message
            except (KeyError, TypeError, ValueError, IndexError, AttributeError):
                series.error = "Dynatrace sent a reply PerfAgent could not read."
            out.append(series)
        return out
