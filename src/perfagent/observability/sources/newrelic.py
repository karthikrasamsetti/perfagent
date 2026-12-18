"""New Relic: the tester's own NRQL, by name, through NerdGraph (US or EU).

PerfAgent adds ``SINCE … UNTIL … TIMESERIES`` itself, so a saved query only says what to
read. The NRQL travels as a GraphQL variable, never pasted into the GraphQL text.
"""

from __future__ import annotations

import re
from math import ceil, isfinite

import httpx
from pydantic import SecretStr

from perfagent.observability.sources.base import STANDARD_METRICS, Series, SourceError, Window, wants_ms
from perfagent.observability.sources.http import request_json

REGIONS: dict[str, str] = {"us": "api.newrelic.com", "eu": "api.eu.newrelic.com"}
API_HOSTS = frozenset(REGIONS.values())
MAX_BUCKETS = 360  # NRQL allows 366 buckets; keep a margin
# Clauses PerfAgent adds or that would split the answer into several series.
RESERVED_CLAUSES = re.compile(r"\b(SINCE|UNTIL|TIMESERIES|FACET|COMPARE\s+WITH|LIMIT)\b", re.IGNORECASE)
GRAPHQL = (
    "query($account: Int!, $nrql: Nrql!) "
    "{ actor { account(id: $account) { nrql(query: $nrql, timeout: 5) { results } } } }"
)
_TIME_FIELDS = {"beginTimeSeconds", "endTimeSeconds"}


def _value(row: dict) -> float | None:
    """The one selected value of a TIMESERIES row; percentile() nests it as {"95": v}."""
    fields = [name for name in row if name not in _TIME_FIELDS]
    if "facet" in fields or len(fields) != 1:
        raise ValueError("one value")
    value = row[fields[0]]
    if isinstance(value, dict):
        if len(value) != 1:
            raise ValueError("one value")
        value = next(iter(value.values()))
    return None if value is None else float(value)


class NewRelicSource:
    vendor = "newrelic"
    baseline_seconds = 600

    def __init__(
        self,
        region: str,
        account_id: int,
        queries: dict[str, str],
        user_key: SecretStr,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if region not in REGIONS:
            raise ValueError("Choose the US or EU New Relic region.")
        self.region = region
        self.account_id = int(account_id)
        self.queries = dict(queries)
        self._user_key = user_key
        self._transport = transport

    def __repr__(self) -> str:  # never show the key
        return f"NewRelicSource({self.region!r}, account {self.account_id}, {len(self.queries)} queries)"

    def fetch(self, window: Window) -> list[Series]:
        span_minutes = (window.end - window.baseline_start) / 60
        bucket = max(1, ceil(span_minutes / MAX_BUCKETS))
        clause = (
            f" SINCE {int(window.baseline_start * 1000)} UNTIL {int(window.end * 1000)}"
            f" TIMESERIES {bucket} minute{'s' if bucket > 1 else ''}"
        )
        out = []
        for name, query in self.queries.items():
            label, unit = STANDARD_METRICS.get(name, (name, ""))
            series = Series(key=name, label=label, unit=unit)
            scale = 1000.0 if wants_ms(name, query) else 1.0  # New Relic durations are in seconds
            try:
                reply = request_json(
                    "POST",
                    f"https://{REGIONS[self.region]}/graphql",
                    headers={"API-Key": self._user_key.get_secret_value()},
                    json_body={"query": GRAPHQL, "variables": {"account": self.account_id, "nrql": query + clause}},
                    fixed_hosts=API_HOSTS,
                    transport=self._transport,
                    what="New Relic",
                )
                if reply.get("errors"):
                    reason = str(reply["errors"][0].get("message") or "").strip()[:200]
                    series.error = "New Relic could not run the query" + (f": {reason}" if reason else ".")
                    out.append(series)
                    continue
                rows = reply["data"]["actor"]["account"]["nrql"]["results"]
                if not rows:
                    series.error = "The query returned no series."
                for row in rows:
                    value = _value(row)
                    if value is not None and isfinite(value * scale):
                        series.points.append((float(row["beginTimeSeconds"]), value * scale))
            except SourceError as error:
                series.error = error.safe_message
            except ValueError as error:
                series.error = (
                    "Select one value per query, without FACET."
                    if str(error) == "one value"
                    else "New Relic sent a reply PerfAgent could not read."
                )
            except (KeyError, TypeError, IndexError, AttributeError):
                series.error = "New Relic sent a reply PerfAgent could not read."
            out.append(series)
        return out
