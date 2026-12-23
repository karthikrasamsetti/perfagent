"""The LoadModel — the tool-agnostic contract at the centre of the pipeline.

Every stage reads or writes this. The Planner drafts it; the Generator renders it to
a runnable script. Plain, validated data — no tool-specific details leak in here.

Supports data-file parameterization (${field} from a CSV row), global headers, and
correlation: a step can EXTRACT a value from its response into a variable that later
steps reference as ${var} (e.g. capture a login token, reuse it on protected calls).
"""

from __future__ import annotations

import json
import re
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, Discriminator, Field, Tag, field_validator, model_serializer, model_validator

from perfagent.contracts.response_shape import response_shape
from perfagent.contracts.script_files import MAX_PROTO_FILES, check_proto
from perfagent.contracts.secret_refs import place_problem, refs_in, whole_reference


def _omit_defaults(data, model, defaults: dict) -> dict:
    """Drop optional fields still at their default so older saved plans keep the
    exact serialized form (and fingerprint) they had before the field existed."""
    if isinstance(data, dict):
        for name, default in defaults.items():
            if getattr(model, name) == default:
                data.pop(name, None)
    return data


# Characters k6 cannot read inside a tag filter such as http_req_duration{name:...}.
_TAG_UNSAFE = re.compile(r"[{},]")
# A step tag groups requests for a pass rule ("writes", "search"): a short plain name.
_STEP_TAG = re.compile(r"[A-Za-z][A-Za-z0-9 _-]{0,39}")


def tag_key(tag: str) -> str:
    """The k6 tag a step tag is sent as: 'Write calls' -> 'pa_tag_write_calls'."""
    return "pa_tag_" + re.sub(r"[^a-z0-9]+", "_", tag.lower()).strip("_")


def page_key(name: str) -> str:
    """The k6 tag value a browser page is sent as: 'Product page' -> 'product_page'."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def journey_names(model: LoadModel | None) -> dict[str, tuple[str, dict[str, str]]]:
    """Each browser journey's k6 tag value -> (its name, {step tag value: step name})."""
    if model is None or model.browser is None:
        return {}
    return {
        page_key(journey.name): (journey.name, {page_key(name): name for name in journey.step_names()})
        for journey in model.browser.journeys
    }


def page_names(model: LoadModel | None) -> dict[str, str]:
    """Each browser page's k6 tag value -> its name in the plan."""
    if model is None or model.browser is None:
        return {}
    return {page_key(page.name): page.name for page in model.browser.pages}


class HttpMethod(str, Enum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"


class Extract(BaseModel):
    """Capture a value from a step's response into a variable for later steps.

    var  — the variable name; later steps reference it as ${var}
    source — where to read from: 'json' (a field path in the JSON body)
    path — for json: a dotted field path, e.g. 'token' or 'data.id'
    """

    var: str = Field(..., description="Variable name, usable later as ${var}.")
    source: str = Field(
        default="json",
        description="Where to read from: 'json' (body field), 'header', 'cookie', or 'regex'.",
    )
    path: str = Field(
        ...,
        description="json: dotted path, supports arrays e.g. 'data[0].id'; "
        "header: the header name e.g. 'X-Auth-Token'; "
        "cookie: the cookie name e.g. 'session'; "
        "regex: a pattern with one capture group, e.g. 'token=([A-Za-z0-9]+)'.",
    )

    pick: Literal["value", "random"] = Field(
        default="value",
        description="json only: 'value' saves the field at path; 'random' treats path as a "
        "list (empty path = the whole body) and saves a random item from it.",
    )
    item_field: str = Field(
        default="",
        max_length=200,
        description="With pick='random': the field to save from the chosen item, e.g. 'id'. "
        "Empty saves the whole item.",
    )

    inferred: bool = Field(
        default=False,
        description="True when PerfAgent guessed this capture from names alone, with no sample "
        "response or API description to confirm the field. Review asks to confirm it.",
    )

    @model_serializer(mode="wrap")
    def serialize_extract(self, serialize):
        return _omit_defaults(serialize(self), self, {"pick": "value", "item_field": "", "inferred": False})

    @model_validator(mode="after")
    def check_pick(self) -> Extract:
        if self.pick == "random" and self.source != "json":
            raise ValueError("A random item can only be picked from a JSON list in the response.")
        if self.item_field and self.pick != "random":
            raise ValueError("A field of an item is only used when picking a random item from a list.")
        return self

    @field_validator("var")
    @classmethod
    def var_is_identifier(cls, v: str) -> str:
        if not v.isidentifier():
            raise ValueError(f"extract var must be a simple identifier: {v!r}")
        return v

    @field_validator("source")
    @classmethod
    def known_source(cls, v: str) -> str:
        if v not in {"json", "header", "cookie", "regex"}:
            raise ValueError("source must be 'json', 'header', 'cookie', or 'regex'")
        return v


class Assertion(BaseModel):
    """A check on a step's response — validates content, not just the status code.

    kind:
      status        — the HTTP status code (value = expected code, e.g. 200)
      json_path     — a field in the JSON body (path = dotted field, value = expected)
      body_contains — the response body contains the given text (value = text)
    op: eq | ne | contains | gt | lt | exists (exists checks whether a JSON field is present)
    """

    kind: str = Field(..., description="status | json_path | body_contains | not_contains | response_time | json_shape")
    op: str = Field(default="eq", description="eq | ne | contains | gt | lt | exists")
    path: str = Field(default="", description="For json_path: dotted field, e.g. 'data.id'.")
    value: str = Field(default="", description="Expected value (as text).")

    @field_validator("kind")
    @classmethod
    def known_kind(cls, v: str) -> str:
        if v not in {"status", "json_path", "body_contains", "not_contains", "response_time", "json_shape"}:
            raise ValueError(
                "kind must be status, json_path, body_contains, not_contains, response_time, or json_shape"
            )
        return v

    @field_validator("op")
    @classmethod
    def known_op(cls, v: str) -> str:
        if v not in {"eq", "ne", "contains", "gt", "lt", "exists"}:
            raise ValueError(f"unsupported assertion op {v!r}")
        return v

    @model_validator(mode="after")
    def check_json_shape(self) -> Assertion:
        if self.kind == "json_shape":
            if self.op != "eq" or self.path or len(self.value) > 24_000:
                raise ValueError("Use one bounded JSON response shape with equality.")
            try:
                response_shape(json.loads(self.value))
            except (ValueError, RecursionError) as exc:
                raise ValueError("Invalid or unsupported JSON response shape.") from exc
        return self

    @property
    def label(self) -> str:
        """The k6 check name. Reports match measured results to the plan by this label."""
        op, val, path = self.op, self.value, self.path
        if self.kind == "json_shape":
            return "Matches imported JSON response shape"
        if self.kind == "status":
            return f"status {op} {val}"
        if self.kind == "json_path":
            return f"{path} {op}" if op == "exists" else f"{path} {op} {val}"
        if self.kind == "body_contains":
            return f"body contains {val}"
        if self.kind == "not_contains":
            return f"body does NOT contain {val}"
        return f"response under {val}ms"


class WaitUntil(Assertion):
    """Send a step again until a condition on its response holds (polling).

    The condition uses the same kinds as a check: status, json_path, body_contains or
    not_contains. The step stops at the first response that meets it, or after
    max_attempts; a k6 check records whether the condition was met.
    """

    max_attempts: int = Field(default=10, ge=2, le=100, description="Most requests to send before giving up.")
    interval_seconds: float = Field(default=1.0, ge=0, le=60, description="Pause between attempts, in seconds.")

    @model_validator(mode="after")
    def check_condition(self) -> WaitUntil:
        if self.kind == "response_time":
            raise ValueError("Wait until a status, a JSON field or body text, not a response time.")
        if self.kind == "json_shape":
            raise ValueError("Use a JSON response shape as a check on a request.")
        if self.kind == "json_path" and not self.path.strip():
            raise ValueError("Name the JSON field to wait for, e.g. 'status'.")
        if self.kind == "status" and not self.value.strip().isdigit():
            raise ValueError("Give the status code to wait for, e.g. 200.")
        if self.kind in {"body_contains", "not_contains"} and not self.value:
            raise ValueError("Give the text to wait for in the response body.")
        return self


class ThinkTime(BaseModel):
    min_seconds: float = Field(1.0, ge=0)
    max_seconds: float = Field(3.0, ge=0)

    @model_validator(mode="after")
    def check_order(self) -> ThinkTime:
        if self.max_seconds < self.min_seconds:
            raise ValueError("max_seconds must be >= min_seconds")
        return self


# Most bytes one inline file part may hold (after base64 decoding). Plans are stored as
# JSON and the file is written into the generated script, so it must stay small.
MAX_FILE_PART_BYTES = 256 * 1024


class FilePart(BaseModel):
    """One file sent in a multipart/form-data body (an upload such as a receipt).

    The file's content travels inside the plan: plain text, or base64 for binary files
    such as a small PNG. The generated k6 script sends it with ``http.file``.
    """

    field: str = Field(
        default="file", min_length=1, max_length=100, description="Form field name the server reads the file from."
    )
    filename: str = Field(default="upload.txt", min_length=1, max_length=200)
    content_type: str = Field(default="application/octet-stream", max_length=200)
    content: str = Field(default="", description="The file content: text, or base64 when encoding is 'base64'.")
    encoding: Literal["text", "base64"] = "text"

    @model_serializer(mode="wrap")
    def serialize_file(self, serialize):
        return _omit_defaults(serialize(self), self, {"encoding": "text"})

    @model_validator(mode="after")
    def check_size(self) -> FilePart:
        if self.encoding == "base64":
            import base64
            import binascii

            try:
                size = len(base64.b64decode(self.content, validate=True))
            except (binascii.Error, ValueError) as exc:
                raise ValueError(f"File {self.filename!r} is not valid base64.") from exc
        else:
            size = len(self.content.encode("utf-8"))
        if size > MAX_FILE_PART_BYTES:
            raise ValueError(f"File {self.filename!r} is larger than 256 KB; use a smaller sample file.")
        if any(ch in self.field + self.filename for ch in '"\r\n'):
            raise ValueError("A file field or file name cannot contain quotes or line breaks.")
        return self


class WsMessage(BaseModel):
    """One text message a WebSocket step sends; may contain ${name} placeholders."""

    text: str = Field(..., min_length=1, max_length=16_384)


class WsExpect(BaseModel):
    """The reply a WebSocket step waits for: text it contains, or a JSON field's value."""

    kind: Literal["contains", "json_field"] = "contains"
    path: str = Field(default="", max_length=200, description="JSON field path, e.g. type or data.symbol.")
    value: str = Field(..., min_length=1, max_length=500)

    @model_serializer(mode="wrap")
    def serialize_expect(self, serialize):
        return _omit_defaults(serialize(self), self, {"kind": "contains", "path": ""})

    @model_validator(mode="after")
    def field_path(self) -> WsExpect:
        if self.kind == "json_field" and not re.fullmatch(r"[A-Za-z_$][\w$]*(\.[A-Za-z_$][\w$]*|\.\d+)*", self.path):
            raise ValueError("A JSON field to wait for is a field name such as type or data.symbol.")
        if self.kind == "contains" and self.path:
            raise ValueError("A 'reply contains' check has no JSON field.")
        return self

    @property
    def label(self) -> str:
        return f"reply {self.path} = {self.value}" if self.kind == "json_field" else f"reply contains {self.value}"


class WebSocketStep(BaseModel):
    """A WebSocket session: connect to the step's path, send messages, wait for a reply, hold, close."""

    messages: list[WsMessage] = Field(default_factory=list, max_length=10)
    send_interval_ms: int = Field(default=0, ge=0, le=10_000, description="Pause between messages.")
    expect: WsExpect | None = None
    reply_timeout_seconds: int = Field(default=5, ge=1, le=30)
    hold_seconds: int = Field(
        default=5, ge=0, le=300, description="How long the connection stays open after the reply (or the last send)."
    )

    @model_serializer(mode="wrap")
    def serialize_ws(self, serialize):
        return _omit_defaults(
            serialize(self),
            self,
            {"messages": [], "send_interval_ms": 0, "expect": None, "reply_timeout_seconds": 5, "hold_seconds": 5},
        )


GRPC_STATUSES = (
    "OK",
    "CANCELLED",
    "UNKNOWN",
    "INVALID_ARGUMENT",
    "DEADLINE_EXCEEDED",
    "NOT_FOUND",
    "ALREADY_EXISTS",
    "PERMISSION_DENIED",
    "RESOURCE_EXHAUSTED",
    "FAILED_PRECONDITION",
    "ABORTED",
    "OUT_OF_RANGE",
    "UNIMPLEMENTED",
    "INTERNAL",
    "UNAVAILABLE",
    "DATA_LOSS",
    "UNAUTHENTICATED",
)
_GRPC_METHOD = re.compile(r"/[A-Za-z_][\w.]*/[A-Za-z_]\w*")
_GRPC_META_KEY = re.compile(r"[a-z0-9][a-z0-9_.-]*")


GRPC_STREAMING = ("none", "server", "client", "both")


class GrpcStep(BaseModel):
    """A gRPC call. The method is the step's path (/package.Service/Method). k6 finds the
    method through server reflection, or from `proto` (the service's .proto file) when it is set.
    The call goes to the target's host, on `port` if set.

    streaming: none = one request and one reply; server = one request (`message`), many replies;
    client = many requests (`messages`), one reply; both = many requests and many replies."""

    streaming: Literal[GRPC_STREAMING] = "none"  # type: ignore[valid-type]
    message: dict = Field(default_factory=dict, description="Request message as JSON; may use ${name}.")
    messages: list[dict] = Field(
        default_factory=list, max_length=50, description="Messages a client or two-way stream sends, in order."
    )
    listen_seconds: int | None = Field(
        default=None,
        ge=1,
        le=300,
        description="Server or two-way stream: stop listening after this long and count the call as passed.",
    )
    min_replies: int | None = Field(
        default=None, ge=1, le=10_000, description="Server or two-way stream: replies needed to pass."
    )
    metadata: dict[str, str] = Field(default_factory=dict, description="gRPC metadata (lowercase keys).")
    port: int | None = Field(default=None, ge=1, le=65535, description="gRPC port; empty = the target's port.")
    timeout_seconds: int = Field(default=10, ge=1, le=60)
    expect_status: Literal[GRPC_STATUSES] = "OK"  # type: ignore[valid-type]
    expect: WsExpect | None = Field(default=None, description="A reply field that must have a value.")
    proto: str = Field(
        default="",
        description="The service's .proto file (one file, up to 256 KB), for services without server reflection.",
    )

    @model_serializer(mode="wrap")
    def serialize_grpc(self, serialize):
        return _omit_defaults(
            serialize(self),
            self,
            {
                "streaming": "none",
                "message": {},
                "messages": [],
                "listen_seconds": None,
                "min_replies": None,
                "metadata": {},
                "port": None,
                "timeout_seconds": 10,
                "expect_status": "OK",
                "expect": None,
                "proto": "",
            },
        )

    @model_validator(mode="after")
    def check_grpc(self) -> GrpcStep:
        if len(json.dumps(self.message)) > 65_536 or len(json.dumps(self.messages)) > 65_536:
            raise ValueError("A gRPC message can be at most 64 KB.")
        sends_many = self.streaming in ("client", "both")
        if sends_many and not self.messages:
            raise ValueError("A client or two-way stream needs at least one message to send.")
        if sends_many and self.message:
            raise ValueError("A client or two-way stream sends its list of messages; leave the single message empty.")
        if not sends_many and self.messages:
            raise ValueError("Only a client or two-way stream sends a list of messages; use the single message.")
        if self.streaming in ("none", "client") and (self.listen_seconds or self.min_replies):
            raise ValueError("Listening time and reply counts apply to streams with many replies.")
        for key in self.metadata:
            if not _GRPC_META_KEY.fullmatch(key) or key.startswith("grpc-"):
                raise ValueError(f"gRPC metadata {key!r}: use lowercase names, not starting with grpc- or ':'.")
        if self.expect and self.expect.kind != "json_field":
            raise ValueError("A gRPC reply check compares a reply field with a value.")
        return self


def _check_reply_captures(step, label: str) -> None:
    """A WebSocket or gRPC step saves values from its reply: a JSON field or a text pattern."""
    for capture in step.extract:
        if capture.source not in {"json", "regex"}:
            raise ValueError(
                f"{label} step {step.name!r} saves {capture.var!r} from a {capture.source}: "
                "a reply has no headers or cookies, so save a JSON field or a text pattern."
            )


class Step(BaseModel):
    """A single request within a scenario (one call in a user journey).

    Paths, bodies and header values may contain ${name} placeholders filled from a
    data-file row OR from a variable captured earlier via `extract`.
    """

    name: str = Field(..., description="Human-readable label, e.g. 'view products'.")
    method: HttpMethod = HttpMethod.GET
    path: str = Field(..., description="Path relative to the target base URL.")
    body: dict | None = Field(default=None, description="JSON body for POST/PUT/PATCH.")
    extract: list[Extract] = Field(
        default_factory=list,
        description="Values to capture from this response for later steps.",
    )
    assertions: list[Assertion] = Field(
        default_factory=list,
        description="Checks on the response body/status beyond a 2xx.",
    )
    graphql_query: str = Field(
        default="",
        description="If set, this step is a GraphQL request: the body is sent as "
        "{query, variables}. The method should be POST.",
    )
    headers: dict[str, str] = Field(default_factory=dict)
    query_params: dict[str, str] = Field(default_factory=dict)
    think_time: ThinkTime | None = None
    body_format: Literal["json", "form", "multipart", "raw"] = Field(
        default="json",
        description="How the body is sent: 'json' (application/json), 'form' "
        "(application/x-www-form-urlencoded, for classic login forms), "
        "'multipart' (multipart/form-data: body fields as text parts plus "
        "`files`) or 'raw' (`raw_body` sent as is, e.g. XML, with `content_type`).",
    )
    raw_body: str = Field(
        default="",
        max_length=200_000,
        description="For body_format 'raw': the exact text sent, e.g. an XML document. "
        "May contain ${name} placeholders.",
    )
    content_type: str = Field(
        default="",
        max_length=200,
        description="For body_format 'raw': the Content-Type sent, e.g. 'application/xml'. Defaults to text/plain.",
    )
    files: list[FilePart] = Field(
        default_factory=list,
        max_length=10,
        description="For body_format 'multipart': the files sent with the text fields.",
    )
    run_once: bool = Field(
        default=False,
        description="Run this step once before the test (k6 setup()) instead of every "
        "iteration, and share what it captures with every virtual user. "
        "Only the first steps of a journey can run once, e.g. a login.",
    )
    once_per_user: bool = Field(
        default=False,
        description="Run this step once per virtual user, on its first iteration, and keep "
        "what it captures for that user's later iterations. Each virtual user "
        "signs in with its own data-file row (row number = user number), so "
        "users do not share one account. Only the first steps of a journey.",
    )

    wait_until: WaitUntil | None = Field(
        default=None,
        description="Send this request again until a condition on its response holds, "
        "e.g. an order's status becomes 'completed'.",
    )
    repeat: int = Field(
        default=1, ge=1, le=100, description="Send this request this many times in a row (a simple loop)."
    )
    tags: list[str] = Field(
        default_factory=list,
        max_length=5,
        description="Group names for pass rules that cover several requests, e.g. ['writes'].",
    )
    kind: Literal["http", "websocket", "grpc"] = Field(
        default="http", description="'websocket' for a WebSocket session, 'grpc' for a gRPC call."
    )
    ws: WebSocketStep | None = Field(default=None, description="The WebSocket session, for kind 'websocket'.")
    grpc: GrpcStep | None = Field(default=None, description="The gRPC call, for kind 'grpc'.")

    @field_validator("tags")
    @classmethod
    def plain_tags(cls, value: list[str]) -> list[str]:
        cleaned = []
        for tag in value:
            tag = tag.strip()
            if not _STEP_TAG.fullmatch(tag):
                raise ValueError(
                    "A request tag starts with a letter and uses letters, digits, spaces, '-' or '_' (up to 40)."
                )
            if tag not in cleaned:
                cleaned.append(tag)
        return cleaned

    @model_serializer(mode="wrap")
    def serialize_step(self, serialize):
        return _omit_defaults(
            serialize(self),
            self,
            {
                "body_format": "json",
                "run_once": False,
                "once_per_user": False,
                "query_params": {},
                "headers": {},
                "think_time": None,
                "raw_body": "",
                "content_type": "",
                "files": [],
                "wait_until": None,
                "repeat": 1,
                "tags": [],
                "kind": "http",
                "ws": None,
                "grpc": None,
            },
        )

    @model_validator(mode="after")
    def check_repeat(self) -> Step:
        if self.wait_until is not None and self.repeat > 1:
            raise ValueError(
                f"Step {self.name!r} either repeats a set number of times or waits until a condition holds, not both."
            )
        return self

    @property
    def planned_requests(self) -> int:
        """HTTP requests this step sends per iteration (at least one for a wait-until step)."""
        return self.repeat if self.is_http else 0

    @property
    def is_http(self) -> bool:
        return self.kind == "http"

    @model_validator(mode="after")
    def check_grpc_step(self) -> Step:
        if (self.kind == "grpc") != (self.grpc is not None):
            raise ValueError(f"Step {self.name!r}: a gRPC step needs its call settings, and only it has them.")
        if self.kind != "grpc":
            return self
        if (
            self.method != HttpMethod.GET
            or self.body
            or self.raw_body
            or self.files
            or self.graphql_query
            or self.assertions
            or self.wait_until
            or self.run_once
            or self.once_per_user
            or self.repeat != 1
            or self.query_params
            or self.headers
            or self.body_format != "json"
        ):
            raise ValueError(
                f"gRPC step {self.name!r} only has a method, a message, metadata, a reply check and saved values. "
                "Remove its body, headers, checks, repeats and run-once settings."
            )
        _check_reply_captures(self, "gRPC")
        if not _GRPC_METHOD.fullmatch(self.path):
            raise ValueError(f"gRPC step {self.name!r}: write the method as package.Service/Method.")
        if self.grpc.proto:
            check_proto(self.grpc.proto, self.path, self.name, self.grpc.streaming)
        if _TAG_UNSAFE.search(self.name) or self.name != self.name.strip():
            raise ValueError(
                f"gRPC step {self.name!r}: the name cannot contain commas or curly braces, or start or end with a space."
            )
        return self

    @model_validator(mode="after")
    def check_websocket(self) -> Step:
        if (self.kind == "websocket") != (self.ws is not None):
            raise ValueError(f"Step {self.name!r}: a WebSocket step needs its session settings, and only it has them.")
        if self.kind != "websocket":
            return self
        if (
            self.method != HttpMethod.GET
            or self.body
            or self.raw_body
            or self.files
            or self.graphql_query
            or self.assertions
            or self.wait_until
            or self.run_once
            or self.once_per_user
            or self.repeat != 1
            or self.query_params
            or self.body_format != "json"
        ):
            raise ValueError(
                f"WebSocket step {self.name!r} only has a path, headers, messages, a reply to wait for "
                "and values saved from that reply. Remove its body, checks, repeats and run-once settings."
            )
        if self.extract and not self.ws.expect:
            raise ValueError(
                f"WebSocket step {self.name!r} saves a value from its reply: set the reply to wait for, "
                "so PerfAgent knows which message to read."
            )
        _check_reply_captures(self, "WebSocket")
        if self.path.startswith("//") or _PAGE_PATH_BAD.search(self.path):
            raise ValueError(f"WebSocket step {self.name!r} needs a path on the site, such as /ws/prices.")
        if _TAG_UNSAFE.search(self.name) or self.name != self.name.strip():
            raise ValueError(
                f"WebSocket step {self.name!r}: the name cannot contain commas or curly braces, "
                "or start or end with a space."
            )
        return self

    @model_validator(mode="after")
    def check_body_format(self) -> Step:
        if self.body_format == "form":
            if self.graphql_query:
                raise ValueError("A GraphQL step cannot send a form body.")
            if any(isinstance(value, (dict, list)) for value in (self.body or {}).values()):
                raise ValueError("A form body can only hold simple values, not nested objects or lists.")
        if self.body_format in ("multipart", "raw") and self.graphql_query:
            raise ValueError("A GraphQL step sends JSON; it cannot send a file upload or raw text.")
        if self.body_format == "multipart":
            if any(isinstance(value, (dict, list)) for value in (self.body or {}).values()):
                raise ValueError(
                    "A file upload's text fields can only hold simple values, not nested objects or lists."
                )
        elif self.files:
            raise ValueError("Files can only be sent with a multipart (file upload) body.")
        if self.body_format != "raw" and (self.raw_body or self.content_type):
            raise ValueError("Raw text and its content type are only used with a raw (text or XML) body.")
        if any(ch in self.content_type for ch in "\r\n"):
            raise ValueError("A content type cannot contain line breaks.")
        return self

    @field_validator("path")
    @classmethod
    def path_must_start_with_slash(cls, v: str) -> str:
        if not v.startswith("/"):
            raise ValueError(f"path must start with '/': got {v!r}")
        return v


class Scenario(BaseModel):
    target_request_rate: int | None = Field(default=None, ge=1, le=1_000_000)

    @model_serializer(mode="wrap")
    def serialize_scenario(self, serialize):
        return _omit_defaults(serialize(self), self, {"target_request_rate": None})

    name: str
    weight: float = Field(1.0, gt=0)
    steps: list[Step] = Field(..., min_length=1)
    think_time: ThinkTime = Field(default_factory=ThinkTime)

    @model_validator(mode="after")
    def check_run_once(self) -> Scenario:
        if any(step.run_once and step.once_per_user for step in self.steps):
            raise ValueError(
                f"In journey {self.name!r}, a step runs either once for the whole test or once "
                "per virtual user, not both."
            )
        # Order: run-once-for-the-test steps, then once-per-user steps, then the rest.
        rank = [0 if step.run_once else 1 if step.once_per_user else 2 for step in self.steps]
        if rank != sorted(rank) or rank[-1] != 2:
            raise ValueError(
                f"In journey {self.name!r}, steps that run once must come first (once for the "
                "test, then once per user), and at least one step must still run on every "
                "iteration."
            )
        return self

    @property
    def setup_steps(self) -> list[Step]:
        return [step for step in self.steps if step.run_once]

    @property
    def user_steps(self) -> list[Step]:
        return [step for step in self.steps if step.once_per_user]

    @property
    def iteration_steps(self) -> list[Step]:
        return [step for step in self.steps if not step.run_once and not step.once_per_user]

    @property
    def iteration_requests(self) -> int:
        """HTTP requests one iteration sends (repeated steps count each time)."""
        return sum(step.planned_requests for step in self.iteration_steps)


class LoadProfileType(str, Enum):
    RAMP = "ramp"
    SPIKE = "spike"
    SOAK = "soak"
    STRESS = "stress"


class Stage(BaseModel):
    duration_seconds: int = Field(..., gt=0)
    target_users: int = Field(..., ge=0)


class RateStage(BaseModel):
    duration_seconds: int = Field(gt=0)
    target_rate: int = Field(ge=0, le=1_000_000)


class ExecutorOptions(BaseModel):
    executor: Literal["constant-vus", "ramping-arrival-rate", "shared-iterations", "per-vu-iterations"]
    iterations: int | None = Field(default=None, ge=1, le=1_000_000)
    start_rate: int = Field(default=0, ge=0, le=1_000_000)
    rate_stages: list[RateStage] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def check_options(self):
        fixed = self.executor in {"shared-iterations", "per-vu-iterations"}
        if fixed != (self.iterations is not None):
            raise ValueError("Set an iteration count only for fixed-iteration workloads.")
        if self.executor == "ramping-arrival-rate":
            if not self.rate_stages or not (self.start_rate or any(stage.target_rate for stage in self.rate_stages)):
                raise ValueError("Set arrival-rate stages with at least one positive rate.")
        elif self.start_rate or self.rate_stages:
            raise ValueError("Rate stages are only available for ramping arrival rate.")
        return self


class LoadProfile(BaseModel):
    type: LoadProfileType = LoadProfileType.RAMP
    stages: list[Stage] = Field(..., min_length=1)
    arrival_rate: int | None = Field(
        default=None,
        ge=1,
        le=1_000_000,
        description="Constant arrival numerator. HTTP rate goals use a time unit of one second per request in the journey.",
    )
    target_request_rate: int | None = Field(
        default=None, ge=1, le=1_000_000, description="HTTP requests per second for one ordered k6 journey."
    )
    pre_allocated_vus: int = Field(default=10, ge=1, le=1_000_000)
    graceful_stop_seconds: int = Field(default=30, ge=0, le=3600)
    start_users: int = Field(default=0, ge=0, le=1_000_000)
    executor_options: ExecutorOptions | None = None

    @model_serializer(mode="wrap")
    def serialize_profile(self, serialize):
        data = serialize(self)
        if self.executor_options is None:
            # Preserve the serialized identity of existing frozen workloads.
            data.pop("executor_options", None)
        return data

    @model_validator(mode="after")
    def check_executor(self):
        options = self.executor_options
        if not options:
            return self
        if (
            self.arrival_rate
            or (self.target_request_rate and options.executor != "ramping-arrival-rate")
            or len(self.stages) != 1
            or not self.peak_users
        ):
            raise ValueError("This executor uses one duration and one positive VU allocation.")
        if self.target_request_rate and (
            options.start_rate != 0
            or [s.target_rate for s in options.rate_stages] != [self.target_request_rate, self.target_request_rate, 0]
        ):
            raise ValueError("Staged HTTP traffic must ramp to the target, hold it, then return to zero.")
        if options.executor == "shared-iterations" and options.iterations < self.peak_users:
            raise ValueError("Shared iterations must be at least the number of virtual users.")
        if (
            options.executor == "ramping-arrival-rate"
            and sum(stage.duration_seconds for stage in options.rate_stages) != self.total_seconds
        ):
            raise ValueError("Arrival-rate stages must add up to the test duration.")
        return self

    @property
    def executor(self) -> str:
        if self.executor_options:
            return self.executor_options.executor
        return "constant-arrival-rate" if self.arrival_rate else "ramping-vus"

    @property
    def request_hold(self) -> tuple[int, int] | None:
        if not self.target_request_rate or not self.executor_options:
            return None
        elapsed, rate = 0, self.executor_options.start_rate
        for stage in self.executor_options.rate_stages:
            if rate == stage.target_rate == self.target_request_rate:
                return elapsed, stage.duration_seconds
            elapsed += stage.duration_seconds
            rate = stage.target_rate
        return None

    @property
    def planned_iterations(self) -> int | None:
        options = self.executor_options
        if not options or options.iterations is None:
            return None
        return options.iterations * self.peak_users if options.executor == "per-vu-iterations" else options.iterations

    @property
    def peak_users(self) -> int:
        return max(s.target_users for s in self.stages)

    @property
    def total_seconds(self) -> int:
        return sum(s.duration_seconds for s in self.stages)


GRPC_METRICS = ("grpc_p95_ms", "grpc_p99_ms", "grpc_error_rate")
"""Pass-rule metrics for gRPC calls; the whole test or one gRPC step."""

WS_METRICS = ("ws_connect_p95_ms", "ws_connect_p99_ms", "ws_reply_p95_ms", "ws_session_error_rate")
"""Pass-rule metrics for WebSocket sessions; the whole test or one WebSocket step."""

PAGE_METRICS = ("lcp_p75_ms", "lcp_p95_ms", "fcp_p75_ms", "ttfb_p75_ms", "cls_p75", "page_error_rate")
"""Pass-rule metrics measured in a real browser; each needs a page scope."""

JOURNEY_METRICS = ("journey_p95_ms", "journey_error_rate", "step_p75_ms", "step_p95_ms")
"""Pass-rule metrics of a browser journey; step_* also need one of its steps."""
JOURNEY_VITALS = ("lcp_p75_ms", "lcp_p95_ms", "fcp_p75_ms", "ttfb_p75_ms", "cls_p75")
"""Page speed metrics that can also limit a whole browser journey."""

_PAGE_PATH_BAD = re.compile(r"[\\\s\x00-\x1f\x7f]")
# Selectors reach the script through json.dumps, so quotes are safe; control characters are not.
_SELECTOR_BAD = re.compile(r"[\x00-\x1f\x7f]")
_SELECTOR_ENGINES = re.compile(r"^\s*(xpath=|//|\.\.|text=|internal:|_react=|_vue=)", re.IGNORECASE)


def _tag_name(v: str, what: str) -> str:
    """A page or journey name used in reports and pass rules."""
    v = v.strip()
    if not _STEP_TAG.fullmatch(v):
        raise ValueError(f"A {what} name starts with a letter and uses letters, digits, spaces, - or _ (40 at most).")
    return v


def _css_selector(v: str, what: str = "The element") -> str:
    v = v.strip()
    if _SELECTOR_BAD.search(v):
        raise ValueError(f"{what} must be a CSS selector on one line.")
    if _SELECTOR_ENGINES.match(v):
        raise ValueError(f"{what} must be a CSS selector, such as #email or button[type=submit]; XPath is not used.")
    return v


class BrowserPage(BaseModel):
    """A page on the target that a browser opens and times (largest paint, first paint,
    first byte, layout shift). The path is joined to the target address at run time."""

    name: str = Field(..., description="Short page name, also used in reports and pass rules.")
    path: str = Field(..., max_length=500, description="Path on the target, for example /shop.")
    wait_for: str = Field(default="", max_length=200, description="Optional CSS selector to wait for.")

    @model_serializer(mode="wrap")
    def serialize_page(self, serialize):
        return _omit_defaults(serialize(self), self, {"wait_for": ""})

    @field_validator("name")
    @classmethod
    def page_name(cls, v: str) -> str:
        return _tag_name(v, "page")

    @field_validator("path")
    @classmethod
    def page_path(cls, v: str) -> str:
        v = v.strip()
        if not v.startswith("/") or v.startswith("//") or _PAGE_PATH_BAD.search(v):
            raise ValueError("A page path starts with / and has no spaces or backslashes, for example /shop.")
        return v

    @field_validator("wait_for")
    @classmethod
    def page_selector(cls, v: str) -> str:
        return _css_selector(v, "The element to wait for")


STEP_KINDS = ("goto", "click", "fill", "press", "wait_for", "expect_text")
PRESS_KEYS = ("Enter", "Tab", "Escape", "ArrowDown", "ArrowUp")
_FILL_COLUMN = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]{0,63})\}$")
_FILL_ENV = re.compile(r"^\$\{env:(PERF_FILL_[A-Z0-9_]{1,40})\}$")
# A one-time code (F6): ${totp:PERF_FILL_SEED} or ${totp:column}, made from a base32 seed when used.
_FILL_TOTP = re.compile(r"^\$\{totp:(PERF_FILL_[A-Z0-9_]{1,40}|[A-Za-z_][A-Za-z0-9_]{0,63})\}$")
_SECRET_WORDS = re.compile(r"password|passwd|passcode|secret|token|\bpwd\b|\bpin\b|\botp\b", re.IGNORECASE)


def fill_source(value: str) -> tuple[str, str]:
    """('column', name), ('env', name), ('totp', seed name) or ('text', value) for a fill step's value.
    ${secret:NAME} is the same value as ${env:PERF_FILL_NAME} (F8), so it is ('env', 'PERF_FILL_NAME')."""
    if found := _FILL_TOTP.match(value):
        return "totp", found.group(1)
    if found := _FILL_COLUMN.match(value):
        return "column", found.group(1)
    if found := _FILL_ENV.match(value):
        return "env", found.group(1)
    if name := whole_reference(value):
        return "env", name
    return "text", value


class BrowserStep(BaseModel):
    """One action in a browser journey. Only the fields its kind needs may be set."""

    kind: str = Field(..., description="goto, click, fill, press, wait_for or expect_text.")
    name: str = Field(default="", max_length=40, description="Shown in reports; defaults to 'Step n'.")
    path: str = Field(default="", max_length=500, description="goto: a path on the target, such as /shop.")
    selector: str = Field(default="", max_length=200, description="CSS selector of the element to act on.")
    value: str = Field(
        default="",
        max_length=500,
        description="fill: plain text, ${column} from the data file, or ${env:PERF_FILL_NAME}.",
    )
    key: str = Field(default="", description="press: Enter, Tab, Escape, ArrowDown or ArrowUp.")
    text: str = Field(default="", max_length=200, description="expect_text: text the element must contain.")
    navigates: bool = Field(default=False, description="click: wait for the next page to load.")

    @model_serializer(mode="wrap")
    def serialize_step(self, serialize):
        return _omit_defaults(
            serialize(self),
            self,
            {"name": "", "path": "", "selector": "", "value": "", "key": "", "text": "", "navigates": False},
        )

    @field_validator("name")
    @classmethod
    def step_name(cls, v: str) -> str:
        v = v.strip()
        if v and not _STEP_TAG.fullmatch(v):
            raise ValueError("A step name starts with a letter and uses letters, digits, spaces, - or _ (40 at most).")
        return v

    @field_validator("selector")
    @classmethod
    def step_selector(cls, v: str) -> str:
        return _css_selector(v)

    @field_validator("value", "text")
    @classmethod
    def one_line(cls, v: str) -> str:
        if re.search(r"[\r\n\x00]", v):
            raise ValueError("Typed text and expected text must be on one line.")
        return v

    @model_validator(mode="after")
    def fields_for_kind(self) -> BrowserStep:
        if self.kind not in STEP_KINDS:
            raise ValueError(f"A browser step is one of: {', '.join(STEP_KINDS)}.")
        needs = {
            "goto": {"path"},
            "click": {"selector"},
            "fill": {"selector", "value"},
            "press": {"selector", "key"},
            "wait_for": {"selector"},
            "expect_text": {"selector", "text"},
        }[self.kind]
        given = {name for name in ("path", "selector", "value", "key", "text") if getattr(self, name)}
        if missing := needs - given:
            raise ValueError(f"A {self.kind} step needs: {', '.join(sorted(missing))}.")
        if extra := given - needs:
            raise ValueError(f"A {self.kind} step does not use: {', '.join(sorted(extra))}.")
        if self.navigates and self.kind != "click":
            raise ValueError("Only a click can wait for the next page.")
        if self.kind == "goto":
            self.path = BrowserPage.page_path(self.path)
        if self.kind == "press" and self.key not in PRESS_KEYS:
            raise ValueError(f"A press step uses one of: {', '.join(PRESS_KEYS)}.")
        if self.kind == "fill":
            source, _ = fill_source(self.value)
            if source == "text" and "${" in self.value:
                raise ValueError("Write ${column} for a data file column or ${env:PERF_FILL_NAME} for a secret.")
            if source == "text" and (_SECRET_WORDS.search(self.selector) or _SECRET_WORDS.search(self.name)):
                raise ValueError(
                    "Type a password or code from a data file column or ${env:PERF_FILL_NAME}, "
                    "so it is not stored in the plan."
                )
        return self


class BrowserJourney(BaseModel):
    """Steps a real browser walks through on the target, timed one by one (local runs only)."""

    name: str = Field(..., description="Short journey name, also used in reports and pass rules.")
    steps: list[BrowserStep] = Field(..., min_length=1, max_length=15)
    vus: int = Field(default=1, ge=1, le=2, description="Browsers walking this journey at once.")
    think_seconds: float = Field(default=1, ge=0, le=10, description="Pause between steps, not timed.")

    @model_serializer(mode="wrap")
    def serialize_journey(self, serialize):
        return _omit_defaults(serialize(self), self, {"vus": 1, "think_seconds": 1})

    @field_validator("name")
    @classmethod
    def journey_name(cls, v: str) -> str:
        return _tag_name(v, "journey")

    def step_names(self) -> list[str]:
        return [step.name or f"Step {index}" for index, step in enumerate(self.steps, 1)]

    @model_validator(mode="after")
    def starts_with_goto(self) -> BrowserJourney:
        if self.steps[0].kind != "goto":
            raise ValueError(f"Journey {self.name!r} must start by opening a page (goto).")
        seen: set[str] = set()
        for name in self.step_names():
            if page_key(name) in seen:
                raise ValueError(f"Two steps of journey {self.name!r} are named {name!r} or too alike. Rename one.")
            seen.add(page_key(name))
        return self


MAX_BROWSER_VUS = 10  # each browser takes about 300 MB on the load machine


class BrowserPlan(BaseModel):
    """Pages timed in a real browser while the API load runs (k6 browser, local runs only)."""

    pages: list[BrowserPage] = Field(default_factory=list, max_length=5)
    journeys: list[BrowserJourney] = Field(default_factory=list, max_length=3)
    vus_per_page: int = Field(default=1, ge=1, le=2)
    think_seconds: float = Field(default=3, ge=0, le=60)
    timeout_seconds: int = Field(default=30, ge=5, le=120)

    @model_serializer(mode="wrap")
    def serialize_browser(self, serialize):
        return _omit_defaults(
            serialize(self), self, {"journeys": [], "vus_per_page": 1, "think_seconds": 3, "timeout_seconds": 30}
        )

    @model_validator(mode="after")
    def unique_page_names(self) -> BrowserPlan:
        if not self.pages and not self.journeys:
            raise ValueError("Add a page or a journey to time in the browser, or remove the browser checks.")
        seen: set[str] = set()
        for name in [page.name for page in self.pages] + [journey.name for journey in self.journeys]:
            if tag_key(name) in seen:
                raise ValueError(f"Two pages or journeys are named {name!r} or too alike. Rename one.")
            seen.add(tag_key(name))
        if self.total_vus > MAX_BROWSER_VUS:
            raise ValueError(f"At most {MAX_BROWSER_VUS} browsers can run at once. Use fewer pages or journey users.")
        return self

    @property
    def total_vus(self) -> int:
        return len(self.pages) * self.vus_per_page + sum(journey.vus for journey in self.journeys)


class Threshold(BaseModel):
    """A pass rule. Without `step` or `journey` it applies to the whole test.

    metric: p50_ms | p90_ms | p95_ms | p99_ms | median_ms | avg_ms | max_ms | error_rate
            | checks_rate (share of response checks that passed, 0..1)
    step:    limit the rule to one request (by step name)
    journey: limit the rule to one journey (latency rules use the journey's own
             duration, excluding think time)
    tag:     limit the rule to every request with this tag
    page:    a browser page; page metrics (PAGE_METRICS) need it and allow nothing else
    abort_on_fail: stop the test early once this rule is clearly broken
    """

    metric: str = Field(..., description="e.g. 'p95_ms', 'error_rate', 'checks_rate'.")
    op: str = Field(..., description="Comparison operator: '<', '<=', '>', '>='.")
    value: float
    step: str = Field(default="", max_length=200, description="Apply the rule to one request only (its step name).")
    journey: str = Field(default="", max_length=200, description="Apply the rule to one journey only (its name).")
    tag: str = Field(default="", max_length=40, description="Apply the rule to every request with this tag.")
    page: str = Field(default="", max_length=40, description="Apply the rule to one browser page (page metrics).")
    browser_journey: str = Field(default="", max_length=40, description="Apply the rule to one browser journey.")
    browser_step: str = Field(default="", max_length=40, description="With browser_journey: one of its steps.")
    abort_on_fail: bool = Field(default=False, description="Stop the test early when this rule fails.")

    @model_serializer(mode="wrap")
    def serialize_threshold(self, serialize):
        return _omit_defaults(
            serialize(self),
            self,
            {
                "step": "",
                "journey": "",
                "tag": "",
                "page": "",
                "browser_journey": "",
                "browser_step": "",
                "abort_on_fail": False,
            },
        )

    @field_validator("op")
    @classmethod
    def known_op(cls, v: str) -> str:
        if v not in {"<", "<=", ">", ">="}:
            raise ValueError(f"unsupported operator {v!r}")
        return v

    @model_validator(mode="after")
    def check_scope(self) -> Threshold:
        if sum(bool(scope) for scope in (self.step, self.journey, self.tag, self.page, self.browser_journey)) > 1:
            raise ValueError("A pass rule can target one request, one journey, one tag or one page, not more.")
        if self.browser_step and not self.browser_journey:
            raise ValueError("A browser step rule also names its journey.")
        if self.browser_journey:
            if self.metric not in JOURNEY_METRICS + JOURNEY_VITALS:
                raise ValueError("A browser journey rule limits journey or step time, failed journeys, or page speed.")
            if self.metric.startswith("step_") != bool(self.browser_step):
                raise ValueError("Step time rules need a step of the journey, and only they can name a step.")
            if self.metric == "journey_error_rate" and not 0 <= self.value <= 1:
                raise ValueError("A failed-journey limit must be between 0 and 1 (for example 0.05).")
            return self
        if self.metric in JOURNEY_METRICS:
            raise ValueError("Journey and step time rules need a browser journey.")
        if (self.metric in PAGE_METRICS) != bool(self.page):
            raise ValueError(
                "Page speed rules (LCP, FCP, TTFB, CLS, page errors) need a page, and a page rule can use only those."
            )
        if self.metric in WS_METRICS and (self.journey or self.tag):
            raise ValueError("A WebSocket rule covers the whole test or one WebSocket step.")
        if self.metric in GRPC_METRICS and (self.journey or self.tag):
            raise ValueError("A gRPC rule covers the whole test or one gRPC step.")
        if self.metric in ("page_error_rate", "ws_session_error_rate", "grpc_error_rate") and not 0 <= self.value <= 1:
            raise ValueError("A page error-rate limit must be between 0 and 1 (for example 0.05).")
        if self.tag:
            if not _STEP_TAG.fullmatch(self.tag):
                raise ValueError("A pass rule's tag must be a request tag name.")
            if self.metric == "checks_rate":
                raise ValueError("A tag pass rule can limit latency or the error rate, not the check pass rate.")
        for label, name in (("request", self.step), ("journey", self.journey)):
            if name and (_TAG_UNSAFE.search(name) or name != name.strip()):
                raise ValueError(
                    f"A {label} name used in a pass rule cannot contain commas or curly braces, "
                    "or start or end with a space. Rename it first."
                )
        if self.metric == "checks_rate" and not 0 <= self.value <= 1:
            raise ValueError("A check pass-rate limit must be between 0 and 1 (for example 0.99).")
        return self


ROW_MODES = ("random", "sequential", "unique")
DATA_FORMATS = ("csv", "tsv", "json", "jsonl", "txt")


class DataFile(BaseModel):
    data_file_id: str | None = None
    filename: str = Field(..., description="e.g. 'users.csv'.")
    fields: list[str] = Field(..., min_length=1)
    row_count: int = Field(default=0, ge=0)
    source_format: str = Field(default="csv")
    row_mode: str = Field(
        default="random",
        description="How rows are handed to requests: 'random' (any row, repeats "
        "possible), 'sequential' (in file order, starting again at the "
        "top) or 'unique' (each row once; the test stops when rows run out).",
    )
    generator: dict | None = Field(
        default=None,
        description="Rows made at the start of each run from a spec instead of an uploaded file (F5): "
        "rows, seed, start and up to 12 columns of kind pattern, pick, number, text or env. "
        "See perfagent/data/generate.py.",
    )

    @field_validator("filename")
    @classmethod
    def plain_filename(cls, v: str) -> str:
        # The script opens this name next to itself, so a path such as
        # "../../.aws/credentials" would read any file on the machine.
        from perfagent.data.filenames import safe_runner_data_filename

        return safe_runner_data_filename(v)

    @field_validator("source_format")
    @classmethod
    def known_source_format(cls, v: str) -> str:
        if v not in DATA_FORMATS:
            raise ValueError(f"source_format must be one of {', '.join(DATA_FORMATS)}")
        return v

    @field_validator("row_mode")
    @classmethod
    def known_row_mode(cls, v: str) -> str:
        if v not in ROW_MODES:
            raise ValueError(f"row_mode must be one of {', '.join(ROW_MODES)}")
        return v

    @field_validator("generator")
    @classmethod
    def usable_generator(cls, v: dict | None) -> dict | None:
        if v is None:
            return None
        from perfagent.data.generate import check_spec

        problems = check_spec(v)
        if problems:
            raise ValueError("Generated rows: " + " ".join(problems))
        return v

    @model_validator(mode="after")
    def generated_shape(self):
        # Generated rows decide the columns and the count; the file is always CSV.
        if self.generator is not None:
            if not self.filename.lower().endswith(".csv"):
                raise ValueError("Generated rows are saved as CSV: use a name ending in .csv.")
            self.fields = [column["name"] for column in self.generator["columns"]]
            self.row_count = self.generator["rows"]
            self.source_format = "csv"
        return self

    @model_serializer(mode="wrap")
    def _omit_new_defaults(self, serialize):
        return _omit_defaults(serialize(self), self, {"generator": None})


TestIntent = Literal["release", "peak", "breaking_point", "spike", "endurance", "rate_limit", "smoke"]
"""The question a test answers. Reports frame their answer around it.

release         Does the release meet its requirements at expected traffic?
peak            Will a planned peak or seasonal event be handled?
breaking_point  What is the highest load that still meets the requirements?
spike           Does the system survive and recover from a sudden burst?
endurance       Does performance hold steady over a long run?
rate_limit      Does throttling start where expected, without other failures?
smoke           Does the journey work at all before a bigger test?
"""


class SuccessCriterion(BaseModel):
    """A business statement from Describe and the executable evidence that proves it.

    links are stable references: ``check:<step>:<check label>``,
    ``threshold:<metric>:<test|step|journey>:<name>`` or ``traffic``.
    """

    text: str = Field(..., min_length=1, max_length=300)
    links: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("text")
    @classmethod
    def strip_text(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("A success criterion cannot be empty.")
        return v


class ClientCredentialsAuth(BaseModel):
    """Sign in with OAuth2 client credentials, and get a new token before the old one expires.

    Each virtual user asks token_url for a token (grant_type=client_credentials), keeps it in
    the variable `var` (use it as ${token}), and asks again `refresh_before_seconds` before it
    expires (from the response's expires_in). With add_header, every request sends
    'Authorization: Bearer <token>'. client_secret is a secret: it is masked in Review, in run
    logs and in exports (an exported script reads it from PERF_OAUTH_CLIENT_SECRET).
    """

    kind: Literal["client_credentials"] = "client_credentials"
    token_url: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Token endpoint: a path on the target (/oauth/token) or a full URL.",
    )
    client_id: str = Field(..., min_length=1, max_length=500)
    client_secret: str = Field(..., min_length=1, max_length=2000)
    scope: str = Field(default="", max_length=1000)
    send_credentials: Literal["body", "basic"] = Field(
        default="body",
        description="'body' sends client_id and client_secret as form fields; 'basic' sends "
        "them in an HTTP Basic Authorization header.",
    )
    token_field: str = Field(default="access_token", min_length=1, max_length=200)
    expires_field: str = Field(default="expires_in", max_length=200)
    default_lifetime_seconds: int = Field(
        default=300, ge=1, le=86_400, description="Token lifetime to assume when the response does not say."
    )
    refresh_before_seconds: int = Field(default=30, ge=0, le=3600)
    var: str = Field(default="token", description="Saved-value name, usable as ${token}.")
    add_header: bool = Field(default=True, description="Send 'Authorization: Bearer <token>' with every request.")

    @field_validator("var")
    @classmethod
    def var_is_identifier(cls, v: str) -> str:
        if not v.isidentifier():
            raise ValueError(f"The token name must be a simple name such as token: {v!r}")
        return v

    @field_validator("token_url")
    @classmethod
    def token_url_shape(cls, v: str) -> str:
        v = v.strip()
        if not (v.startswith("/") or v.startswith("http://") or v.startswith("https://")):
            raise ValueError("The token URL must be a path starting with / or a full http(s) URL.")
        return v


def value_env_names(value: str) -> set[str]:
    """PERF_FILL_* names a value reads: ${env:NAME} or a ${totp:NAME} seed."""
    source, name = fill_source(value)
    return {name} if source == "env" or (source == "totp" and name.startswith("PERF_FILL_")) else set()


def value_column(value: str) -> str | None:
    """The data column a value reads: ${column} or a ${totp:column} seed."""
    source, name = fill_source(value)
    return name if source == "column" or (source == "totp" and not name.startswith("PERF_FILL_")) else None


def _path_or_url(v: str, label: str) -> str:
    v = v.strip()
    if not (v.startswith("/") or v.startswith("http://") or v.startswith("https://")):
        raise ValueError(f"{label} must be a path starting with / or a full http(s) URL.")
    return v


class SignInMfa(BaseModel):
    """The second step of an MFA sign-in: send the ticket from the first reply with a TOTP code."""

    url: str = Field(..., min_length=1, max_length=2000, examples=["/auth/mfa"])
    ticket_field: str = Field(
        default="mfa_token", min_length=1, max_length=200, description="Reply field with the ticket."
    )
    send_ticket_as: str = Field(default="mfa_token", min_length=1, max_length=100)
    code_field: str = Field(default="code", min_length=1, max_length=100)
    seed: str = Field(
        ...,
        max_length=110,
        description="The base32 TOTP seed: ${env:PERF_FILL_NAME} or ${column}.",
        examples=["${env:PERF_FILL_TOTP_SEED}"],
    )

    @field_validator("url")
    @classmethod
    def url_shape(cls, v: str) -> str:
        return _path_or_url(v, "The MFA URL")

    @field_validator("seed")
    @classmethod
    def seed_hidden(cls, v: str) -> str:
        if fill_source(v)[0] not in ("env", "column"):
            raise ValueError("Read the TOTP seed from ${env:PERF_FILL_NAME} or a data column, never as plain text.")
        return v


class SignInAuth(BaseModel):
    """Sign test accounts in (F6): the app's own sign-in request or an OIDC password grant,
    with an optional TOTP step, and reuse the session so the identity provider is not hammered.

    session: per_user signs each virtual user in once and keeps its token, refreshing it before it
    expires; pool signs pool_size accounts in before the test and shares them out; shared signs one
    account in for everyone. Sign-ins are spaced to rate_per_second on each machine."""

    kind: Literal["sign_in"] = "sign_in"
    url: str = Field(..., min_length=1, max_length=2000, examples=["/auth/login"])
    body_format: Literal["json", "form"] = "json"
    fields: dict[str, str] = Field(
        ..., min_length=1, max_length=12, description="Body fields: text, ${column} or ${env:PERF_FILL_NAME}."
    )
    token_field: str = Field(default="access_token", min_length=1, max_length=200)
    expires_field: str = Field(default="expires_in", max_length=200)
    default_lifetime_seconds: int = Field(default=300, ge=1, le=86_400)
    refresh_before_seconds: int = Field(default=30, ge=0, le=3600)
    refresh_url: str = Field(default="", max_length=2000, description="Swap a refresh token here before expiry.")
    refresh_token_field: str = Field(default="refresh_token", max_length=200)
    mfa: SignInMfa | None = None
    session: Literal["per_user", "pool", "shared"] = "per_user"
    pool_size: int = Field(default=10, ge=1, le=500)
    rate_per_second: float = Field(default=5, gt=0, le=50)
    var: str = Field(default="token", description="Saved-value name, usable as ${token}.")
    add_header: bool = Field(default=True, description="Send 'Authorization: Bearer <token>' with every request.")

    @field_validator("var")
    @classmethod
    def var_is_identifier(cls, v: str) -> str:
        if not v.isidentifier():
            raise ValueError(f"The token name must be a simple name such as token: {v!r}")
        return v

    @field_validator("url")
    @classmethod
    def url_shape(cls, v: str) -> str:
        return _path_or_url(v, "The sign-in URL")

    @field_validator("refresh_url")
    @classmethod
    def refresh_shape(cls, v: str) -> str:
        return _path_or_url(v, "The refresh URL") if v.strip() else ""

    @field_validator("fields")
    @classmethod
    def secrets_hidden(cls, v: dict[str, str]) -> dict[str, str]:
        for name, value in v.items():
            if not name or len(name) > 100:
                raise ValueError("Sign-in field names are 1 to 100 characters.")
            if len(value) > 500:
                raise ValueError(f"The sign-in field {name!r} is longer than 500 characters.")
            if _SECRET_WORDS.search(name) and fill_source(value)[0] == "text":
                raise ValueError(
                    f"Read {name!r} from a data column or ${{env:PERF_FILL_NAME}} so it never sits in the plan."
                )
        return v

    def env_names(self) -> set[str]:
        names = {n for value in self.fields.values() for n in value_env_names(value)}
        return names | (value_env_names(self.mfa.seed) if self.mfa else set())

    def columns(self) -> set[str]:
        values = [*self.fields.values(), *([self.mfa.seed] if self.mfa else [])]
        return {column for value in values if (column := value_column(value))}


_ORIGIN = re.compile(r"^https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?$")
_STORAGE_KEY = re.compile(r"^[A-Za-z0-9_.:@-]{1,200}$")
MAX_CAPTURE_POOL = 500


class BrowserCaptureAuth(BaseModel):
    """Sign test accounts in through a real browser before the test (F6), for single sign-on
    pages (authorization code with PKCE, MFA, SAML) that no plain request can walk.

    PerfAgent walks `steps` in headless Chrome once per account (pool_size accounts, spaced to
    rate_per_second), reads the token the site keeps in local or session storage, or a cookie,
    and the load test sends it. The browser may visit the target and `idp_origins` only. The
    captured sessions stay in the run folder and are deleted when the run ends."""

    kind: Literal["browser_capture"] = "browser_capture"
    steps: list[BrowserStep] = Field(..., min_length=1, max_length=15)
    idp_origins: list[str] = Field(
        default_factory=list,
        max_length=5,
        description="Sign-in sites the browser may visit, like https://login.example.com",
    )
    store: Literal["local_storage", "session_storage", "cookie"] = "local_storage"
    key: str = Field(..., description="The storage key or cookie name that holds the session.")
    token_field: str = Field(default="", max_length=200, description="When the stored value is JSON: the field.")
    send_as: Literal["bearer", "cookie"] = "bearer"
    session: Literal["pool", "shared"] = "pool"
    pool_size: int = Field(default=10, ge=1, le=MAX_CAPTURE_POOL)
    rate_per_second: float = Field(default=1, gt=0, le=10)
    lifetime_seconds: int = Field(default=3600, ge=60, le=86_400, description="How long a captured session works.")
    var: str = Field(default="token", description="Saved-value name, usable as ${token}.")
    add_header: bool = Field(default=True, description="Send the session with every request.")

    @field_validator("var")
    @classmethod
    def var_is_identifier(cls, v: str) -> str:
        if not v.isidentifier():
            raise ValueError(f"The token name must be a simple name such as token: {v!r}")
        return v

    @field_validator("key")
    @classmethod
    def key_shape(cls, v: str) -> str:
        v = v.strip()
        if not _STORAGE_KEY.match(v):
            raise ValueError("The storage key or cookie name: letters, digits and _ . : @ - only.")
        return v

    @field_validator("idp_origins")
    @classmethod
    def origins_shape(cls, v: list[str]) -> list[str]:
        out = []
        for origin in v:
            origin = origin.strip().rstrip("/").lower()
            if not _ORIGIN.match(origin):
                raise ValueError(f"A sign-in site is an origin like https://login.example.com: {origin!r}")
            out.append(origin)
        return out

    @model_validator(mode="after")
    def starts_with_goto(self) -> BrowserCaptureAuth:
        if self.steps[0].kind != "goto":
            raise ValueError("The browser sign-in must start by opening a page (goto).")
        return self

    def env_names(self) -> set[str]:
        return {n for step in self.steps if step.kind == "fill" for n in value_env_names(step.value)}

    def columns(self) -> set[str]:
        return {column for step in self.steps if step.kind == "fill" and (column := value_column(step.value))}


def _auth_kind(value) -> str:
    kind = value.get("kind") if isinstance(value, dict) else getattr(value, "kind", None)
    return kind or "client_credentials"  # plans saved before F6 have no kind


AuthSettings = Annotated[
    Annotated[ClientCredentialsAuth, Tag("client_credentials")]
    | Annotated[SignInAuth, Tag("sign_in")]
    | Annotated[BrowserCaptureAuth, Tag("browser_capture")],
    Discriminator(_auth_kind),
]


_HEADER_NAME = re.compile(r"^[A-Za-z0-9!#$%&'*+.^_`|~-]{1,64}$")


class BypassHeader(BaseModel):
    """A header the client gave so their bot protection lets the load through (F6).
    Only the name of the hidden value is kept; the value is read where the test runs."""

    name: str = Field(..., max_length=64, examples=["X-Load-Test"])
    env: str = Field(..., max_length=50, examples=["PERF_FILL_BOT_BYPASS"])

    @field_validator("name")
    @classmethod
    def header_name(cls, v: str) -> str:
        v = v.strip()
        if not _HEADER_NAME.match(v):
            raise ValueError("A header name: letters, digits and - only.")
        if v.lower() in ("host", "authorization", "cookie", "content-type", "content-length"):
            raise ValueError(f"{v} cannot be the bypass header.")
        return v

    @field_validator("env")
    @classmethod
    def env_name(cls, v: str) -> str:
        if not re.fullmatch(r"PERF_FILL_[A-Z0-9_]{1,40}", v):
            raise ValueError("A hidden value name like PERF_FILL_BOT_BYPASS, set in .env where the test runs.")
        return v


class AccessSettings(BaseModel):
    """How the test gets past the client's front door (F6)."""

    bypass_header: BypassHeader | None = None


def header_env_names(model) -> set[str]:
    """PERF_FILL_* names that headers and sign-in send: ${env:NAME} header values, the bypass
    header, and the sign-in fields and TOTP seed, plus every secret reference (F8) in headers,
    bodies and the OAuth client secret, either spelling."""
    names = {n for value in (model.headers or {}).values() for n in value_env_names(value)}
    names |= refs_in(model)
    access = getattr(model, "access", None)
    if access and access.bypass_header:
        names.add(access.bypass_header.env)
    auth = getattr(model, "auth", None)
    if isinstance(auth, SignInAuth | BrowserCaptureAuth):
        names |= auth.env_names()
    return names


class LoadModel(BaseModel):
    test_name: str = Field(default="", max_length=120)
    script_filename: str = Field(default="", max_length=120)
    target_base_url: str
    scenarios: list[Scenario] = Field(..., min_length=1)
    load_profile: LoadProfile
    thresholds: list[Threshold] = Field(default_factory=list)
    data_file: DataFile | None = None
    guided_post_bindings: dict[str, dict[str, str]] | None = None
    guided_post_revision: str | None = None
    success_criteria: list[SuccessCriterion] = Field(default_factory=list, max_length=30)
    test_intent: TestIntent | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    auth: AuthSettings | None = Field(
        default=None, description="Optional sign-in helper that fetches and refreshes a token."
    )
    environment: str = Field(default="", description="Environment label (dev/staging/prod).")
    insecure_tls: bool = Field(default=False, description="Skip TLS verification (test hosts only).")
    request_timeout_seconds: int | None = Field(
        default=None,
        ge=1,
        le=600,
        description="How long one request may take before it is counted as failed. Defaults to 60 seconds.",
    )
    browser: BrowserPlan | None = Field(
        default=None, description="Optional pages and journeys timed in a real browser while the load runs."
    )
    access: AccessSettings | None = Field(
        default=None, description="Bot protection bypass for the target (F6). Values live in .env, never here."
    )

    @model_serializer(mode="wrap")
    def serialize_model(self, serialize):
        return _omit_defaults(
            serialize(self),
            self,
            {
                "request_timeout_seconds": None,
                "success_criteria": [],
                "test_intent": None,
                "auth": None,
                "guided_post_bindings": None,
                "guided_post_revision": None,
                "browser": None,
                "access": None,
            },
        )

    @property
    def browser_vus(self) -> int:
        """Browser users on top of the API load: pages x users per page, plus journey users."""
        return self.browser.total_vus if self.browser else 0

    @property
    def iteration_time_unit_seconds(self) -> int:
        if self.load_profile.target_request_rate and len(self.scenarios) == 1:
            # Steps that run once in setup() are not part of the per-iteration rate.
            return self.scenarios[0].iteration_requests
        return 1

    @model_validator(mode="after")
    def validate_tag_rules(self):
        tags = {tag for sc in self.scenarios for step in sc.steps for tag in step.tags}
        keys: dict[str, str] = {}
        for tag in tags:
            if keys.setdefault(tag_key(tag), tag) != tag:
                raise ValueError(f"The request tags {keys[tag_key(tag)]!r} and {tag!r} are too alike. Rename one.")
        for rule in self.thresholds:
            if rule.tag and rule.tag not in tags:
                raise ValueError(f"No request has the tag {rule.tag!r} that a pass rule uses. Tag a request first.")
        return self

    @model_validator(mode="after")
    def validate_websocket_steps(self):
        return self._validate_protocol_steps(
            "websocket", WS_METRICS, "WebSocket", "connect time, reply time or failed sessions"
        )

    @model_validator(mode="after")
    def validate_grpc_steps(self):
        protos = {step.grpc.proto for sc in self.scenarios for step in sc.steps if step.grpc and step.grpc.proto}
        if len(protos) > MAX_PROTO_FILES:
            raise ValueError(f"A test can use at most {MAX_PROTO_FILES} different .proto files.")
        listening = {step.name for sc in self.scenarios for step in sc.steps if step.grpc and step.grpc.listen_seconds}
        for rule in self.thresholds:
            if rule.step in listening and rule.metric in ("grpc_p95_ms", "grpc_p99_ms"):
                raise ValueError(
                    f"{rule.step!r} listens to a stream for a set time, so it has no call time to limit. "
                    "Limit its failed calls, or ask for a number of replies."
                )
        return self._validate_protocol_steps("grpc", GRPC_METRICS, "gRPC", "call time or failed calls")

    def _validate_protocol_steps(self, kind: str, metrics: tuple[str, ...], label: str, use: str):
        steps = [step for scenario in self.scenarios for step in scenario.steps if step.kind == kind]
        if not steps:
            for rule in self.thresholds:
                if rule.metric in metrics:
                    raise ValueError(f"{label} rules need a {label} step in the plan.")
            return self
        names = [step.name for step in steps]
        all_names = [step.name for scenario in self.scenarios for step in scenario.steps]
        for name in names:
            if all_names.count(name) > 1:
                raise ValueError(
                    f"Two steps are named {name!r} (one is a {label} step). Rename one; pass rules find steps by name."
                )
        if self.load_profile.target_request_rate or any(sc.target_request_rate for sc in self.scenarios):
            raise ValueError(
                f"A test with {label} steps cannot set an HTTP request-rate target yet. Use users instead."
            )
        for rule in self.thresholds:
            if rule.metric in metrics and rule.step and rule.step not in names:
                raise ValueError(f"The {label} rule's step {rule.step!r} is not a {label} step.")
            if rule.metric not in metrics and rule.step in names:
                raise ValueError(f"{rule.step!r} is a {label} step; use {use} for it.")
        return self

    @model_validator(mode="after")
    def validate_page_rules(self):
        pages = {page.name for page in self.browser.pages} if self.browser else set()
        journeys = {journey.name: journey for journey in self.browser.journeys} if self.browser else {}
        for rule in self.thresholds:
            if rule.page and rule.page not in pages:
                raise ValueError(f"No browser page is named {rule.page!r} that a pass rule uses. Add the page first.")
            if rule.browser_journey:
                journey = journeys.get(rule.browser_journey)
                if journey is None:
                    raise ValueError(f"No browser journey is named {rule.browser_journey!r} that a pass rule uses.")
                if rule.browser_step and rule.browser_step not in journey.step_names():
                    raise ValueError(
                        f"Journey {journey.name!r} has no step {rule.browser_step!r} that a pass rule uses."
                    )
        return self

    @model_validator(mode="after")
    def validate_browser_fills(self):
        columns = set(self.data_file.fields) if self.data_file else set()
        if isinstance(self.auth, SignInAuth | BrowserCaptureAuth):
            missing = sorted(self.auth.columns() - columns)
            if missing:
                raise ValueError(f"Sign-in reads the data column {missing[0]!r}, which the data file does not have.")
        for journey in self.browser.journeys if self.browser else []:
            for name, step in zip(journey.step_names(), journey.steps, strict=True):
                column = value_column(step.value) if step.kind == "fill" else None
                if column is not None and column not in columns:
                    raise ValueError(
                        f"Step {name!r} of journey {journey.name!r} types the data column {column!r}, "
                        "which the data file does not have."
                    )
        return self

    @model_validator(mode="after")
    def validate_journey_rates(self):
        rates = [sc.target_request_rate for sc in self.scenarios]
        if any(rate is not None for rate in rates):
            if None in rates or sum(rates) != self.load_profile.target_request_rate:
                raise ValueError("Set every journey's HTTP requests/s. Their sum must equal the workload target.")
        return self

    @property
    def planned_iteration_rate(self) -> float | None:
        if self.load_profile.arrival_rate and all(sc.target_request_rate for sc in self.scenarios):
            return sum(sc.target_request_rate / sc.iteration_requests for sc in self.scenarios)
        rate = self.load_profile.arrival_rate
        return rate / self.iteration_time_unit_seconds if rate is not None else None

    @model_validator(mode="after")
    def validate_secret_places(self):
        """${secret:NAME} only in header values, bodies, the OAuth client secret and sign-in and
        fill values (F8); the error names the field."""
        if problem := place_problem(self):
            raise ValueError(problem)
        return self

    @field_validator("script_filename")
    @classmethod
    def safe_script_filename(cls, value: str) -> str:
        if value and (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value) or ".." in value):
            raise ValueError("Use a filename without folders, spaces or '..'.")
        return value

    @field_validator("target_base_url")
    @classmethod
    def url_looks_valid(cls, v: str) -> str:
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("target_base_url must start with http:// or https://")
        return v.rstrip("/")

    def normalised_weights(self) -> list[float]:
        total = sum(s.weight for s in self.scenarios)
        return [s.weight / total for s in self.scenarios]
