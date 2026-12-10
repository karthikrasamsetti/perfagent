"""Evidence the importers pass to the planner, beyond method, path and body.

  - OpenAPI: documented success statuses and response field names (``$ref`` resolved).
  - HAR: observed statuses, sample response keys, how often each request was made, and
    values that flow from one response into a later request (correlation).
  - Postman: how often each request appears, saved example responses, and test scripts
    that save a response field into a variable used by a later request.

Everything here is deterministic. Recorded values are never kept: a correlated value is
replaced by a ``${var}`` placeholder, and only the field it came from is recorded.
"""

from __future__ import annotations

import base64
import json
import re

_MAX_FIELDS = 30
_MAX_LEAVES = 500
_ID_KEY = re.compile(r"(^|_|[a-z])(id|Id|ID|uuid|key|code|number)$")
# Keys that name a real identifier (not a status code or a count).
_IDENTIFIER_KEY = re.compile(r"(^|_|[a-z])(id|Id|ID|uuid|Uuid|UUID)$")

# Limits that match what POST /api/plan accepts (planner/spec.py DetectedCorrelation).
MAX_CORRELATIONS = 20
MAX_VAR = 64
MAX_FIELD = 200
MAX_HEADER_VALUE = 500

# Request headers that never carry a correlated value worth templating.
_SKIP_REQUEST_HEADERS = {
    "host",
    "cookie",
    "content-length",
    "content-type",
    "accept",
    "accept-encoding",
    "accept-language",
    "user-agent",
    "origin",
    "referer",
    "connection",
    "cache-control",
    "pragma",
    "if-none-match",
    "if-modified-since",
    "upgrade-insecure-requests",
    "dnt",
    "te",
}
# Response headers whose values are commonly reused by later requests.
_RESPONSE_HEADER_HINTS = ("token", "csrf", "xsrf", "session", "auth")


# ---------- JSON helpers ----------


def resolve_ref(spec: dict, schema, depth: int = 0):
    """Follow a local ``$ref`` (``#/components/schemas/X`` or ``#/definitions/X``)."""
    while isinstance(schema, dict) and isinstance(schema.get("$ref"), str) and depth < 10:
        ref = schema["$ref"]
        if not ref.startswith("#/"):
            return {}
        node = spec
        for part in ref[2:].split("/"):
            part = part.replace("~1", "/").replace("~0", "~")
            node = node.get(part, {}) if isinstance(node, dict) else {}
        schema = node
        depth += 1
    return schema


def _schema_properties(spec: dict, schema, depth: int = 0) -> tuple[dict, list[str]]:
    """Properties and required names of an object schema, merging ``allOf``."""
    schema = resolve_ref(spec, schema)
    if not isinstance(schema, dict) or depth > 4:
        return {}, []
    props = dict(schema.get("properties") or {})
    required = [name for name in schema.get("required") or [] if isinstance(name, str)]
    for part in schema.get("allOf") or []:
        more, more_required = _schema_properties(spec, part, depth + 1)
        props.update(more)
        required += more_required
    return props, required


def schema_fields(spec: dict, schema) -> list[str]:
    """Field names of an object response schema: required first, one nested level dotted.

    Array responses have no top-level fields a check could read, so they return [].
    """
    props, required = _schema_properties(spec, schema)
    names = [name for name in required if name in props] + [name for name in props if name not in required]
    out: list[str] = []
    for name in names:
        out.append(name)
        nested, nested_required = _schema_properties(spec, props[name], 1)
        for child in [n for n in nested_required if n in nested] + [n for n in nested if n not in nested_required]:
            out.append(f"{name}.{child}")
    return out[:_MAX_FIELDS]


def json_fields(value) -> list[str]:
    """Top-level keys (and one nested level) of an observed JSON object response."""
    if not isinstance(value, dict):
        return []
    out: list[str] = []
    for key, item in value.items():
        out.append(str(key))
        if isinstance(item, dict):
            out += [f"{key}.{child}" for child in item]
    return out[:_MAX_FIELDS]


def resolve_shape_ref(spec: dict, node):
    seen = set()
    while isinstance(node, dict) and "$ref" in node:
        ref = node["$ref"]
        if (
            node.keys() - {"$ref", "title", "description"}
            or not isinstance(ref, str)
            or not ref.startswith("#/")
            or ref in seen
            or len(seen) >= 10
        ):
            raise ValueError("The response schema has an unsupported reference.")
        seen.add(ref)
        node = resolve_ref(spec, node, depth=9)
    return node


def json_response_schema(spec: dict, response) -> dict | None:
    response = resolve_ref(spec, response)
    if not isinstance(response, dict):
        return None
    content = response.get("content")
    if isinstance(content, dict):
        media = content.get("application/json")
        return media.get("schema") if isinstance(media, dict) else None
    return response.get("schema")  # Swagger 2


def openapi_response_evidence(spec: dict, op: dict) -> tuple[list[int], list[str]]:
    """Documented success statuses and the response fields of the first one."""
    responses = op.get("responses")
    if not isinstance(responses, dict):
        return [], []
    statuses = sorted(int(code) for code in map(str, responses) if code.isdigit() and 200 <= int(code) < 400)
    fields: list[str] = []
    for code in statuses:
        response = resolve_ref(spec, responses.get(str(code), responses.get(code)))
        if not isinstance(response, dict):
            continue
        schema = response.get("schema")  # Swagger 2
        content = response.get("content")  # OpenAPI 3
        if schema is None and isinstance(content, dict):
            media = next((value for key, value in content.items() if "json" in str(key).lower()), None)
            schema = media.get("schema") if isinstance(media, dict) else None
        if schema is not None:
            fields = schema_fields(spec, schema)
            break
    return statuses, fields


def _leaves(value, path: str = "", depth: int = 0):
    """Yield (path, key, value) for scalar leaves of a JSON value."""
    if depth > 6:
        return
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _leaves(item, f"{path}.{key}" if path else str(key), depth + 1)
    elif isinstance(value, list):
        for index, item in enumerate(value[:20]):
            yield from _leaves(item, f"{path}[{index}]", depth + 1)
    elif path:
        yield path, re.split(r"[.\[]", path)[-1].rstrip("]"), value


def _last_key(path: str) -> str:
    return re.split(r"[.\[]", path)[-1].rstrip("]")


def _strong(value) -> bool:
    """Distinctive on its own (a large number, or text with digits or of some length)."""
    return _candidate("", value) is not None


def _candidate(key: str, value) -> str | None:
    """The text of a response value that is distinctive enough to track, or None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        if value >= 1000 or (abs(value) >= 1 and _ID_KEY.search(key or "")):
            return str(value)
        return None
    if isinstance(value, str):
        if not 4 <= len(value) <= 4096 or any(ch.isspace() for ch in value):
            return None
        if any(ch.isdigit() for ch in value) or len(value) >= 8 or _ID_KEY.search(key or ""):
            return value
    return None


# ---------- HAR ----------


def har_response_json(entry: dict):
    """The parsed JSON body of a HAR entry's response, or None."""
    content = (entry.get("response") or {}).get("content") or {}
    text = content.get("text")
    if not isinstance(text, str) or not text.strip():
        return None
    if content.get("encoding") == "base64":
        try:
            text = base64.b64decode(text).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return None
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


def _singular(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def _identifier(text: str) -> str:
    name = re.sub(r"[^A-Za-z0-9_]+", "_", text).strip("_") or "value"
    if name[0].isdigit():
        name = f"v_{name}"
    return name[:MAX_VAR]


def var_name(producer_path: str, source: str, source_path: str) -> str:
    """A readable variable name: ``token``, ``order_id``, ``csrf_token``."""
    if source == "header":
        name = source_path.lower()
        for prefix in ("x-", "x_"):
            if name.startswith(prefix):
                name = name[len(prefix) :]
        return _identifier(name)
    key = re.split(r"[.\[]", source_path)[-1].rstrip("]") or "value"
    if key.lower() in {"id", "uuid", "key", "code"}:
        segments = [
            s
            for s in producer_path.split("/")
            if s and "${" not in s and not s.isdigit() and not re.fullmatch(r"v\d+|api", s)
        ]
        if segments:
            return _identifier(f"{_singular(segments[-1])}_{key.lower()}")
    return _identifier(key)


class HarCorrelator:
    """Walks HAR entries in order, templating values that came from earlier responses."""

    def __init__(self) -> None:
        self.producers: dict[str, dict] = {}  # value -> {method, path, source, source_path}
        self.sent: set[str] = set()  # values already sent before any response had them
        self.names: dict[tuple, str] = {}  # (method, path, source, source_path) -> var

    def _var(self, producer: dict) -> str:
        key = (producer["method"], producer["path"], producer["source"], producer["source_path"])
        if key not in self.names:
            base = var_name(producer["path"], producer["source"], producer["source_path"])
            taken = set(self.names.values())
            name, n = base, 2
            while name in taken:
                suffix = f"_{n}"
                name, n = f"{base[: MAX_VAR - len(suffix)]}{suffix}", n + 1
            self.names[key] = name
        return self.names[key]

    def _find(self, value: str, skip: tuple | None):
        producer = self.producers.get(value)
        if producer is None or (producer["method"], producer["path"]) == skip:
            return None
        return producer

    def _link(
        self, value, used_in: str, field: str, found: list[dict], skip: tuple | None, consumer_key: str | None = None
    ) -> str | None:
        """Link ``value`` to the earlier response that returned it, or return None.

        A value that is only worth tracking because of its key (a small number like
        ``id: 1``, a short code) must also be sent under a matching key: an id-like body
        field or one with the producer's own name, or a path segment when the producer
        field is a real identifier. ``quantity: 1`` or ``limit: 200`` never match.
        """
        if len(field) > MAX_FIELD:
            return None
        producer = self._find(str(value), skip)
        if producer is None:
            return None
        if not _strong(value):
            producer_key = _last_key(producer["source_path"]) if producer["source"] == "json" else ""
            if used_in == "path":
                if not _IDENTIFIER_KEY.search(producer_key):
                    return None
            elif not (consumer_key and (_ID_KEY.search(consumer_key) or consumer_key == producer_key)):
                return None
        var = self._var(producer)
        found.append(
            {
                "var": var,
                "from_method": producer["method"],
                "from_path": producer["path"],
                "source": producer["source"],
                "source_path": producer["source_path"],
                "used_in": used_in,
                "field": field,
                "_value": value,
            }
        )
        return var

    def template_request(self, method: str, path: str, body, headers: list) -> tuple[str, object, list[dict]]:
        """Replace values that came from earlier responses with ${var}; return what was linked.

        A request never captures its own input: when templating would make this request
        the same endpoint as the one the value came from (paging through /items/{next}),
        that value stays literal.
        """
        new_path, new_body, found = self._template(path, body, headers, None)
        if any((link["from_method"], link["from_path"]) == (method, new_path) for link in found):
            new_path, new_body, found = self._template(path, body, headers, (method, new_path))

        # What this request sent is no longer a fresh response value for later matching.
        for segment in path.split("/"):
            if segment and segment not in self.producers:
                self.sent.add(segment)
        for _path, key, value in _leaves(body) if body is not None else []:
            text = _candidate(key, value)
            if text and text not in self.producers:
                self.sent.add(text)
        return new_path, new_body, found

    def _template(self, path: str, body, headers: list, skip: tuple | None):
        found: list[dict] = []
        segments = path.split("/")
        for index, segment in enumerate(segments):
            var = self._link(segment, "path", "", found, skip) if segment else None
            if var:
                segments[index] = "${" + var + "}"
        new_path = "/".join(segments)

        def walk(value, field):
            if isinstance(value, dict):
                return {key: walk(item, f"{field}.{key}" if field else str(key)) for key, item in value.items()}
            if isinstance(value, list):
                return [walk(item, f"{field}[{i}]") for i, item in enumerate(value)]
            if isinstance(value, (str, int)) and not isinstance(value, bool):
                var = self._link(value, "body", field, found, skip, consumer_key=_last_key(field))
                if var:
                    return "${" + var + "}"
            return value

        new_body = walk(body, "") if body is not None else None

        for header in headers or []:
            if not isinstance(header, dict):
                continue
            name, value = str(header.get("name", "")), header.get("value")
            if (
                not isinstance(value, str)
                or name.lower() in _SKIP_REQUEST_HEADERS
                or name.startswith(":")
                or name.lower().startswith("sec-")
            ):
                continue
            scheme, _, rest = value.partition(" ")
            if len(scheme) > MAX_HEADER_VALUE - MAX_VAR - 4:
                continue
            if self._find(value, skip):
                var = self._link(value, "header", name, found, skip, consumer_key=name)
                if var:
                    found[-1]["header_value"] = "${" + var + "}"
            elif rest and self._find(rest, skip):
                var = self._link(rest, "header", name, found, skip, consumer_key=name)
                if var:
                    found[-1]["header_value"] = f"{scheme} ${{{var}}}"
        return new_path, new_body, found

    def record_response(self, method: str, path: str, entry: dict, payload) -> None:
        """Remember distinctive response values (JSON leaves, token-like headers)."""
        for count, (leaf_path, key, value) in enumerate(_leaves(payload) if payload is not None else []):
            if count >= _MAX_LEAVES:
                break
            text = _candidate(key, value)
            if text and text not in self.sent and len(leaf_path) <= MAX_FIELD:
                self.producers[text] = {"method": method, "path": path, "source": "json", "source_path": leaf_path}
        for header in (entry.get("response") or {}).get("headers") or []:
            if not isinstance(header, dict):
                continue
            name, value = str(header.get("name", "")), header.get("value")
            if (
                isinstance(value, str)
                and any(hint in name.lower() for hint in _RESPONSE_HEADER_HINTS)
                and name.lower() != "set-cookie"
                and 8 <= len(value) <= 4096
                and value not in self.sent
                and len(name) <= MAX_FIELD
            ):
                self.producers[value] = {"method": method, "path": path, "source": "header", "source_path": name}


# ---------- Postman ----------

_PM_SET = re.compile(
    r"(?:pm\.(?:environment|collectionVariables|globals|variables)\.set|postman\.set(?:Environment|Global)Variable)"
    r"\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*,\s*([^;\n]+?)\s*\)\s*;?\s*$",
    re.MULTILINE,
)
_PM_HEADER = re.compile(r"pm\.response\.headers\.get\(\s*[\"']([^\"']+)[\"']\s*\)")
_PM_JSON = re.compile(
    r"^(?:pm\.response\.json\(\)|JSON\.parse\(responseBody\)|[A-Za-z_]\w*)((?:\.[A-Za-z_]\w*|\[\d+\])+)$"
)


def postman_captures(item: dict) -> list[dict]:
    """Response fields a Postman request's test script saves into variables."""
    lines: list[str] = []
    for event in item.get("event") or []:
        if isinstance(event, dict) and event.get("listen") == "test":
            exec_ = (event.get("script") or {}).get("exec")
            lines += exec_ if isinstance(exec_, list) else [exec_] if isinstance(exec_, str) else []
    out = []
    for match in _PM_SET.finditer("\n".join(str(line) for line in lines)):
        var, expr = match.group(1), match.group(2).strip()
        header = _PM_HEADER.search(expr)
        if header:
            out.append({"var": var, "source": "header", "source_path": header.group(1)})
            continue
        json_path = _PM_JSON.match(expr)
        if json_path:
            out.append({"var": var, "source": "json", "source_path": json_path.group(1).lstrip(".")})
    # Only what POST /api/plan accepts: short variable names and field paths.
    return [c for c in out if len(c["var"]) <= MAX_VAR and len(c["source_path"]) <= MAX_FIELD]


def postman_saved_responses(item: dict) -> tuple[list[int], list[str]]:
    statuses: set[int] = set()
    fields: list[str] = []
    for response in item.get("response") or []:
        if not isinstance(response, dict):
            continue
        code = response.get("code")
        if isinstance(code, int) and 100 <= code <= 599:
            statuses.add(code)
        if not fields and isinstance(response.get("body"), str):
            try:
                fields = json_fields(json.loads(response["body"]))
            except json.JSONDecodeError:
                pass
    return sorted(statuses), fields


def keep_correlations(links: list[dict]) -> tuple[list[dict], list[dict]]:
    """The links an endpoint keeps (at most MAX_CORRELATIONS) and the ones it drops.

    Header links come first (they usually carry the login token every request needs),
    then path, then body links, each in the order they were found.
    """
    order = {"header": 0, "path": 1, "body": 2}
    ranked = sorted(links, key=lambda link: order.get(link["used_in"], 3))
    return ranked[:MAX_CORRELATIONS], ranked[MAX_CORRELATIONS:]


__all__ = [
    "MAX_CORRELATIONS",
    "keep_correlations",
    "HarCorrelator",
    "har_response_json",
    "json_fields",
    "openapi_response_evidence",
    "postman_captures",
    "postman_saved_responses",
    "resolve_ref",
    "schema_fields",
    "var_name",
]
