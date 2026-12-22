"""Import endpoints from OpenAPI/Swagger, Postman collections, HAR captures, cURL
commands (importers/curl.py) and JMeter test plans (importers/jmeter.py).

All three parsers normalize to the same shape — a list of ImportedEndpoint — so the
UI and planner treat them identically. This removes the "type every endpoint by
hand" step for real APIs.

  - OpenAPI/Swagger: structured spec -> every path+method, with a sample body from
    the request schema when present.
  - Postman: a collection's requests -> method, path, body.
  - HAR: a recorded browser/API session -> the real requests that happened (and, as a
    bonus, their order, which later helps correlation).

Deterministic, no LLM. The target base URL is also inferred where possible.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from perfagent.contracts.response_shape import response_shape
from perfagent.importers.evidence import (
    MAX_HEADER_VALUE,
    HarCorrelator,
    har_response_json,
    json_fields,
    json_response_schema,
    keep_correlations,
    openapi_response_evidence,
    postman_captures,
    postman_saved_responses,
    resolve_ref,
    resolve_shape_ref,
)


@dataclass
class ImportedEndpoint:
    method: str
    path: str
    example_body: dict | None = None
    description: str = ""
    # Evidence for the planner (all optional; empty when the source has none).
    expected_statuses: list[int] = field(default_factory=list)
    response_fields: list[str] = field(default_factory=list)
    call_count: int | None = None
    correlations: list[dict] = field(default_factory=list)
    # Request details from cURL and JMeter imports (empty for the other formats).
    headers: dict[str, str] = field(default_factory=dict)
    secret_headers: dict[str, str] = field(default_factory=dict)  # sent, but shown masked
    query_params: dict[str, str] = field(default_factory=dict)
    body_format: str | None = None  # json | form | multipart | raw
    raw_body: str = ""
    content_type: str = ""
    files: list[dict] = field(default_factory=list)
    extract: list[dict] = field(default_factory=list)
    assertions: list[dict] = field(default_factory=list)
    # API description details used by Describe to pick and wire a journey (OpenAPI only).
    tags: list[str] = field(default_factory=list)
    header_params: list[dict] = field(default_factory=list)  # {name, required, example}
    request_types: list[str] = field(default_factory=list)  # request body media types
    response_json: bool | None = None  # False when the success reply is a file, not JSON
    needs_auth: bool = False
    # Query parameters the API description marks as required (OpenAPI only).
    required_query: list[str] = field(default_factory=list)
    # Sign-in headers the import left out (a recorded Cookie), named so Describe can say so.
    dropped_headers: list[str] = field(default_factory=list)

    def request_details(self) -> dict:
        """The optional request fields, only when an importer set them."""
        details = {
            "headers": self.headers,
            "secret_headers": self.secret_headers,
            "query_params": self.query_params,
            "body_format": self.body_format,
            "raw_body": self.raw_body,
            "content_type": self.content_type,
            "files": self.files,
            "extract": self.extract,
            "assertions": self.assertions,
        }
        out = {key: value for key, value in details.items() if value}
        if self.secret_headers:
            out["secret_headers_shown"] = {key: mask_secret(value) for key, value in self.secret_headers.items()}
        return out


@dataclass
class ImportResult:
    source: str
    base_url: str = ""
    endpoints: list[ImportedEndpoint] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # JMeter: the thread group's users, ramp-up and duration, and CSV files it reads.
    suggested_load: dict | None = None
    data_files: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        extra = {}
        if self.suggested_load:
            extra["suggested_load"] = self.suggested_load
        if self.data_files:
            extra["data_files"] = self.data_files
        return {
            **extra,
            "source": self.source,
            "base_url": self.base_url,
            "warnings": self.warnings,
            "endpoints": [
                {
                    "method": e.method,
                    "path": e.path,
                    "example_body": e.example_body,
                    "description": e.description,
                    "evidence_source": self.source if self.source in {"openapi", "postman", "har"} else None,
                    "expected_statuses": e.expected_statuses,
                    "response_fields": e.response_fields,
                    "call_count": e.call_count,
                    "correlations": e.correlations,
                    **e.request_details(),
                }
                for e in self.endpoints
            ],
        }


class ImportError_(ValueError):
    """Raised when a file can't be parsed as the detected/declared format."""


def mask_secret(value: str) -> str:
    """How a sign-in value is shown: the scheme word kept, the secret hidden."""
    scheme, _, rest = value.partition(" ")
    if rest and scheme.lower() in {"bearer", "basic", "token", "digest", "apikey"}:
        return scheme + " •••"
    return "•••"


_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}


# ---------- format detection ----------


def detect_format(filename: str, content: str) -> str:
    name = (filename or "").lower()
    if name.endswith(".har"):
        return "har"
    stripped = content.lstrip()
    if name.endswith(".jmx") or (stripped.startswith("<") and "<jmeterTestPlan" in content[:2000]):
        return "jmeter"
    # cURL commands, possibly after comment lines and a "$ " prompt.
    if re.match(r"(?:\s*#[^\n]*\n)*\s*(?:\$\s*)?curl(?:\.exe)?\s", stripped):
        return "curl"
    try:
        obj = json.loads(stripped) if stripped.startswith(("{", "[")) else None
    except json.JSONDecodeError:
        obj = None
    if isinstance(obj, dict):
        if "openapi" in obj or "swagger" in obj:
            return "openapi"
        if "log" in obj and isinstance(obj.get("log"), dict) and "entries" in obj["log"]:
            return "har"
        info = obj.get("info", {})
        if isinstance(info, dict) and ("_postman_id" in info or "schema" in info) and "item" in obj:
            return "postman"
    # yaml-ish openapi
    if "openapi:" in content[:200] or "swagger:" in content[:200]:
        return "openapi_yaml"
    return "unknown"


# ---------- OpenAPI / Swagger ----------

_FORMAT_SAMPLES = {
    "email": "user@example.com",
    "date-time": "2026-01-15T10:00:00Z",
    "date": "2026-01-15",
    "time": "10:00:00",
    "uuid": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "uri": "https://example.com",
    "url": "https://example.com",
    "hostname": "example.com",
    "ipv4": "192.0.2.1",
    "phone": "+15550100",
}
_DIGITS = re.compile(r"^\^?(?:\[0-9\]|\\d)\{(\d+)(?:,\d*)?\}\$?$")


def _string_sample(schema: dict) -> str:
    """A string the schema accepts: its format, a digits-only pattern, or a long enough word."""
    if schema.get("format") in _FORMAT_SAMPLES:
        return _FORMAT_SAMPLES[schema["format"]]
    digits = _DIGITS.match(schema.get("pattern") or "")
    if digits:
        return ("1234567890" * 4)[: int(digits.group(1))]
    value = "string"
    low, high = schema.get("minLength"), schema.get("maxLength")
    if isinstance(low, int) and low > len(value):
        value = (value * (low // len(value) + 1))[:low]
    if isinstance(high, int) and 0 < high < len(value):
        value = value[:high]
    return value


def _number_sample(schema: dict) -> int | float:
    """The schema's minimum (or just above an exclusive one), else 0."""
    if isinstance(schema.get("minimum"), (int, float)):
        return schema["minimum"]
    exclusive = schema.get("exclusiveMinimum")
    if isinstance(exclusive, (int, float)) and not isinstance(exclusive, bool):
        return exclusive + 1
    return 0


_VALUE_HINTS = ("example", "examples", "default", "const", "enum")


def _has_value_hint(schema, spec: dict | None, depth: int = 0) -> bool:
    """The schema says what to send: an example, default, constant or list of choices, or an
    object or list whose parts do."""
    if spec is not None:
        schema = resolve_ref(spec, schema)
    if not isinstance(schema, dict) or depth > 6:
        return False
    if any(schema.get(key) not in (None, []) for key in _VALUE_HINTS):
        return True
    choices = [c for key in ("anyOf", "oneOf", "allOf") for c in schema.get(key) or []]
    if any(_has_value_hint(c, spec, depth + 1) for c in choices):
        return True
    if any(_has_value_hint(v, spec, depth + 1) for v in (schema.get("properties") or {}).values()):
        return True
    return _has_value_hint(schema.get("items"), spec, depth + 1) if schema.get("items") else False


def _sample_from_schema(schema: dict, depth: int = 0, spec: dict | None = None) -> object:
    """Produce an example value the schema accepts (best effort, local $refs followed).

    Uses what the spec offers, in order: example, examples, default, const, enum, then
    choices (anyOf/oneOf: the first non-null one), allOf (merged), and finally the type
    with its format, pattern, length and minimum. Without any hints, strings stay
    "string" and numbers 0, as before.
    """
    if spec is not None:
        schema = resolve_ref(spec, schema)
    if not isinstance(schema, dict) or depth > 6:
        return None
    if "example" in schema:
        return schema["example"]
    if isinstance(schema.get("examples"), list) and schema["examples"]:
        return schema["examples"][0]
    if "default" in schema and schema["default"] is not None:
        return schema["default"]
    if "const" in schema:
        return schema["const"]
    if isinstance(schema.get("enum"), list) and schema["enum"]:
        return next((v for v in schema["enum"] if v is not None), schema["enum"][0])
    for key in ("anyOf", "oneOf"):
        choices = [resolve_ref(spec, c) if spec is not None else c for c in schema.get(key) or []]
        usable = [c for c in choices if isinstance(c, dict) and c.get("type") != "null"]
        if usable:
            return _sample_from_schema(usable[0], depth + 1, spec)
        if choices:
            return None
    if schema.get("allOf"):
        merged: dict = {"type": "object", "properties": {}}
        for part in schema["allOf"]:
            part = resolve_ref(spec, part) if spec is not None else part
            if isinstance(part, dict):
                merged["properties"].update(part.get("properties") or {})
                for key in ("example", "examples", "enum", "format", "type"):
                    if key in part and key != "type":
                        merged[key] = part[key]
        return _sample_from_schema(merged, depth + 1, spec)
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), None)
    if t == "object" or "properties" in schema:
        out = {}
        required = schema.get("required")
        for k, v in (schema.get("properties") or {}).items():
            # An optional field the description gives no value for would only send placeholder
            # text such as "string"; it is left out, as a real client would.
            if isinstance(required, list) and required and k not in required and not _has_value_hint(v, spec):
                continue
            out[k] = _sample_from_schema(v, depth + 1, spec)
        return out
    if t == "array":
        item = _sample_from_schema(schema.get("items", {}), depth + 1, spec)
        count = max(1, schema.get("minItems") or 1)
        return [item] * count if item is not None else []
    if t == "integer" or t == "number":
        return _number_sample(schema)
    if t == "boolean":
        return True
    if t == "string":
        return _string_sample(schema)
    return None


def _load_spec(content: str) -> dict:
    """Parse an OpenAPI spec that may be JSON or YAML."""
    stripped = content.lstrip()
    if stripped.startswith(("{", "[")):
        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            raise ImportError_(f"OpenAPI JSON is invalid: {e}") from e
    # try YAML
    try:
        import yaml
    except ImportError as e:
        raise ImportError_("this looks like YAML — install pyyaml (uv add pyyaml) or convert the spec to JSON") from e
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as e:
        raise ImportError_(f"OpenAPI YAML is invalid: {e}") from e
    if not isinstance(data, dict):
        raise ImportError_("OpenAPI spec must be a mapping")
    return data


def _success_is_json(spec: dict, op: dict) -> bool | None:
    """None when the description does not say; False when every success reply is a non-JSON file."""
    produces = op.get("produces", spec.get("produces"))
    if isinstance(produces, list) and produces:
        return any("json" in str(kind) for kind in produces)
    kinds: list[str] = []
    responses = op.get("responses")
    for code, reply in (responses if isinstance(responses, dict) else {}).items():
        if str(code).startswith("2") and isinstance(reply, dict):
            kinds += list((reply.get("content") or {}).keys())
    if not kinds:
        return None
    return any("json" in kind for kind in kinds)


def parse_openapi(content: str) -> ImportResult:
    spec = _load_spec(content)
    res = ImportResult(source="openapi")

    # base url from servers (OAS3) or host+basePath (Swagger2)
    servers = spec.get("servers")
    if isinstance(servers, list) and servers and isinstance(servers[0], dict):
        res.base_url = str(servers[0].get("url", "")).rstrip("/")
    elif spec.get("host"):
        scheme = (spec.get("schemes") or ["https"])[0]
        res.base_url = f"{scheme}://{spec['host']}{spec.get('basePath', '')}".rstrip("/")

    paths = spec.get("paths", {})
    if not isinstance(paths, dict) or not paths:
        raise ImportError_("OpenAPI spec has no paths")

    for path, item in paths.items():
        if not isinstance(item, dict):
            continue
        for method, op in item.items():
            if method.lower() not in _METHODS or not isinstance(op, dict):
                continue
            body = None
            # OAS3 requestBody
            rb = op.get("requestBody", {})
            if isinstance(rb, dict):
                content_obj = rb.get("content", {})
                appjson = content_obj.get("application/json", {})
                schema = appjson.get("schema")
                if schema:
                    sample = _sample_from_schema(schema, spec=spec)
                    if isinstance(sample, dict):
                        body = sample
            # Swagger2 body parameter
            if body is None:
                for p in op.get("parameters", []) or []:
                    if isinstance(p, dict) and p.get("in") == "body" and p.get("schema"):
                        sample = _sample_from_schema(p["schema"], spec=spec)
                        if isinstance(sample, dict):
                            body = sample
            statuses, fields = openapi_response_evidence(spec, op)
            assertions = []
            successful = [code for code in statuses if 200 <= code < 300]
            responses = op.get("responses") or {}
            schemas = [json_response_schema(spec, responses.get(str(code), responses.get(code))) for code in successful]
            produces = op.get("produces", spec.get("produces"))
            if isinstance(produces, list) and "application/json" not in produces:
                schemas = []
            exact_success = len(successful) == 1 and not any(str(code).upper() == "2XX" for code in responses)
            if exact_success and schemas and schemas[0] is not None:
                try:
                    shape = response_shape(schemas[0], lambda node: resolve_shape_ref(spec, node))
                    encoded = json.dumps(shape, ensure_ascii=True)
                    if len(encoded) > 24_000:
                        raise ValueError("The response schema is too large.")
                    assertions = [
                        {"kind": "status", "value": str(successful[0])},
                        {"kind": "json_shape", "value": encoded},
                    ]
                except ValueError as error:
                    res.warnings.append(f"{method.upper()} {path}: {error} No response shape check added.")
            elif any(schema is not None for schema in schemas):
                res.warnings.append(f"{method.upper()} {path}: Multiple success statuses. Review the response checks.")
            params = [
                p for p in [*(item.get("parameters") or []), *(op.get("parameters") or [])] if isinstance(p, dict)
            ]
            header_params = [
                {
                    "name": str(p.get("name", "")),
                    "required": bool(p.get("required")),
                    "example": p.get("example", (p.get("schema") or {}).get("example")),
                }
                for p in params
                if p.get("in") == "header" and p.get("name")
            ]
            request_types = list((rb.get("content") or {}).keys()) if isinstance(rb, dict) else []
            request_types += ["multipart/form-data" for p in params if p.get("in") == "formData"][:1]
            res.endpoints.append(
                ImportedEndpoint(
                    method=method.upper(),
                    path=path,
                    example_body=body,
                    description=str(op.get("summary") or op.get("operationId") or "")[:120],
                    expected_statuses=statuses,
                    response_fields=fields,
                    assertions=assertions,
                    tags=[str(tag) for tag in op.get("tags") or [] if isinstance(tag, str)][:5],
                    header_params=header_params,
                    request_types=request_types,
                    response_json=_success_is_json(spec, op),
                    needs_auth=bool(op.get("security", spec.get("security")))
                    or any(h["name"].lower() == "authorization" for h in header_params),
                    required_query=[
                        str(p["name"]) for p in params if p.get("in") == "query" and p.get("required") and p.get("name")
                    ],
                )
            )
    if not res.endpoints:
        raise ImportError_("no operations found in the OpenAPI spec")
    return res


# ---------- Postman collection ----------


_POSTMAN_LEADING_VAR = re.compile(r"^\{\{\s*([^{}]+?)\s*\}\}")


def _postman_raw(url, variables: dict[str, str]) -> str:
    """The request's address as text, with a leading {{base}} filled from the collection's
    variables (or dropped when the collection does not say what it is)."""
    raw = url if isinstance(url, str) else (url.get("raw", "") if isinstance(url, dict) else "")
    raw = str(raw or "").strip()
    match = _POSTMAN_LEADING_VAR.match(raw)
    if match:
        raw = variables.get(match.group(1), "").rstrip("/") + raw[match.end() :]
    return raw


def _postman_url_path(url, variables: dict[str, str] | None = None) -> str:
    """Postman url may be a string or an object with 'path' list / 'raw'."""
    raw = _postman_raw(url, variables or {})
    if raw:
        path = urlsplit(raw if "://" in raw or raw.startswith("/") else "/" + raw).path
        return path or "/"
    if isinstance(url, dict) and isinstance(url.get("path"), list):
        return "/" + "/".join(str(p).strip("/") for p in url["path"] if p is not None)
    return "/"


def _postman_base(url, variables: dict[str, str] | None = None) -> str:
    sp = urlsplit(_postman_raw(url, variables or {}))
    if sp.scheme and sp.netloc:
        return f"{sp.scheme}://{sp.netloc}"
    return ""


def _postman_query(url, variables: dict[str, str]) -> dict[str, str]:
    from urllib.parse import parse_qsl

    if isinstance(url, dict) and isinstance(url.get("query"), list):
        return {
            str(q["key"]): str(q.get("value") if q.get("value") is not None else "")
            for q in url["query"]
            if isinstance(q, dict) and q.get("key") and not q.get("disabled")
        }
    return dict(parse_qsl(urlsplit(_postman_raw(url, variables)).query, keep_blank_values=True))


def _postman_headers(endpoint: ImportedEndpoint, header_list: list[dict]) -> None:
    """Plain headers are kept; a {{var}} becomes ${var}; sign-in headers are kept hidden."""
    from perfagent.importers.request_parts import split_headers

    pairs = [
        (str(h.get("key", "")), re.sub(r"\{\{\s*([A-Za-z_][\w]*)\s*\}\}", r"${\1}", str(h.get("value", ""))))
        for h in header_list
    ]
    plain, secret, _content_type = split_headers(pairs)
    endpoint.headers = plain
    endpoint.secret_headers = secret


def parse_postman(content: str) -> ImportResult:
    try:
        col = json.loads(content)
    except json.JSONDecodeError as e:
        raise ImportError_(f"Postman collection must be JSON: {e}") from e
    res = ImportResult(source="postman")
    variables = {
        str(v["key"]): str(v.get("value") or "")
        for v in col.get("variable") or []
        if isinstance(v, dict) and v.get("key") and not v.get("disabled")
    }

    def walk(items):
        for it in items or []:
            if not isinstance(it, dict):
                continue
            if "item" in it:  # folder
                walk(it["item"])
                continue
            req = it.get("request")
            if not isinstance(req, dict):
                continue
            method = str(req.get("method", "GET")).upper()
            url = req.get("url", "")
            path = _postman_url_path(url, variables)
            if not res.base_url:
                res.base_url = _postman_base(url, variables)
            body = None
            b = req.get("body", {})
            if isinstance(b, dict) and b.get("mode") == "raw" and b.get("raw"):
                try:
                    parsed = json.loads(b["raw"])
                    if isinstance(parsed, dict):
                        body = parsed
                except json.JSONDecodeError:
                    pass
            statuses, fields = postman_saved_responses(it)
            res.endpoints.append(
                ImportedEndpoint(
                    method=method,
                    path=path,
                    example_body=body,
                    description=str(it.get("name", ""))[:120],
                    expected_statuses=statuses,
                    response_fields=fields,
                )
            )
            captures.append(postman_captures(it))
            header_list = [h for h in req.get("header") or [] if isinstance(h, dict) and not h.get("disabled")]
            headers.append(header_list)
            res.endpoints[-1].query_params = _postman_query(url, variables)
            _postman_headers(res.endpoints[-1], header_list)

    captures: list[list[dict]] = []
    headers: list[list[dict]] = []
    walk(col.get("item", []))
    dropped = _postman_evidence(res.endpoints, captures, headers)
    if not res.endpoints:
        raise ImportError_("no requests found in the Postman collection")
    if dropped:
        res.warnings.append(
            f"{dropped} saved variable use(s) were left as they are because a request can carry at most "
            "20 captured values. Check those requests in Review."
        )
    return res


_POSTMAN_VAR = r"\{\{\s*%s\s*\}\}"


def _replace_in_body(value, old: str, new):
    """Replace ``old`` inside the string leaves of a JSON body (a whole leaf equal to ``old`` becomes ``new``)."""
    if isinstance(value, dict):
        return {key: _replace_in_body(item, old, new) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_in_body(item, old, new) for item in value]
    if isinstance(value, str):
        if value == old:
            return new
        if isinstance(new, str) and old in value:
            return value.replace(old, new)
    return value


def _postman_evidence(endpoints: list[ImportedEndpoint], captures: list[list[dict]], headers: list[list[dict]]) -> int:
    """Call counts, and variables a test script saves that later requests use.

    A ``{{var}}`` that a captured variable fills becomes ``${var}`` in the path and body,
    the same placeholder a HAR import produces. Returns how many uses were dropped
    because an endpoint already had the most captured values a plan accepts.
    """
    import re

    counts: dict[tuple[str, str], int] = {}
    for endpoint in endpoints:
        counts[(endpoint.method, endpoint.path)] = counts.get((endpoint.method, endpoint.path), 0) + 1
    for endpoint in endpoints:
        endpoint.call_count = counts[(endpoint.method, endpoint.path)]

    saved: dict[str, tuple[ImportedEndpoint, dict]] = {}
    dropped = 0
    for index, endpoint in enumerate(endpoints):
        body_text = json.dumps(endpoint.example_body) if endpoint.example_body is not None else ""
        for var, (producer, capture) in saved.items():
            pattern = re.compile(_POSTMAN_VAR % re.escape(var))
            link = {
                "var": var,
                "from_method": producer.method,
                "from_path": producer.path,
                "source": capture["source"],
                "source_path": capture["source_path"],
            }
            if pattern.search(endpoint.path):
                endpoint.correlations.append({**link, "used_in": "path", "field": ""})
            if pattern.search(body_text):
                endpoint.correlations.append({**link, "used_in": "body", "field": ""})
            for header in headers[index]:
                value = str(header.get("value", ""))
                if pattern.search(value):
                    key = str(header.get("key", ""))
                    header_value = pattern.sub("${" + var + "}", value)
                    if key and len(key) <= 200 and len(header_value) <= MAX_HEADER_VALUE:
                        endpoint.correlations.append(
                            {**link, "used_in": "header", "field": key, "header_value": header_value}
                        )
        endpoint.correlations, extra = keep_correlations(endpoint.correlations)
        dropped += len(extra)
        for link in endpoint.correlations:
            pattern = re.compile(_POSTMAN_VAR % re.escape(link["var"]))
            placeholder = "${" + link["var"] + "}"
            if link["used_in"] == "path":
                endpoint.path = pattern.sub(lambda _m, p=placeholder: p, endpoint.path)
            elif link["used_in"] == "body" and endpoint.example_body is not None:
                endpoint.example_body = _postman_body_sub(endpoint.example_body, pattern, placeholder)
        for capture in captures[index]:
            saved[capture["var"]] = (endpoint, capture)
    return dropped


def _postman_body_sub(value, pattern, placeholder: str):
    if isinstance(value, dict):
        return {key: _postman_body_sub(item, pattern, placeholder) for key, item in value.items()}
    if isinstance(value, list):
        return [_postman_body_sub(item, pattern, placeholder) for item in value]
    if isinstance(value, str):
        return pattern.sub(lambda _m: placeholder, value)
    return value


# ---------- HAR ----------

_STATIC = (
    ".js", ".mjs", ".css", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif", ".bmp",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".ico", ".map", ".mp4", ".webm", ".mp3",
)  # fmt: skip
_STATIC_TYPES = ("image/", "font/", "video/", "audio/", "text/css", "text/javascript", "application/javascript")
# Browser headers a load test should not replay: k6 keeps the cookies the site sets during
# the test, and the rest describe the browser, not the API call.
_HAR_BROWSER_HEADERS = {
    "cookie", "user-agent", "accept-language", "referer", "origin", "dnt", "pragma", "cache-control",
    "if-none-match", "if-modified-since", "purpose", "x-client-data",
}  # fmt: skip


def _har_static(path: str, entry: dict) -> bool:
    if any(path.lower().endswith(ext) for ext in _STATIC):
        return True
    mime = str(((entry.get("response") or {}).get("content") or {}).get("mimeType") or "").lower()
    return mime.startswith(_STATIC_TYPES)


def _har_host(entries: list) -> str:
    """The site the recording is about: the host with the most non-static requests."""
    counts: dict[str, int] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        parts = urlsplit(str((entry.get("request") or {}).get("url", "")))
        if parts.scheme in ("http", "https") and parts.netloc and not _har_static(parts.path or "/", entry):
            counts[parts.netloc] = counts.get(parts.netloc, 0) + 1
    return max(counts, key=lambda host: counts[host]) if counts else ""


def _har_details(endpoint: ImportedEndpoint, req: dict, sp, links: list[dict], body_text: str, mime: str) -> None:
    """Query, headers and a non-JSON body of the first recorded call of an endpoint."""
    from urllib.parse import parse_qsl

    from perfagent.importers.request_parts import classify_body, split_headers

    query = req.get("queryString")
    if isinstance(query, list) and query:
        endpoint.query_params = {
            str(item.get("name")): str(item.get("value", ""))
            for item in query
            if isinstance(item, dict) and item.get("name")
        }
    elif sp.query:
        endpoint.query_params = dict(parse_qsl(sp.query, keep_blank_values=True))
    templated = {
        str(link["field"]).lower(): link["header_value"]
        for link in links
        if link.get("used_in") == "header" and link.get("header_value")
    }
    pairs = []
    for header in req.get("headers") or []:
        if not isinstance(header, dict) or not isinstance(header.get("value"), str):
            continue
        name = str(header.get("name", ""))
        if name.lower() in _HAR_BROWSER_HEADERS:
            if name.lower() == "cookie" and "Cookie" not in endpoint.dropped_headers:
                endpoint.dropped_headers.append("Cookie")
            continue
        pairs.append((name, templated.get(name.lower(), header["value"])))
    endpoint.headers, endpoint.secret_headers, content_type = split_headers(pairs)
    if endpoint.example_body is None and body_text:
        body = classify_body(body_text, mime or content_type)
        endpoint.body_format = body.get("body_format")
        endpoint.example_body = body.get("example_body")
        endpoint.raw_body = body.get("raw_body", "")
        endpoint.content_type = body.get("content_type", "")
        if endpoint.body_format == "json":
            endpoint.body_format = None  # JSON is the plan's default


def _har_entries(har) -> list[dict]:
    """The recording's entries with the fields the import reads checked for type.

    An entry whose request or URL is not usable is skipped; a response, content or method of
    the wrong type is treated as missing. A file with nothing usable is a clear import error."""
    log = har.get("log") if isinstance(har, dict) else None
    if not isinstance(log, dict):
        raise ImportError_("This is not a HAR file: it needs a log object with entries.")
    entries = log.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ImportError_("HAR has no entries")
    clean = []
    for entry in entries:
        request = entry.get("request") if isinstance(entry, dict) else None
        if not isinstance(request, dict) or not isinstance(request.get("url"), str):
            continue
        method = request.get("method", "GET")
        if not isinstance(method, str) or not re.fullmatch(r"[A-Za-z]{3,7}", method):
            continue
        response = entry.get("response") if isinstance(entry.get("response"), dict) else {}
        if not isinstance(response.get("content", {}), dict):
            response = {**response, "content": {}}
        if not isinstance(request.get("headers", []), list):
            request = {**request, "headers": []}
        clean.append({**entry, "request": request, "response": response})
    if not clean:
        raise ImportError_("HAR has no usable requests: each entry needs a request with a method and a URL.")
    return clean


def parse_har(content: str) -> ImportResult:
    """Recorded requests, deduplicated, with what the recording shows about each one.

    Values that a response returned and a later request sent (an order id in a path, a
    token in a header) become ``${var}`` placeholders with the capture recorded, so the
    planner can wire the capture instead of replaying a stale recorded value.
    """
    try:
        har = json.loads(content)
    except json.JSONDecodeError as e:
        raise ImportError_(f"HAR must be JSON: {e}") from e
    res = ImportResult(source="har")
    entries = _har_entries(har)

    correlator = HarCorrelator()
    by_key: dict[tuple[str, str], ImportedEndpoint] = {}
    host = _har_host(entries)
    elsewhere: dict[str, int] = {}
    for en in entries:
        if not isinstance(en, dict):
            continue
        req = en.get("request", {}) or {}
        method = str(req.get("method", "GET")).upper()
        url = req.get("url", "")
        sp = urlsplit(url)
        path = sp.path or "/"
        # only keep API-ish calls (skip static assets)
        if _har_static(path, en):
            continue
        if host and sp.netloc and sp.netloc != host:
            elsewhere[sp.netloc] = elsewhere.get(sp.netloc, 0) + 1
            continue  # analytics, CDNs and other sites are not the system under test
        if not res.base_url and sp.scheme and sp.netloc:
            res.base_url = f"{sp.scheme}://{sp.netloc}"
        body = None
        pd = req.get("postData", {})
        body_text, mime = "", ""
        if isinstance(pd, dict):
            mime = str(pd.get("mimeType") or "")
            body_text = pd["text"] if isinstance(pd.get("text"), str) else ""
            if not body_text and isinstance(pd.get("params"), list):
                if "multipart" in mime.lower():
                    pass  # file uploads are not in a HAR; add the body in Review
                else:
                    from urllib.parse import urlencode

                    body_text = urlencode(
                        [(str(p.get("name", "")), str(p.get("value", ""))) for p in pd["params"] if isinstance(p, dict)]
                    )
                    mime = mime or "application/x-www-form-urlencoded"
        if body_text:
            try:
                parsed = json.loads(body_text)
                if isinstance(parsed, dict):
                    body = parsed
            except json.JSONDecodeError:
                pass
        path, body, links = correlator.template_request(method, path, body, req.get("headers") or [])
        key = (method, path)
        endpoint = by_key.get(key)
        payload = har_response_json(en)
        if endpoint is None:
            endpoint = by_key[key] = ImportedEndpoint(method=method, path=path, example_body=body, call_count=0)
            _har_details(endpoint, req, sp, links, body_text if body is None else "", mime)
            res.endpoints.append(endpoint)
        endpoint.call_count = (endpoint.call_count or 0) + 1
        status = (en.get("response") or {}).get("status")
        if isinstance(status, int) and 100 <= status <= 599 and status not in endpoint.expected_statuses:
            endpoint.expected_statuses = sorted([*endpoint.expected_statuses, status])
        if not endpoint.response_fields:
            endpoint.response_fields = json_fields(payload)
        for link in links:
            if link["from_method"] == method and link["from_path"] == path:
                continue  # a request cannot capture its own input
            if not any(
                existing["var"] == link["var"]
                and existing["used_in"] == link["used_in"]
                and existing["field"] == link["field"]
                for existing in endpoint.correlations
            ):
                endpoint.correlations.append(link)
            elif link["used_in"] == "body" and endpoint.example_body is not body:
                pass  # this call's body is not the example; nothing to restore later
        correlator.record_response(method, path, en, payload)
    if not res.endpoints:
        raise ImportError_("no API requests found in the HAR (only static assets?)")
    if elsewhere:
        sites = sorted(elsewhere, key=lambda name: -elsewhere[name])
        res.warnings.append(
            f"Left out {sum(elsewhere.values())} request(s) to other sites ({', '.join(sites[:4])}"
            f"{', …' if len(sites) > 4 else ''}): only {host} is tested."
        )
    dropped = 0
    for endpoint in res.endpoints:
        endpoint.correlations, extra = keep_correlations(endpoint.correlations)
        kept = {(link["var"], link["used_in"]) for link in endpoint.correlations}
        for link in extra:
            # Over the limit a plan accepts: send the recorded value as it was.
            if (link["var"], link["used_in"]) in kept:
                continue
            dropped += 1
            placeholder = "${" + link["var"] + "}"
            if link["used_in"] == "path":
                endpoint.path = "/".join(
                    str(link["_value"]) if seg == placeholder else seg for seg in endpoint.path.split("/")
                )
            elif link["used_in"] == "body" and endpoint.example_body is not None:
                endpoint.example_body = _replace_in_body(endpoint.example_body, placeholder, link["_value"])
        for link in endpoint.correlations:
            link.pop("_value", None)
    if dropped:
        res.warnings.append(
            f"{dropped} reused value(s) were kept as recorded because a request can carry at most "
            "20 captured values. Check those requests in Review."
        )
    linked = sum(len(e.correlations) for e in res.endpoints)
    if linked:
        res.warnings.append(
            f"Found {linked} value(s) that a response returned and a later request sent; they are "
            "now placeholders that the plan captures from the earlier response. Check them in Review."
        )
    return res


# ---------- dispatch ----------


def import_endpoints(filename: str, content: str, fmt: str | None = None) -> ImportResult:
    """Parse endpoints from content. Format auto-detected unless given.

    A field of an unexpected type that a parser did not check (a list where an object belongs)
    is a clear import error, never a server error."""
    try:
        return _import_endpoints(filename, content, fmt)
    except (AttributeError, TypeError, KeyError, IndexError) as error:
        raise ImportError_(
            "The file has an unexpected shape: a field holds the wrong kind of value "
            f"({type(error).__name__}). Check that it is a valid export from its tool."
        ) from error


def _import_endpoints(filename: str, content: str, fmt: str | None = None) -> ImportResult:
    if not content.strip():
        raise ImportError_("file is empty")
    fmt = fmt or detect_format(filename, content)
    if fmt == "openapi":
        return parse_openapi(content)
    if fmt == "openapi_yaml":
        return parse_openapi(content)
    if fmt == "postman":
        return parse_postman(content)
    if fmt == "har":
        return parse_har(content)
    if fmt == "curl":
        from perfagent.importers.curl import parse_curl

        return parse_curl(content)
    if fmt == "jmeter":
        from perfagent.importers.jmeter import parse_jmeter

        return parse_jmeter(content)
    raise ImportError_(
        "could not detect format — expected OpenAPI JSON, a Postman collection, a .har file, "
        "a JMeter .jmx test plan or curl commands"
    )
