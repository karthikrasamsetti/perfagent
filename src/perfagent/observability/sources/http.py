"""Outbound calls to monitoring APIs, with the same care as the verified-site check.

- No proxies from the environment, no redirects (a redirect could carry a key elsewhere),
  no compression and a size cap on replies, short timeouts.
- Hosted (managed) mode: a vendor's fixed API host is allowed as is; any other address
  (a client's Prometheus or Dynatrace URL) must resolve only to public addresses, and the
  connection goes to the address that was checked, with TLS verifying the name.
- Local mode: any address, including a Prometheus on this machine or the office network.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from perfagent.config import get_settings
from perfagent.observability.sources.base import SourceError

TIMEOUT_SECONDS = 5.0
MAX_REPLY_BYTES = 2 * 1024 * 1024


def _managed() -> bool:
    return get_settings().perfagent_access_mode == "managed"


def _pinned(url: str, fixed_hosts: frozenset[str]) -> tuple[str, dict[str, str], dict[str, Any]]:
    """The URL to connect to, extra headers and request extensions."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in {"http", "https"} or not host:
        raise SourceError("The monitoring address must start with http:// or https://.")
    if not _managed() or host in fixed_hosts:
        return url, {}, {}
    if parts.scheme != "https":
        raise SourceError("Hosted PerfAgent reaches monitoring over https only.")
    from fastapi import HTTPException

    from perfagent.api.targets import _public_addresses

    try:
        addresses = _public_addresses(host)
    except HTTPException as error:
        raise SourceError(f"{host} could not be found.") from error
    if not addresses:
        raise SourceError(f"{host} resolves to a private address, which hosted PerfAgent does not reach.")
    pinned = addresses[0]
    literal = f"[{pinned}]" if pinned.version == 6 else str(pinned)
    netloc = f"{literal}:{parts.port}" if parts.port else literal
    return urlunsplit(parts._replace(netloc=netloc)), {"Host": parts.netloc}, {"sni_hostname": host}


def request_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    json_body: Any = None,
    form: dict[str, str] | None = None,
    fixed_hosts: frozenset[str] = frozenset(),
    transport: httpx.BaseTransport | None = None,
    what: str = "The monitoring service",
) -> Any:
    """Send one request and return the parsed JSON reply, or raise SourceError."""
    target, extra_headers, extensions = _pinned(url, fixed_hosts)
    sent = {"Accept": "application/json", "Accept-Encoding": "identity", **(headers or {}), **extra_headers}
    try:
        with (
            httpx.Client(
                timeout=TIMEOUT_SECONDS, follow_redirects=False, trust_env=False, transport=transport
            ) as client,
            client.stream(
                method, target, headers=sent, params=params, json=json_body, data=form, extensions=extensions
            ) as response,
        ):
            if response.status_code in (401, 403):
                raise SourceError(f"{what} refused the key (HTTP {response.status_code}). Check it and its access.")
            if response.status_code == 429:
                wait = response.headers.get("retry-after", "")
                raise SourceError(
                    f"{what} is limiting requests. Try again" + (f" in {wait} s." if wait.isdigit() else " shortly.")
                )
            if 300 <= response.status_code < 400:
                raise SourceError(f"{what} answered with a redirect, which PerfAgent does not follow.")
            if response.status_code == 400:
                raise SourceError(f"{what} refused the request (HTTP 400). Check the query.")
            if response.status_code >= 400:
                raise SourceError(f"{what} answered HTTP {response.status_code}.")
            body = b""
            # A reply built in memory (tests) is already read; a network reply streams under the cap.
            chunks = [response.content] if response.is_stream_consumed else response.iter_raw()
            for chunk in chunks:
                body += chunk
                if len(body) > MAX_REPLY_BYTES:
                    raise SourceError(f"{what} sent more than 2 MB. Narrow the query.")
    except httpx.TimeoutException as error:
        raise SourceError(f"{what} did not answer within {TIMEOUT_SECONDS:.0f} s.") from error
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        raise SourceError(f"{what} could not be reached ({type(error).__name__}).") from error
    try:
        return json.loads(body)
    except ValueError as error:
        raise SourceError(f"{what} sent a reply that is not JSON.") from error
