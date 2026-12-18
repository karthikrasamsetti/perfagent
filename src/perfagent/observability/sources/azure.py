"""Azure Monitor: the tester's own KQL, by name, through the Log Analytics query API.

A service principal with the Log Analytics Reader role signs in once per fetch (client
credentials), then each query runs against the workspace that holds Application Insights
data (``AppRequests``, ``AppDependencies``, ``AppPerformanceCounters``). Each query returns
one time column and one number per minute, for example
``AppRequests | summarize value = percentile(DurationMs, 95) by bin(TimeGenerated, 1m)``.
Application Insights already reports durations in milliseconds, so nothing is scaled.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from math import isfinite

import httpx
from pydantic import SecretStr

from perfagent.observability.sources.base import STANDARD_METRICS, Series, SourceError, Window
from perfagent.observability.sources.http import request_json

LOGIN_HOST = "login.microsoftonline.com"
QUERY_HOST = "api.loganalytics.io"
API_HOSTS = frozenset({LOGIN_HOST, QUERY_HOST})
GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
TENANT = re.compile(r"^(?:[0-9a-fA-F-]{36}|[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)$")
_NUMBERS = {"real", "long", "int", "decimal"}


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _epoch(value: str) -> float:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


class AzureMonitorSource:
    vendor = "azure"
    baseline_seconds = 600

    def __init__(
        self,
        tenant_id: str,
        client_id: str,
        workspace_id: str,
        queries: dict[str, str],
        client_secret: SecretStr,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not TENANT.match(tenant_id) or not GUID.match(client_id) or not GUID.match(workspace_id):
            raise ValueError("Enter the tenant, client and workspace IDs as Azure shows them.")
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.workspace_id = workspace_id
        self.queries = dict(queries)
        self._secret = client_secret
        self._transport = transport

    def __repr__(self) -> str:  # never show the secret
        return f"AzureMonitorSource(workspace {self.workspace_id!r}, {len(self.queries)} queries)"

    def _sign_in(self) -> str:
        try:
            reply = request_json(
                "POST",
                f"https://{LOGIN_HOST}/{self.tenant_id}/oauth2/v2.0/token",
                form={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self._secret.get_secret_value(),
                    "scope": f"https://{QUERY_HOST}/.default",
                },
                fixed_hosts=API_HOSTS,
                transport=self._transport,
                what="Azure sign-in",
            )
            return str(reply["access_token"])
        except SourceError as error:
            if "(HTTP 4" not in error.safe_message and "refused" not in error.safe_message:
                raise  # unreachable or slow: that message already says so
            raise SourceError(
                "Azure sign-in failed. Check the tenant ID, client ID and client secret, and that the secret has not expired."
            ) from error
        except (KeyError, TypeError, AttributeError) as error:
            raise SourceError("Azure sign-in sent a reply PerfAgent could not read.") from error

    def fetch(self, window: Window) -> list[Series]:
        headers = {"Authorization": f"Bearer {self._sign_in()}"}
        timespan = f"{_iso(window.baseline_start)}/{_iso(window.end)}"
        out = []
        for name, query in self.queries.items():
            label, unit = STANDARD_METRICS.get(name, (name, ""))
            series = Series(key=name, label=label, unit=unit)
            try:
                reply = request_json(
                    "POST",
                    f"https://{QUERY_HOST}/v1/workspaces/{self.workspace_id}/query",
                    headers=headers,
                    json_body={"query": query, "timespan": timespan},
                    fixed_hosts=API_HOSTS,
                    transport=self._transport,
                    what="Azure Monitor",
                )
                table = reply["tables"][0]
                columns = table["columns"]
                time_at = next(i for i, column in enumerate(columns) if column["type"] == "datetime")
                named = [i for i, column in enumerate(columns) if column["name"] == "value"]
                value_at = named[0] if named else next(i for i, c in enumerate(columns) if c["type"] in _NUMBERS)
                seen: set[float] = set()
                for row in table["rows"]:
                    timestamp = _epoch(row[time_at])
                    if timestamp in seen:
                        series.error = "The query returned more than one series. Summarize by the time bin only."
                        series.points = []
                        break
                    seen.add(timestamp)
                    if row[value_at] is None:
                        continue
                    value = float(row[value_at])
                    if isfinite(value):
                        series.points.append((timestamp, value))
                else:
                    series.points.sort()
                    if not table["rows"]:
                        series.error = "The query returned no series."
            except SourceError as error:
                series.error = error.safe_message
            except StopIteration:
                series.error = (
                    "Return a time column and a number, for example: summarize value = … by bin(TimeGenerated, 1m)."
                )
            except (KeyError, TypeError, ValueError, IndexError, AttributeError):
                series.error = "Azure Monitor sent a reply PerfAgent could not read."
            out.append(series)
        return out
