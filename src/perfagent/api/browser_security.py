"""Protect browser writes and set baseline response headers."""

import base64
import hashlib
import re
from urllib.parse import urlsplit

from starlette.datastructures import URL, Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from perfagent import config


def get_settings():
    # Looked up on each call, so the current settings always apply.
    return config.get_settings()


_READ_METHODS = {"GET", "HEAD", "OPTIONS"}

# Pages may load scripts, styles, fonts and data only from PerfAgent itself, run no
# inline script, cannot be framed, and cannot post forms elsewhere. The workspace's
# generated rows use data-act and one listener (workspace/controller.js), not onclick=.
# Inline styles stay allowed: React sets style attributes, and styles cannot run code.
# Only the old /legacy page still has inline handlers; it sends LEGACY_CONTENT_SECURITY_POLICY.
_POLICY_TAIL = (
    "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
    "connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
)
CONTENT_SECURITY_POLICY = "default-src 'self'; script-src 'self'; " + _POLICY_TAIL
LEGACY_CONTENT_SECURITY_POLICY = "default-src 'self'; script-src 'self' 'unsafe-inline'; " + _POLICY_TAIL
_INLINE_SCRIPT = re.compile(r"<script>(.*?)</script>", re.DOTALL)


def page_policy(html: str, *, scripts: tuple[str, ...] = (), styles: tuple[str, ...] = ()) -> str:
    """A policy for one generated page: its inline scripts by hash, plus exactly the files named.

    Used by /docs, whose Swagger UI comes from a CDN: only those two files are allowed,
    never the whole CDN host, and still no inline script other than the page's own.
    """
    hashes = " ".join(
        "'sha256-" + base64.b64encode(hashlib.sha256(body.encode()).digest()).decode() + "'"
        for body in _INLINE_SCRIPT.findall(html)
    )
    script_src = " ".join(part for part in ("'self'", *scripts, hashes) if part)
    style_src = " ".join(("'self'", "'unsafe-inline'", *styles))
    return f"default-src 'self'; script-src {script_src}; style-src {style_src}; " + _POLICY_TAIL.split("; ", 1)[1]


# Browser features the workspace never uses. The clipboard stays allowed (Copy link).
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
STRICT_TRANSPORT_SECURITY = "max-age=31536000; includeSubDomains"
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _host_name(host_header: str) -> str:
    """The name part of a Host header, lower-cased, without port or IPv6 brackets."""
    try:
        name = urlsplit("//" + host_header).hostname
    except ValueError:
        return ""
    return (name or "").rstrip(".").lower()


def local_host_allowed(host_header: str | None) -> bool:
    """In local mode, only answer to loopback names and names the owner configured.

    Without this, a web page could re-point its own domain at 127.0.0.1 (DNS
    rebinding); the browser would then treat the workspace as that page's origin.
    """
    settings = get_settings()
    if settings.perfagent_access_mode != "local":
        return True  # hosted mode sits behind the sign-in gateway
    name = _host_name(host_header or "")
    if not name:
        return False
    allowed = set(_LOOPBACK_HOSTS)
    allowed.update(h.rstrip(".").lower() for h in settings.perfagent_allowed_hosts)
    allowed.update(_host_name(urlsplit(o).netloc) for o in settings.perfagent_trusted_browser_origins)
    return name in allowed


class BrowserWriteProtection:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        if not local_host_allowed(Headers(scope=scope).get("host")):
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
                return
            response = JSONResponse(
                {
                    "detail": "PerfAgent only answers at localhost or 127.0.0.1. To use another "
                    "address, add it to PERFAGENT_ALLOWED_HOSTS."
                },
                status_code=400,
            )
            await response(scope, receive, send)
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def secure_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                response_headers["X-Content-Type-Options"] = "nosniff"
                response_headers["X-Frame-Options"] = "DENY"
                # A route may ask for less (client links send no referrer at all).
                if "referrer-policy" not in response_headers:
                    response_headers["Referrer-Policy"] = "same-origin"
                response_headers["Permissions-Policy"] = PERMISSIONS_POLICY
                # Other sites cannot hold a handle to our window or embed our files.
                response_headers["Cross-Origin-Opener-Policy"] = "same-origin"
                response_headers["Cross-Origin-Resource-Policy"] = "same-site"
                content_type = response_headers.get("content-type", "")
                if content_type.startswith("application/json"):
                    response_headers["Cache-Control"] = "no-store"
                if content_type.startswith("text/html") and "content-security-policy" not in response_headers:
                    response_headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
                # Hosted only: on a local https setup HSTS would stick to every localhost port.
                if scope.get("scheme") == "https" and get_settings().perfagent_access_mode == "managed":
                    response_headers["Strict-Transport-Security"] = STRICT_TRANSPORT_SECURITY
            await send(message)

        if scope["method"] in _READ_METHODS:
            await self.app(scope, receive, secure_send)
            return

        headers = Headers(scope=scope)
        origins = headers.getlist("origin")
        if origins:
            url = URL(scope=scope)
            own_origin = f"{url.scheme}://{url.netloc}"
            trusted = get_settings().perfagent_trusted_browser_origins
            permitted = (
                len(origins) == 1 and origins[0] != "null" and (origins[0] == own_origin or origins[0] in trusted)
            )
        else:
            # CLI clients send no Fetch Metadata. Browser requests marked as coming
            # from another origin need an explicit, trusted Origin.
            permitted = headers.get("sec-fetch-site") in (None, "same-origin", "none")

        if not permitted:
            response = JSONResponse(
                {"detail": "This browser origin is not allowed to modify PerfAgent."},
                status_code=403,
            )
            await response(scope, receive, secure_send)
            return
        await self.app(scope, receive, secure_send)
