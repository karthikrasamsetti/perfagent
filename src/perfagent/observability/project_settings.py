"""Each project's server-metrics source: settings in the project, keys sealed beside them.

Settings live in ``ProjectRow.settings_json["apm"]``. Keys are sealed with the same local
key as the GitHub and Azure tokens and are read only through ``credentials()``, so the
secret store (R5c) can replace that one function. Until it lands, monitoring keys are a
local-mode feature: in hosted mode no project source is built.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, Field, SecretStr, field_validator

from perfagent.api.access import managed_execution_blocked
from perfagent.db import get_session
from perfagent.db.models import ProjectRow
from perfagent.observability.sources import ServerMetricsSource
from perfagent.observability.sources.azure import GUID, TENANT, AzureMonitorSource
from perfagent.observability.sources.datadog import SITES as DATADOG_SITES
from perfagent.observability.sources.datadog import DatadogSource
from perfagent.observability.sources.dynatrace import DynatraceSource
from perfagent.observability.sources.newrelic import RESERVED_CLAUSES, NewRelicSource
from perfagent.observability.sources.prometheus import PrometheusSource

KEY = "apm"
MAX_QUERIES = 12


def _http_url(value: str) -> str:
    parts = urlsplit(value.strip())
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
        raise ValueError("Enter an http:// or https:// address without a user name or password in it.")
    return value.strip().rstrip("/")


class QueriesConfig(BaseModel):
    """Named queries in the vendor's own language; the name is a standard key or the tester's own."""

    queries: dict[str, str]

    @field_validator("queries")
    @classmethod
    def _queries(cls, value: dict[str, str]) -> dict[str, str]:
        if not value:
            raise ValueError("Add at least one query.")
        if len(value) > MAX_QUERIES:
            raise ValueError(f"Use at most {MAX_QUERIES} queries.")
        clean = {}
        for name, query in value.items():
            name, query = name.strip(), query.strip()
            if not 1 <= len(name) <= 60 or not 1 <= len(query) <= 2000:
                raise ValueError("Each query needs a name of up to 60 characters and a query of up to 2,000.")
            clean[name] = query
        return clean


class PrometheusConfig(QueriesConfig):
    url: str = Field(min_length=8, max_length=2048)

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        return _http_url(value)


DatadogSite = Literal[tuple(DATADOG_SITES)]  # type: ignore[valid-type]


class DatadogConfig(QueriesConfig):
    site: DatadogSite = "datadoghq.com"


class NewRelicConfig(QueriesConfig):
    region: Literal["us", "eu"] = "us"
    account_id: int = Field(gt=0, lt=10**12)

    @field_validator("queries")
    @classmethod
    def _no_window(cls, value: dict[str, str]) -> dict[str, str]:
        for query in value.values():
            found = RESERVED_CLAUSES.search(query)
            if found:
                raise ValueError(
                    f"Leave out {found.group(1).upper()}: PerfAgent adds the time range and minutes itself,"
                    " and each query must give one value."
                )
        return value


class DynatraceConfig(QueriesConfig):
    url: str = Field(min_length=8, max_length=2048)

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        return _http_url(value)


class AzureMonitorConfig(QueriesConfig):
    tenant_id: str = Field(max_length=253)
    client_id: str = Field(max_length=36)
    workspace_id: str = Field(max_length=36)

    @field_validator("tenant_id")
    @classmethod
    def _tenant(cls, value: str) -> str:
        if not TENANT.match(value.strip()):
            raise ValueError("Enter the directory (tenant) ID or its domain, such as contoso.onmicrosoft.com.")
        return value.strip()

    @field_validator("client_id", "workspace_id")
    @classmethod
    def _guid(cls, value: str) -> str:
        if not GUID.match(value.strip()):
            raise ValueError("Enter the ID as Azure shows it, such as 00000000-0000-0000-0000-000000000000.")
        return value.strip().lower()


@dataclass(frozen=True)
class Vendor:
    label: str
    config: type[BaseModel]
    secrets: tuple[str, ...]  # credential names, all sealed
    required: tuple[str, ...]  # those that must be present
    build: Callable[[BaseModel, dict[str, SecretStr]], ServerMetricsSource]
    key_labels: tuple[tuple[str, str], ...] = ()  # how each key is named to the tester

    def key_label(self, name: str) -> str:
        return dict(self.key_labels).get(name, name)


VENDORS: dict[str, Vendor] = {
    "prometheus": Vendor(
        "Prometheus",
        PrometheusConfig,
        ("token",),
        (),
        lambda config, keys: PrometheusSource(config.url, config.queries, keys.get("token")),
    ),
    "datadog": Vendor(
        "Datadog",
        DatadogConfig,
        ("api_key", "app_key"),
        ("api_key", "app_key"),
        lambda config, keys: DatadogSource(config.site, config.queries, keys["api_key"], keys["app_key"]),
        (("api_key", "API key"), ("app_key", "application key")),
    ),
    "newrelic": Vendor(
        "New Relic",
        NewRelicConfig,
        ("user_key",),
        ("user_key",),
        lambda config, keys: NewRelicSource(config.region, config.account_id, config.queries, keys["user_key"]),
        (("user_key", "user key"),),
    ),
    "dynatrace": Vendor(
        "Dynatrace",
        DynatraceConfig,
        ("token",),
        ("token",),
        lambda config, keys: DynatraceSource(config.url, config.queries, keys["token"]),
        (("token", "API token"),),
    ),
    "azure": Vendor(
        "Azure Monitor",
        AzureMonitorConfig,
        ("client_secret",),
        ("client_secret",),
        lambda config, keys: AzureMonitorSource(
            config.tenant_id, config.client_id, config.workspace_id, config.queries, keys["client_secret"]
        ),
        (("client_secret", "client secret"),),
    ),
}


def _key() -> bytes:
    from perfagent.api.github_connection import _credential_key

    return _credential_key()


def seal(keys: dict[str, str]) -> str:
    return Fernet(_key()).encrypt(json.dumps(keys).encode()).decode()


def credentials(saved: dict) -> dict[str, SecretStr]:
    """The project's monitoring keys. The secret store will replace this function."""
    sealed = saved.get("sealed_credential")
    if not sealed:
        return {}
    try:
        keys = json.loads(Fernet(_key()).decrypt(sealed.encode()))
    except (InvalidToken, ValueError) as error:
        raise ValueError("The saved monitoring key can no longer be read. Enter it again.") from error
    return {name: SecretStr(value) for name, value in keys.items() if isinstance(value, str)}


def saved_settings(project_id: str) -> dict | None:
    with get_session() as session:
        row = session.get(ProjectRow, project_id)
        if row is None:
            return None
        return json.loads(row.settings_json or "{}").get(KEY)


def public_view(saved: dict | None) -> dict:
    """What the browser may see: everything but the keys, and which keys are saved."""
    if not saved:
        return {"connected": False}
    vendor = VENDORS.get(saved.get("vendor", ""))
    return {
        "connected": True,
        "vendor": saved.get("vendor"),
        "label": vendor.label if vendor else saved.get("vendor"),
        "config": saved.get("config", {}),
        "saved_keys": sorted(saved.get("key_names", [])),
    }


def build_source(vendor: str, config: dict, keys: dict[str, SecretStr]) -> ServerMetricsSource:
    spec = VENDORS[vendor]
    return spec.build(spec.config.model_validate(config), keys)


def project_source(project_id: str | None) -> ServerMetricsSource | None:
    """The source a project's runs are compared with, or None (not set up, or hosted mode)."""
    if not project_id or managed_execution_blocked():
        return None
    saved = saved_settings(project_id)
    if not saved or saved.get("vendor") not in VENDORS:
        return None
    try:
        return build_source(saved["vendor"], saved.get("config", {}), credentials(saved))
    except ValueError:
        return None
