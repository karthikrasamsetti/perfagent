"""Shared pieces for importers that read whole requests (cURL commands, JMeter plans).

They decide which headers to keep, which hold sign-in secrets, how a body is sent
(JSON, form, raw text such as XML, or a file upload), and what sample file stands in
for a file the import cannot read.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import posixpath
import re
from urllib.parse import parse_qsl

# Headers a browser or client sets by itself; replaying them adds noise or breaks requests.
_DROP_HEADERS = {
    "content-length",
    "host",
    "connection",
    "accept-encoding",
    "priority",
    "te",
    "upgrade-insecure-requests",
    "keep-alive",
    "transfer-encoding",
    "expect",
}
_DROP_PREFIXES = ("sec-", ":")
_SECRET_HEADERS = {"authorization", "proxy-authorization", "cookie", "x-api-key", "api-key", "apikey"}
_SECRET_NAME = re.compile(r"token|secret|api[-_]?key|session|password|auth", re.IGNORECASE)

# A 1x1 transparent PNG and a one-page PDF: small files a server accepts as real ones.
_SAMPLE_PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
_SAMPLE_PDF = (
    "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    "2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
    "trailer<</Root 1 0 R>>\n%%EOF\n"
)


def is_secret_header(name: str) -> bool:
    lowered = name.lower()
    return lowered in _SECRET_HEADERS or bool(_SECRET_NAME.search(lowered))


def split_headers(headers: list[tuple[str, str]]) -> tuple[dict[str, str], dict[str, str], str]:
    """Plain headers, secret headers (shown masked), and the Content-Type sent.

    The Content-Type is returned separately: the body type decides how it is sent.
    """
    plain: dict[str, str] = {}
    secret: dict[str, str] = {}
    content_type = ""
    for name, value in headers:
        name = name.strip()
        if not name:
            continue
        lowered = name.lower()
        if lowered == "content-type":
            content_type = value.strip()
            continue
        if lowered in _DROP_HEADERS or lowered.startswith(_DROP_PREFIXES):
            continue
        if len(value) > 500 or len(name) > 200:
            continue
        # A value that is only a placeholder (Bearer ${token}) holds no secret yet.
        hidden = is_secret_header(name) and not re.fullmatch(r"(?:\w+ )?\$\{[^}]+\}", value.strip())
        (secret if hidden else plain)[name] = value
    return plain, secret, content_type


def media_type(content_type: str) -> str:
    return content_type.split(";")[0].strip().lower()


def is_json_type(content_type: str) -> bool:
    kind = media_type(content_type)
    return kind == "application/json" or kind.endswith("+json")


def classify_body(text: str, content_type: str) -> dict:
    """How a request body is sent: fields for the endpoint (body_format, example_body,
    raw_body, content_type). Without a Content-Type, a JSON object is sent as JSON
    and ``a=1&b=2`` as a form, as tools that omit it usually mean."""
    kind = media_type(content_type)
    if not text:
        return {}
    if not kind or is_json_type(kind):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            return {"body_format": "json", "example_body": parsed}
        if is_json_type(kind):
            return {"body_format": "raw", "raw_body": text, "content_type": content_type}
    if not kind or kind == "application/x-www-form-urlencoded":
        pairs = parse_qsl(text, keep_blank_values=True)
        if pairs and all(re.fullmatch(r"[^=&]+=[^&]*", part) for part in text.split("&")):
            return {"body_format": "form", "example_body": dict(pairs)}
        return {
            "body_format": "raw",
            "raw_body": text,
            "content_type": content_type or "application/x-www-form-urlencoded",
        }
    return {"body_format": "raw", "raw_body": text, "content_type": content_type}


def sample_file(field: str, path: str, mimetype: str = "") -> dict:
    """A small stand-in file for one the import cannot read (it lives on someone's disk)."""
    filename = posixpath.basename(path.replace("\\", "/")) or "upload.txt"
    filename = re.sub(r'["\r\n]', "", filename)[:200] or "upload.txt"
    mimetype = (mimetype or mimetypes.guess_type(filename)[0] or "application/octet-stream").strip()
    part = {
        "field": re.sub(r'["\r\n]', "", field)[:100] or "file",
        "filename": filename,
        "content_type": mimetype[:200],
    }
    if mimetype == "image/png":
        return part | {"content": _SAMPLE_PNG, "encoding": "base64"}
    if mimetype == "application/pdf":
        return part | {"content": base64.b64encode(_SAMPLE_PDF.encode()).decode(), "encoding": "base64"}
    return part | {"content": "PerfAgent sample file\n"}
