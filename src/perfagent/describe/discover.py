"""Find a site's API description: the only traffic Describe sends before the tester tries requests.

At most four read-only GETs to fixed, well-known paths on one origin. No cookies, no
credentials, no redirects, a short timeout and a size cap. The caller decides which origin is
allowed (the project's own target); this module never takes a path from the tester.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

WELL_KNOWN = ("/openapi.json", "/swagger.json", "/v3/api-docs", "/openapi.yaml")
MAX_BYTES = 2 * 1024 * 1024
TIMEOUT = 5.0


@dataclass
class Discovery:
    origin: str
    url: str = ""
    content: str = ""
    tried: list[tuple[str, int | None]] = field(default_factory=list)  # (path, status or None)


def origin_of(url: str) -> str:
    """scheme://host[:port] of an http(s) URL without credentials, or ValueError."""
    parts = urlsplit(url.strip())
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("Use a full http:// or https:// site address.")
    if parts.username is not None or parts.password is not None:
        raise ValueError("Keep credentials out of the site address.")
    return f"{parts.scheme}://{parts.netloc}"


_LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def same_site(a: str, b: str) -> bool:
    """Two addresses name the same site. localhost, 127.0.0.1 and ::1 are one machine, so
    http://localhost:8010 and http://127.0.0.1:8010 are the same site; scheme and port still count."""

    def key(url: str) -> tuple[str, str, int | None]:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
        port = parts.port or {"http": 80, "https": 443}.get(parts.scheme)
        return parts.scheme, "loopback" if host in _LOOPBACK else host, port

    try:
        return key(a) == key(b)
    except ValueError:
        return False


def _looks_like_description(text: str) -> bool:
    head = text.lstrip()[:2000]
    return ('"openapi"' in head or '"swagger"' in head or head.startswith(("openapi:", "swagger:"))) and (
        '"paths"' in text or "\npaths:" in text
    )


def fetch_description(origin: str, *, transport: httpx.BaseTransport | None = None) -> Discovery:
    """Try the well-known paths on ``origin`` and return the first API description found."""
    found = Discovery(origin=origin_of(origin))
    with httpx.Client(
        timeout=TIMEOUT, follow_redirects=False, transport=transport, headers={"Accept": "application/json"}
    ) as client:
        for path in WELL_KNOWN:
            url = found.origin + path
            try:
                with client.stream("GET", url) as reply:
                    status = reply.status_code
                    if status != 200:
                        found.tried.append((path, status))
                        continue
                    body = b""
                    for chunk in reply.iter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            break
                    if len(body) > MAX_BYTES:
                        found.tried.append((path, status))
                        continue
            except httpx.HTTPError:
                found.tried.append((path, None))
                continue
            text = body.decode("utf-8", errors="replace")
            found.tried.append((path, status))
            if _looks_like_description(text):
                found.url, found.content = url, text
                return found
    return found
