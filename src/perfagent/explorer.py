"""Explore an API one request at a time and build a working journey from what it learns (G2).

Given the endpoints from an import, a test account and the site's kind, the explorer sends
real requests in a sensible order, reads each reply, fixes what fixed rules can fix
(sign-in first, a missing header, a duplicate value, a missing query parameter, a request
that has to wait for others) and remembers the IDs that come back. It returns a record of
every request with secrets masked, a journey in the plan format, and what did not work.

Safety (docs/archive/finished-plans/g2-agent-exploration.md):
  * reads (GET) are always allowed; a sign-in POST is allowed when an account is given;
  * other writes only when the site is test or staging AND writes were allowed;
  * deletes and paths like reset/purge/logout/admin/shutdown are never sent;
  * at most MAX_REQUESTS requests, short timeouts, no redirects, replies cut at 64 KB.

Deterministic: no AI. G2c adds AI help where these rules stop.
"""

from __future__ import annotations

import json
import random
import re
import time
from dataclasses import dataclass, field
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from perfagent.request_data import resolve

MAX_REQUESTS = 60
MAX_TRIES = 3
MAX_REPLY_BYTES = 64 * 1024
SHOWN_REPLY_CHARS = 2000
NEVER = re.compile(r"(^|/)(reset|purge|wipe|logout|log-out|signout|sign-out|admin|shutdown|delete)(/|$|[-_])", re.I)
SIGN_IN = re.compile(r"(login|log-in|signin|sign-in|token|session|authenticate)", re.I)
OAUTH_TOKEN = re.compile(r"(?:^|/)oauth2?(?:/v[0-9.]+)?/token(?:/|$)", re.I)
REFRESH = re.compile(r"refresh", re.I)
SIGN_UP = re.compile(r"(signup|sign-up|register|registration)", re.I)
TOKEN_FIELDS = ("access_token", "accessToken", "token", "jwt", "id_token", "idToken")
# Where sites usually sign in, tried in order when a request needs sign-in, an account was
# given and none of the tester's requests signs in. A path named in the reply comes first.
SIGN_IN_PATHS = ("/auth/login", "/login", "/api/login", "/api/auth/login", "/signin", "/sessions")
SIGN_IN_HINT = re.compile(r"(/[\w./-]*(?:login|log-in|signin|sign-in|session|authenticate|token)[\w./-]*)", re.I)
SECRET_KEY = re.compile(r"pass(word)?|secret|token|api[-_]?key|authorization|cookie|jwt|session", re.I)
UNIQUE_FIELD = re.compile(r"(^|_)(email|username|user_name|login|phone|mobile|slug|handle)$", re.I)
PARAM = re.compile(r"{([^}]+)}")
HEADER_HINT = re.compile(r"\b(Idempotency-Key|X-Request-Id|X-Correlation-Id|X-Idempotency-Key|X-[A-Za-z0-9-]+)\b")


class ExploreEndpoint(BaseModel):
    method: str
    path: str
    example_body: dict | list | None = None
    description: str = ""
    # The tester's own query parameters and headers are sent as given and kept in the journey.
    query_params: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)


class ExploreRequest(BaseModel):
    target_base_url: str = Field(min_length=8, max_length=500)
    endpoints: list[ExploreEndpoint] = Field(min_length=1, max_length=200)
    account: dict[str, str] = Field(default_factory=dict, description="Test account fields, e.g. email and password.")
    account_columns: list[str] = Field(
        default_factory=list,
        description="Account fields that are columns of the test's data file; the journey uses ${column} for them.",
    )
    site_kind: Literal["test", "staging", "production"] = "test"
    allow_writes: bool = False
    headers: dict[str, str] = Field(default_factory=dict)
    data_file_id: str | None = Field(
        None,
        max_length=64,
        description="Sign in with the first row of this uploaded data file when no account is typed.",
    )


@dataclass
class _Endpoint:
    method: str
    path: str
    body: object
    rank: int
    tries: int = 0
    extra_headers: dict = field(default_factory=dict)
    query: dict = field(default_factory=dict)
    body_tokens: dict = field(default_factory=dict)  # field path -> token used in the journey
    deferred: bool = False
    success_status: int = 200
    discovered: bool = False  # a sign-in PerfAgent found itself, not one the tester gave


def _a(word: str) -> str:
    """'a X-Request-Id', 'an Idempotency-Key'."""
    return ("an " if word[:1].upper() in "AEIOU" else "a ") + word


def _singular(word: str) -> str:
    word = word.lower().replace("-", "_")
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("sses", "xes", "ches", "shes")) or (word.endswith("uses") and not word.endswith("ouses")):
        return word[:-2]  # addresses, boxes, matches, statuses (courses and houses keep their e)
    return word[:-1] if word.endswith("s") and not word.endswith(("ss", "us", "is")) else word


def _segments(path: str) -> list[str]:
    return [part for part in path.strip("/").split("/") if part]


def _id_name(path: str) -> str:
    """POST /carts -> cart_id; /carts/{cart_id}/items -> item_id."""
    plain = [part for part in _segments(path) if not part.startswith("{")]
    return (_singular(plain[-1]) if plain else "item") + "_id"


def _param_name(path: str, param: str) -> str:
    """{cart_id} stays cart_id; a bare {id} after /products becomes product_id."""
    if param != "id":
        return param
    parts = _segments(path)
    index = parts.index("{id}")
    return (_singular(parts[index - 1]) if index else "item") + "_id"


def _rank(method: str, path: str, has_account: bool) -> int:
    params = PARAM.findall(path)
    if method == "POST" and SIGN_IN.search(path) and has_account and not SIGN_UP.search(path):
        return 0
    if method == "GET" and not params:
        return 1
    if method == "POST" and not params:
        return 2
    if method in ("POST", "PUT", "PATCH") and params:
        return 3 + len(params)
    return 6 + len(params)


def mask(value, key: str = ""):
    """Hide passwords, tokens and similar values in anything shown to people or AI."""
    if isinstance(value, dict):
        return {k: mask(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v, key) for v in value]
    if key and SECRET_KEY.search(key) and value not in (None, "", True, False):
        text = str(value)
        return (text.split(" ")[0] + " •••") if text.lower().startswith("bearer ") else "•••"
    return value


def _walk(body, prefix=""):
    if isinstance(body, dict):
        for key, value in body.items():
            yield from _walk(value, f"{prefix}.{key}" if prefix else key)
    elif isinstance(body, list) and body:
        yield from _walk(body[0], f"{prefix}[0]")
    else:
        yield prefix, body


def _set(body, dotted: str, value):
    parts = re.split(r"\.|\[0\]", dotted)
    parts = [p for p in parts if p]
    node = body
    for part in parts[:-1]:
        node = node[0] if isinstance(node, list) else node[part]
        if isinstance(node, list):
            node = node[0]
    if isinstance(node, list):
        node = node[0]
    node[parts[-1]] = value


def _field_errors(reply) -> list[tuple[str, list, str]]:
    """(kind, location, message) from common validation error shapes (FastAPI, {errors: {...}})."""
    out = []
    detail = reply.get("detail") if isinstance(reply, dict) else None
    if isinstance(detail, list):
        for item in detail:
            if isinstance(item, dict):
                loc = [str(p) for p in item.get("loc", [])]
                out.append((loc[0] if loc else "body", loc[1:], str(item.get("msg", ""))))
    errors = reply.get("errors") if isinstance(reply, dict) else None
    if isinstance(errors, dict):
        for name, message in errors.items():
            out.append(("body", [name], str(message)))
    return out


def _message(reply) -> str:
    if isinstance(reply, dict):
        for key in ("detail", "message", "error", "title"):
            if isinstance(reply.get(key), str):
                return reply[key]
    return ""


def _first_id(reply):
    """The id of the first item of a list reply, if any."""
    items = reply if isinstance(reply, list) else None
    if isinstance(reply, dict):
        for key in ("items", "data", "results", "content", "records"):
            if isinstance(reply.get(key), list):
                items = reply[key]
                break
    if items and isinstance(items[0], dict) and "id" in items[0]:
        path = "[0].id" if isinstance(reply, list) else f"{key}[0].id"
        return items[0]["id"], path
    return None, None


class Explorer:
    def __init__(self, req: ExploreRequest, client: httpx.Client | None = None):
        self.req = req
        self.base = req.target_base_url.rstrip("/")
        self.client = client or httpx.Client(timeout=5.0, follow_redirects=False)
        self.captured: dict[str, object] = {}
        self.capture_rules: dict[tuple[str, str], list[dict]] = {}
        self.records: list[dict] = []
        self.not_tried: list[dict] = []
        self.failed: list[dict] = []
        self.worked: list[_Endpoint] = []
        self.sent = 0
        # Fresh values on every exploration: a fixed seed would repeat the same "unique"
        # email and idempotency key next time and the site would reject them as duplicates.
        self.rng = random.SystemRandom()
        self.writes_ok = req.allow_writes and req.site_kind in ("test", "staging")
        self.sign_in_candidates: list[str] | None = None  # built on the first 401 that needs one
        self.next_sign_in: _Endpoint | None = None

    # ---------------------------------------------------------------- planning
    def _queue(self) -> list[_Endpoint]:
        queue = []
        has_account = bool(self.req.account)
        for ep in self.req.endpoints:
            method, path = ep.method.upper(), ep.path
            if method == "DELETE" or NEVER.search(path):
                self.not_tried.append(
                    {
                        "method": method,
                        "path": path,
                        "reason": "Never sent while exploring: it deletes or resets data, or is an admin action.",
                    }
                )
                continue
            if method == "POST" and OAUTH_TOKEN.search(path):
                self.not_tried.append(
                    {
                        "method": method,
                        "path": path,
                        "reason": "Configure this OAuth token request in the Review sign-in helper.",
                    }
                )
                continue
            sign_in = method == "POST" and SIGN_IN.search(path) and has_account and not SIGN_UP.search(path)
            if method in ("POST", "PUT", "PATCH") and not sign_in and not self.writes_ok:
                why = (
                    "Not sent: the site is marked production."
                    if self.req.site_kind == "production"
                    else "Not sent: creating or changing data was not allowed for this exploration."
                )
                self.not_tried.append({"method": method, "path": path, "reason": why})
                continue
            body = json.loads(json.dumps(ep.example_body)) if ep.example_body is not None else None
            endpoint = _Endpoint(method, path, body, _rank(method, path, has_account))
            endpoint.query.update(ep.query_params)
            endpoint.extra_headers.update(ep.headers)
            queue.append(endpoint)
        return sorted(queue, key=lambda e: (e.rank, e.path))

    # ---------------------------------------------------------------- one request
    def _prepare(self, ep: _Endpoint, sign_in: bool) -> tuple[str, dict, object, dict]:
        path = ep.path
        for param in PARAM.findall(ep.path):
            name = _param_name(ep.path, param)
            # {cart_id} and ${cart_id} both name a saved value; never turn ${x} into $${x}.
            path = re.sub(r"(?<!\$)\{" + re.escape(param) + r"\}", "${" + name + "}", path)
        headers = dict(self.req.headers)
        if "token" in self.captured and not sign_in:
            headers["Authorization"] = "Bearer ${token}"
        headers.update(ep.extra_headers)
        body = ep.body
        if isinstance(body, dict):
            for dotted, value in list(_walk(body)):
                leaf = dotted.split(".")[-1].replace("[0]", "")
                if sign_in and leaf in self.req.account:
                    _set(
                        body,
                        dotted,
                        "${" + leaf + "}" if leaf in self.req.account_columns else self.req.account[leaf],
                    )
                    if leaf in self.req.account_columns:
                        ep.body_tokens[dotted] = "${" + leaf + "}"
                elif leaf in self.captured and leaf.endswith(("_id", "token")):
                    _set(body, dotted, "${" + leaf + "}")
                elif SIGN_UP.search(ep.path) and UNIQUE_FIELD.search(leaf) and isinstance(value, str):
                    token = "${randomEmail}" if "email" in leaf.lower() else "${randomString(10)}"
                    _set(body, dotted, token)
        return path, headers, body, dict(ep.query)

    def _send(self, ep: _Endpoint) -> tuple[int | None, object, dict]:
        sign_in = ep.rank == 0
        path, headers, body, query = self._prepare(ep, sign_in)
        values = {**self.req.account, **{k: v for k, v in self.captured.items()}}
        real_path = resolve(path, values, self.rng)
        real_headers = resolve(headers, values, self.rng)
        real_body = resolve(body, values, self.rng) if body is not None else None
        real_query = resolve(query, values, self.rng)
        unresolved = re.findall(r"\$\{([^}]+)\}", json.dumps([real_path, real_headers, real_body]))
        if unresolved:
            return None, f"Needs {', '.join(sorted(set(unresolved)))} from an earlier reply.", {}
        self.sent += 1
        started = time.perf_counter()
        record = {
            "method": ep.method,
            "path": ep.path,
            "url": real_path,
            "request": {
                "headers": mask(real_headers),
                "query": real_query,
                "body": mask(real_body),
            },
        }
        try:
            kwargs = {"headers": real_headers, "params": real_query or None}
            if ep.method in ("POST", "PUT", "PATCH"):
                kwargs["json"] = real_body if real_body is not None else {}
            with self.client.stream(ep.method, self.base + real_path, **kwargs) as response:
                raw = b""
                for chunk in response.iter_bytes():
                    raw += chunk
                    if len(raw) >= MAX_REPLY_BYTES:
                        break
                status = response.status_code
                content_type = response.headers.get("content-type", "")
        except httpx.HTTPError as error:
            record.update(
                status=None,
                ms=round((time.perf_counter() - started) * 1000, 1),
                outcome=f"Could not reach the site ({type(error).__name__}).",
            )
            self.records.append(record)
            return None, record["outcome"], record
        text = raw[:MAX_REPLY_BYTES].decode("utf-8", "replace")
        try:
            reply = json.loads(text) if "json" in content_type else text
        except ValueError:
            reply = text
        shown = self._hide_known_secrets(json.dumps(mask(reply)) if not isinstance(reply, str) else reply)
        record.update(
            status=status,
            ms=round((time.perf_counter() - started) * 1000, 1),
            response={
                "content_type": content_type,
                "body": shown[:SHOWN_REPLY_CHARS] + ("…" if len(shown) > SHOWN_REPLY_CHARS else ""),
            },
        )
        self.records.append(record)
        return status, reply, record

    def _hide_known_secrets(self, text: str) -> str:
        """Hide the account's secret values and captured tokens wherever they appear."""
        known = [v for k, v in self.req.account.items() if SECRET_KEY.search(k)]
        known += [v for k, v in self.captured.items() if SECRET_KEY.search(k)]
        for value in sorted({str(v) for v in known if v and len(str(v)) >= 4}, key=len, reverse=True):
            text = text.replace(value, "•••")
        return text

    # ---------------------------------------------------------------- learning
    def _learn(self, ep: _Endpoint, status: int, reply, record: dict) -> str:
        rules = []
        notes = []
        if isinstance(reply, dict):
            for name in TOKEN_FIELDS:
                if isinstance(reply.get(name), str) and ep.rank == 0:
                    self.captured["token"] = reply[name]
                    rules.append({"var": "token", "source": "json", "path": name})
                    notes.append("kept the sign-in token")
                    break
            if ep.rank == 0 and isinstance(reply.get("refresh_token"), str):
                self.captured["refresh_token"] = reply["refresh_token"]
                rules.append({"var": "refresh_token", "source": "json", "path": "refresh_token"})
            path_ids = {self.captured.get(_param_name(ep.path, p)) for p in PARAM.findall(ep.path)}
            if ep.method == "POST" and ep.rank != 0 and "id" in reply and reply["id"] not in path_ids:
                name = _id_name(ep.path)
                self.captured[name] = reply["id"]
                rules.append({"var": name, "source": "json", "path": "id"})
                notes.append(f"kept its ID as {name}")
        if ep.method == "GET" and not PARAM.findall(ep.path):
            value, json_path = _first_id(reply)
            name = _id_name(ep.path)
            if value is not None and name not in self.captured:
                self.captured[name] = value
                rules.append({"var": name, "source": "json", "path": json_path})
                notes.append(f"kept the first ID as {name}")
        self.capture_rules[(ep.method, ep.path)] = rules
        verb = {"GET": "Read", "PUT": "Updated", "PATCH": "Updated"}.get(ep.method, "Sent")
        if ep.method == "POST":
            verb = "Signed in" if ep.rank == 0 else "Created" if status == 201 else "Accepted"
        return f"{verb} ({status})" + ("; " + ", ".join(notes) if notes else "") + "."

    def _account_body(self) -> dict:
        account = self.req.account
        user = account.get("email") or account.get("username") or account.get("login") or account.get("user") or ""
        key = "email" if "@" in user else "username"
        return {key: user, "password": account.get("password", "")}

    def _can_sign_in(self, message: str) -> bool:
        """True when a sign-in is queued or can be: the tester's own, or one found on the site."""
        if any(ep.rank == 0 for ep in self._queued):
            return True
        if not self.req.account or not self.req.account.get("password"):
            return False
        if self.sign_in_candidates is None:
            found = [m.rstrip(".") for m in SIGN_IN_HINT.findall(message)]
            hinted = [m for m in found if not SIGN_UP.search(m) and not REFRESH.search(m)]
            self.sign_in_candidates = list(dict.fromkeys([*hinted[:1], *SIGN_IN_PATHS]))
        return self._queue_next_sign_in()

    def _queue_next_sign_in(self) -> bool:
        if "token" in self.captured or not self.sign_in_candidates:
            return False
        endpoint = _Endpoint("POST", self.sign_in_candidates.pop(0), self._account_body(), 0, discovered=True)
        self._queued.append(endpoint)
        self.next_sign_in = endpoint
        return True

    def _fix(self, ep: _Endpoint, status: int, reply) -> str | None:
        """Change the request so the next try can work; None when no rule applies."""
        message = _message(reply)
        if status == 401 and "token" not in self.captured:
            if not self._can_sign_in(message):
                return None
            ep.deferred = True
            return "Needs sign-in; trying again after signing in."
        if status == 400:
            hint = HEADER_HINT.search(message)
            if hint and hint.group(1) not in ep.extra_headers:
                ep.extra_headers[hint.group(1)] = "${uuid}"
                return f"The reply asked for {_a(hint.group(1))} header; sending a fresh one each time."
        if status == 409 and re.search(r"exist|duplicate|already|taken|in use", message, re.I):
            changed = []
            if isinstance(ep.body, dict):
                for dotted, value in list(_walk(ep.body)):
                    leaf = dotted.split(".")[-1]
                    if UNIQUE_FIELD.search(leaf) and isinstance(value, str) and not value.startswith("${"):
                        _set(
                            ep.body,
                            dotted,
                            "${randomEmail}" if "email" in leaf.lower() else "${randomString(10)}",
                        )
                        changed.append(leaf)
            if changed:
                return f"The value was already used; generating a new {', '.join(changed)} each time."
        if status == 409 and not ep.deferred:
            ep.deferred = True
            return "Not possible yet (" + (message or "conflict") + "); trying again after the other requests."
        if status in (400, 422):
            for kind, loc, _msg in _field_errors(reply):
                if kind == "query" and loc and loc[0] not in ep.query:
                    ep.query[loc[0]] = "test"
                    return f"The reply asked for a {loc[0]} query parameter; sending a sample value."
                if kind == "header" and loc:
                    name = loc[0].replace("_", "-").title()
                    if name not in ep.extra_headers:
                        ep.extra_headers[name] = "${uuid}"
                        return f"The reply asked for {_a(name)} header; sending a fresh one each time."
        return None

    # ---------------------------------------------------------------- the loop
    def run(self) -> dict:
        queue = self._queue()
        self._queued = list(queue)
        pending = list(queue)
        while pending and self.sent < MAX_REQUESTS:
            ep = pending.pop(0)
            ep.tries += 1
            status, reply, record = self._send(ep)
            if ep.discovered and not (status is not None and 200 <= status < 300):
                # Not this site's sign-in: say so quietly and try the next usual place, if any.
                record["outcome"] = f"Not the sign-in here ({'HTTP ' + str(status) if status else 'no reply'})."
                self._queued.remove(ep)
                if self._queue_next_sign_in():
                    pending.insert(0, self.next_sign_in)
                    self.next_sign_in = None
                continue
            if status is None and not record:
                # Needs a value from a reply that has not come yet: wait for the others once.
                if not ep.deferred and pending:
                    ep.deferred = True
                    pending.append(ep)
                else:
                    self.failed.append({"method": ep.method, "path": ep.path, "reason": reply})
                continue
            if status is None:
                self.failed.append({"method": ep.method, "path": ep.path, "reason": record.get("outcome", reply)})
                continue
            if 200 <= status < 300:
                record["outcome"] = self._learn(ep, status, reply, record)
                ep.success_status = status
                self.worked.append(ep)
                continue
            fix = self._fix(ep, status, reply) if ep.tries < MAX_TRIES else None
            record["outcome"] = fix or self._why(status, reply)
            if self.next_sign_in is not None:
                pending.insert(0, self.next_sign_in)
                self.next_sign_in = None
            if fix:
                if ep.deferred:
                    pending.append(ep)
                else:
                    pending.insert(0, ep)
            else:
                reason = self._why(status, reply)
                if status == 401 and "token" not in self.captured:
                    reason += (
                        " Give a test account with its password, or add the site's sign-in request."
                        if not (self.req.account and self.req.account.get("password"))
                        else " Signing in with the test account did not work: add the site's sign-in request."
                    )
                self.failed.append({"method": ep.method, "path": ep.path, "reason": reason})
        if pending:
            for ep in pending:
                self.not_tried.append(
                    {
                        "method": ep.method,
                        "path": ep.path,
                        "reason": f"Not sent: the exploration stopped at {MAX_REQUESTS} requests.",
                    }
                )
        return {
            "requests_sent": self.sent,
            "records": self.records,
            "journey": self._journey(),
            "captured": sorted(self.captured),
            "worked": len(self.worked),
            "failed": self.failed,
            "not_tried": self.not_tried,
            "site_kind": self.req.site_kind,
            "writes_allowed": self.writes_ok,
        }

    @staticmethod
    def _why(status: int, reply) -> str:
        detail = _message(reply)
        errors = _field_errors(reply)
        if errors:
            detail = "; ".join(f"{'.'.join(loc) or kind}: {msg}" for kind, loc, msg in errors[:4])
        if status == 415:
            detail = detail or "it expects a different kind of body, such as a file upload"
        return f"HTTP {status}" + (f": {detail.rstrip('.')}" if detail else "") + "."

    def _journey(self) -> dict | None:
        """The requests that worked, in the order that worked, as a plan journey."""
        if not self.worked:
            return None
        steps = []
        # A sign-in found partway through still runs first in the test, so every later step has its token.
        for ep in sorted(self.worked, key=lambda e: e.rank != 0):
            if REFRESH.search(ep.path):
                continue  # a refresh token works once, so repeating it would fail
            sign_in = ep.rank == 0
            path, headers, body, query = self._prepare(ep, sign_in)
            if sign_in and isinstance(body, dict):
                for dotted, token in ep.body_tokens.items():
                    _set(body, dotted, token)
            name = "sign in" if sign_in else f"{ep.method} {ep.path}"
            step = {
                "name": name[:80],
                "method": ep.method,
                "path": path,
                "assertions": [{"kind": "status", "value": str(ep.success_status)}],
            }
            if headers:
                step["headers"] = headers
            if body is not None and ep.method in ("POST", "PUT", "PATCH"):
                step["body"] = body
            if query:
                step["query_params"] = {k: str(v) for k, v in query.items()}
            if self.capture_rules.get((ep.method, ep.path)):
                step["extract"] = self.capture_rules[(ep.method, ep.path)]
            if sign_in:
                step["once_per_user"] = True
            steps.append(step)
        # Keep only captures a later step uses (sign-in tokens always count).
        for index, step in enumerate(steps):
            later = json.dumps(steps[index + 1 :])
            kept = [rule for rule in step.get("extract", []) if "${" + rule["var"] + "}" in later]
            if kept:
                step["extract"] = kept
            else:
                step.pop("extract", None)
        if steps[0].get("once_per_user") and len(steps) == 1:
            steps[0].pop("once_per_user")
        return {"name": "Main journey", "steps": steps}


def explore(req: ExploreRequest, client: httpx.Client | None = None) -> dict:
    return Explorer(req, client).run()
