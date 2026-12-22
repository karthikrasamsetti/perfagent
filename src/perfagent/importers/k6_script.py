"""Read an existing k6 script without running it: what it calls, how hard, and its pass rules.

This is light static analysis, not a JavaScript engine. It understands the shapes k6
scripts are usually written in:

  - ``http.get/post/put/patch/del/request(...)`` calls, their URL (string, template
    literal or ``BASE_URL + '/path'``), JSON body and ``tags: { name }``;
  - ``check(res, {...})`` conditions on status, body text, JSON fields and timings;
  - values captured with ``res.json('a.b')`` / ``res.json().a.b`` / response headers;
  - ``sleep(...)`` pauses;
  - ``export const options`` with ``stages``, ``vus``/``duration``, ``scenarios`` and
    ``thresholds``.

Everything it cannot read is listed as a plain-language note instead of guessed, so the
draft plan built from a script is honest about what still needs review.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from urllib.parse import urlsplit

from pydantic import ValidationError

from perfagent.contracts.load_model import (
    Assertion,
    ExecutorOptions,
    Extract,
    HttpMethod,
    LoadModel,
    LoadProfile,
    RateStage,
    Scenario,
    Stage,
    Step,
    ThinkTime,
    Threshold,
)
from perfagent.generator.generators import generator_token

MAX_SCRIPT_CHARS = 400_000


class K6ParseError(ValueError):
    """The script has nothing PerfAgent can turn into a plan."""


# ----------------------------------------------------------------------------- source helpers


def strip_comments(src: str) -> str:
    """Blank out comments (keeping offsets) so they never look like code."""
    out = list(src)
    i, n = 0, len(src)
    quote = None
    while i < n:
        ch = src[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "'\"`":
            quote = ch
        elif ch == "/" and i + 1 < n and src[i + 1] == "/":
            end = src.find("\n", i)
            end = n if end == -1 else end
            for k in range(i, end):
                out[k] = " "
            i = end
            continue
        elif ch == "/" and i + 1 < n and src[i + 1] == "*":
            end = src.find("*/", i + 2)
            end = n if end == -1 else end + 2
            for k in range(i, end):
                if out[k] != "\n":
                    out[k] = " "
            i = end
            continue
        i += 1
    return "".join(out)


_OPEN = {"(": ")", "[": "]", "{": "}"}


def matching(src: str, start: int) -> int:
    """Index of the bracket closing the one at ``start`` (or len(src) if unbalanced)."""
    stack = [_OPEN[src[start]]]
    i, n = start + 1, len(src)
    while i < n and stack:
        ch = src[i]
        if ch in "'\"":
            i = _skip_string(src, i)
            continue
        if ch == "`":
            i = _skip_template(src, i)
            continue
        if ch in _OPEN:
            stack.append(_OPEN[ch])
        elif stack and ch == stack[-1]:
            stack.pop()
            if not stack:
                return i
        i += 1
    return n


def _skip_string(src: str, i: int) -> int:
    quote, i = src[i], i + 1
    while i < len(src):
        if src[i] == "\\":
            i += 2
            continue
        if src[i] == quote or src[i] == "\n":
            return i + 1
        i += 1
    return i


def _skip_template(src: str, i: int) -> int:
    i += 1
    while i < len(src):
        ch = src[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "`":
            return i + 1
        if ch == "$" and i + 1 < len(src) and src[i + 1] == "{":
            i = matching(src, i + 1) + 1
            continue
        i += 1
    return i


def split_args(text: str) -> list[str]:
    """Split a call's argument text on top-level commas."""
    parts, depth, start, i = [], 0, 0, 0
    while i < len(text):
        ch = text[i]
        if ch in "'\"":
            i = _skip_string(text, i)
            continue
        if ch == "`":
            i = _skip_template(text, i)
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(text[start:i].strip())
            start = i + 1
        i += 1
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


# ----------------------------------------------------------------------------- tiny JS value reader


class Unknown:
    """A value PerfAgent cannot know statically (an environment variable, a runtime value)."""

    def __init__(self, name: str, env: bool = False) -> None:
        self.name = name
        self.env = env

    def placeholder(self) -> str:
        return "${" + self.name + "}"


class JsSyntax(ValueError):
    pass


# Arithmetic or a call inside a template's ${...}: a value computed at run time, which the plan
# cannot keep (a plain reference or an `a || 'default'` fallback is not computed).
_COMPUTED_EXPR = re.compile(r"[-+*/%(]")
_STRINGS = re.compile(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"")
# Placeholder name -> the JavaScript it stands for, for computed values met while a script is read
# for a fidelity report (set by extract_plan_report; None otherwise).
_COMPUTED: ContextVar[dict[str, str] | None] = ContextVar("k6_import_computed", default=None)


def _note_computed(name: str, expression: str) -> None:
    seen = _COMPUTED.get()
    if seen is not None:
        seen.setdefault(name, " ".join(expression.split()))


RETURNS = "\0returns:"  # consts key prefix: the object literal a helper function returns


_IDENT = re.compile(r"[A-Za-z_$][\w$]*")
_NUMBER = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


class JsReader:
    """Reads JS literals and simple expressions (``a || 'x'``, ``A + '/b'``) into Python."""

    def __init__(self, text: str, consts: dict | None = None) -> None:
        self.s = text
        self.i = 0
        self.consts = consts or {}

    def ws(self) -> None:
        while self.i < len(self.s) and self.s[self.i] in " \t\r\n":
            self.i += 1

    def peek(self, token: str) -> bool:
        self.ws()
        return self.s.startswith(token, self.i)

    def expr(self):
        values = [self.concat()]
        while self.peek("||") or self.peek("??"):
            self.i += 2
            values.append(self.concat())
        for value in values:
            if not isinstance(value, Unknown):
                return value
        return values[0]

    def concat(self):
        value = self.value()
        while self.peek("+") and not self.peek("++"):
            self.i += 1
            right = self.value()
            if isinstance(value, (int, float)) and isinstance(right, (int, float)):
                value = value + right
            else:
                value = _text(value) + _text(right)
        return value

    def value(self):
        self.ws()
        if self.i >= len(self.s):
            raise JsSyntax("unexpected end")
        ch = self.s[self.i]
        if ch == "{":
            return self.obj()
        if ch == "[":
            return self.arr()
        if ch in "'\"":
            end = _skip_string(self.s, self.i)
            raw = self.s[self.i + 1 : end - 1]
            self.i = end
            return _unescape(raw)
        if ch == "`":
            end = _skip_template(self.s, self.i)
            raw = self.s[self.i + 1 : end - 1]
            self.i = end
            return self.template(raw)
        if ch == "(":
            end = matching(self.s, self.i)
            inner = JsReader(self.s[self.i + 1 : end], self.consts)
            self.i = end + 1
            return inner.expr()
        match = _NUMBER.match(self.s, self.i)
        if match and (ch.isdigit() or ch in "-."):
            self.i = match.end()
            text = match.group(0)
            return float(text) if any(c in text for c in ".eE") else int(text)
        match = _IDENT.match(self.s, self.i)
        if match:
            return self.ident()
        raise JsSyntax(f"cannot read {self.s[self.i : self.i + 20]!r}")

    def ident(self):
        match = _IDENT.match(self.s, self.i)
        name = match.group(0)
        self.i = match.end()
        if name in ("true", "false"):
            return name == "true"
        if name in ("null", "undefined"):
            return None
        chain = [name]
        called = False
        while True:
            if self.s.startswith(".", self.i) and _IDENT.match(self.s, self.i + 1):
                part = _IDENT.match(self.s, self.i + 1)
                chain.append(part.group(0))
                self.i = part.end()
            elif self.s.startswith("[", self.i):
                end = matching(self.s, self.i)
                key = self.s[self.i + 1 : end].strip().strip("'\"`")
                chain.append(key)
                self.i = end + 1
            elif self.s.startswith("(", self.i):
                end = matching(self.s, self.i)
                args = self.s[self.i + 1 : end]
                self.i = end + 1
                called = True
                if chain == ["JSON", "stringify"]:
                    parts = split_args(args)
                    inner = JsReader(parts[0], self.consts).expr() if parts else None
                    return inner if isinstance(inner, Unknown) else json.dumps(_plain(inner))
                if chain == ["Object", "assign"]:
                    merged: dict = {}
                    for part in split_args(args):
                        value = JsReader(part, self.consts).expr()
                        if not isinstance(value, dict):
                            return Unknown("headers")
                        merged.update(value)
                    return merged
                if len(chain) == 1 and RETURNS + chain[0] in self.consts:
                    # A helper that only returns an object literal, e.g. headers(vars).
                    return JsReader(self.consts[RETURNS + chain[0]], self.consts).expr()
                if chain[-1] == "json" and len(chain) >= 2:
                    path = args.strip().strip("'\"`")
                    chain = chain[:-1] + ([path.split(".")[-1]] if path else [])
            else:
                break
        if chain[0] == "__ENV" and len(chain) > 1:
            return Unknown(chain[1], env=True)
        if not called and chain[0] in self.consts:
            value = self.consts[chain[0]]
            for key in chain[1:]:
                if isinstance(value, dict) and key in value:
                    value = value[key]
                else:
                    return Unknown(_var_name(chain))
            return value
        return Unknown(_var_name(chain))

    def template(self, raw: str) -> str:
        out, i = [], 0
        while i < len(raw):
            if raw.startswith("${", i):
                end = matching(raw, i + 1)
                inner = raw[i + 2 : end]
                token = generator_token(inner)
                if token is not None:  # a generator PerfAgent wrote, e.g. ${randomInt(1,16)}
                    out.append("${" + token + "}")
                    i = end + 1
                    continue
                try:
                    value = JsReader(inner, self.consts).expr()
                except JsSyntax:
                    value = Unknown(_var_name(re.findall(r"[A-Za-z_]\w*", inner) or ["value"]))
                text = _text(value)
                if _COMPUTED_EXPR.search(_STRINGS.sub("''", inner)):
                    for name in re.findall(r"\$\{([A-Za-z_]\w*)\}", text):
                        _note_computed(name, inner)
                out.append(text)
                i = end + 1
            else:
                out.append(raw[i])
                i += 1
        return _unescape("".join(out))

    def obj(self) -> dict:
        end = matching(self.s, self.i)
        body = self.s[self.i + 1 : end]
        self.i = end + 1
        result = {}
        for entry in split_args(body):
            if not entry:
                continue
            if entry.startswith("..."):
                raise JsSyntax("spread")
            key_match = re.match(r"""\s*(?:(['"])(.*?)\1|\[(.+?)\]|([A-Za-z_$][\w$]*)|(\d+))\s*(:)?""", entry, re.S)
            if not key_match:
                raise JsSyntax(f"key {entry[:20]!r}")
            key = (
                key_match.group(2)
                if key_match.group(2) is not None
                else (key_match.group(3) or key_match.group(4) or key_match.group(5))
            )
            key = key.strip("'\"`")
            rest = entry[key_match.end() :]
            if key_match.group(6) is None:
                if re.match(r"\s*\(", rest):
                    result[key] = Unknown(key)  # method shorthand: foo() {...}
                    continue
                result[key] = JsReader(key, self.consts).expr()  # shorthand {token}
                continue
            if re.match(r"\s*(?:async\s+)?(?:function\b|\(?[\w\s,]*\)?\s*=>)", rest):
                result[key] = Unknown(key)
                continue
            token = generator_token(rest)
            if token is not None:  # {"id": crypto.randomUUID()} -> "${uuid}"
                result[key] = "${" + token + "}"
                continue
            reader = JsReader(rest, self.consts)
            result[key] = reader.expr()
        return result

    def arr(self) -> list:
        end = matching(self.s, self.i)
        body = self.s[self.i + 1 : end]
        self.i = end + 1
        return [JsReader(part, self.consts).expr() for part in split_args(body)]


def _var_name(chain: list[str]) -> str:
    for part in reversed(chain):
        if re.fullmatch(r"[A-Za-z_]\w*", part) and part not in ("json", "body", "data"):
            return part
    return chain[-1] if chain else "value"


def _text(value) -> str:
    if isinstance(value, Unknown):
        return value.placeholder()
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(_plain(value))
    return str(value)


def _plain(value):
    if isinstance(value, Unknown):
        return value.placeholder()
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _unescape(raw: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "\r"}.get(m.group(1), m.group(1)), raw)


def _excerpt(text: str, limit: int = 140) -> str:
    """One line of source, shortened, for the fidelity report."""
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def read_js(text: str, consts: dict | None = None):
    return JsReader(text, consts).expr()


# ----------------------------------------------------------------------------- script structure


@dataclass
class Request:
    pos: int
    method: str
    url: str
    name: str = ""
    body: object = None
    body_note: str = ""
    headers: dict = field(default_factory=dict)
    res_var: str = ""
    checks: list = field(default_factory=list)
    captures: list = field(default_factory=list)
    unread_checks: list = field(default_factory=list)
    check_log: list = field(default_factory=list)  # (label, condition code, Assertion | "default" | None)
    capture_src: dict = field(default_factory=dict)  # captured var -> (source excerpt, approximated?)


@dataclass
class Function:
    name: str
    start: int
    end: int


@dataclass
class ParsedScript:
    requests: list[Request]
    functions: list[Function]
    consts: dict
    options: dict | None
    events: dict  # function name -> ordered list of ("request", Request) / ("call", name) / ("sleep", (a, b))
    notes: list[str]
    batch_calls: int = 0
    # What the reader saw but could not use, for the migration fidelity report.
    loose_checks: list = field(default_factory=list)  # (source excerpt, reason)
    loose_captures: list = field(default_factory=list)  # (source excerpt, reason)
    unread_sleeps: list = field(default_factory=list)  # (source excerpt, function name)


_REQUEST = re.compile(r"\bhttp\s*\.\s*(get|post|put|patch|del|delete|head|options|request|batch|asyncRequest)\s*\(")
_CONST = re.compile(r"(?<![\w$.])(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*")
_FUNCS = [
    re.compile(r"export\s+default\s+(?:async\s+)?function\s*([A-Za-z_$][\w$]*)?\s*\("),
    re.compile(r"export\s+default\s+(?:async\s*)?\(([^)]*)\)\s*=>\s*(?=\{)"),
    re.compile(r"(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\("),
    re.compile(
        r"(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?"
        r"(?:function\s*[\w$]*\s*\(|\([^)]*\)\s*=>\s*(?=\{)|[A-Za-z_$][\w$]*\s*=>\s*(?=\{))"
    ),
]
_HTTP_METHODS = {
    "get": "GET",
    "post": "POST",
    "put": "PUT",
    "patch": "PATCH",
    "del": "DELETE",
    "delete": "DELETE",
    "head": "HEAD",
    "options": "OPTIONS",
}


def _functions(src: str) -> list[Function]:
    found: dict[int, Function] = {}
    for index, pattern in enumerate(_FUNCS):
        for match in pattern.finditer(src):
            if match.start() in found:
                continue
            if index == 0:
                name = "default"
            elif index == 1:
                name = "default"
            else:
                name = match.group(1)
            # find the opening brace of the body
            i = match.end()
            if src[i - 1] == "(":
                i = matching(src, i - 1) + 1
            brace = src.find("{", i)
            if brace == -1:
                continue
            between = src[i:brace]
            if between.strip() and not re.fullmatch(r"\s*(=>)?\s*", between):
                continue
            found[match.start()] = Function(name, brace, matching(src, brace))
    # "export default function name()" also defines name; keep the export as default.
    return sorted(found.values(), key=lambda f: f.start)


def _innermost(functions: list[Function], pos: int) -> Function | None:
    best = None
    for fn in functions:
        if fn.start < pos < fn.end and (best is None or fn.start > best.start):
            best = fn
    return best


class Scope:
    """Declared values by position: a name means its latest declaration before a point.

    Generated and hand-written scripts often reuse ``const params``/``const payload`` in
    each block, so a single global table would give every request the first one.
    """

    def __init__(self, base: dict) -> None:
        self.base = base
        self.decls: list[tuple[int, str, object]] = []

    def at(self, pos: int) -> dict:
        values = dict(self.base)
        for where, name, value in self.decls:
            if where >= pos:
                break
            values[name] = value
        return values


def _consts(src: str, base: dict) -> Scope:
    scope = Scope(base)
    for match in _CONST.finditer(src):
        start = match.end()
        # the value runs to the end of the statement
        i, depth = start, 0
        while i < len(src):
            ch = src[i]
            if ch in "'\"":
                i = _skip_string(src, i)
                continue
            if ch == "`":
                i = _skip_template(src, i)
                continue
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                if depth == 0:
                    break
                depth -= 1
            elif depth == 0 and (
                ch == ";" or (ch == "\n" and not src[start:i].rstrip().endswith(("+", "||", "??", "=")))
            ):
                break
            i += 1
        text = src[start:i]
        if re.match(
            r"\s*(?:async\s+)?(?:function\b|\(?[\w\s,]*\)?\s*=>|new\s|http\.|open\(|JSON\.parse|SharedArray)", text
        ):
            continue
        try:
            value = JsReader(text, scope.at(match.start())).expr()
        except (JsSyntax, RecursionError, IndexError):
            value = Unknown(match.group(1))
        if isinstance(value, Unknown) and not value.env:
            value = Unknown(match.group(1))  # a run-time value: refer to it by its own name
        scope.decls.append((match.start(), match.group(1), value))
    return scope


def _call_args(src: str, open_paren: int) -> tuple[list[str], int]:
    close = matching(src, open_paren)
    return split_args(src[open_paren + 1 : close]), close


def _assigned_var(src: str, pos: int) -> str:
    before = src[max(0, pos - 120) : pos]
    match = re.search(r"([A-Za-z_$][\w$]*)\s*=\s*(?:await\s+)?$", before)
    return match.group(1) if match else ""


def _safe_read(text: str, consts: dict):
    try:
        return read_js(text, consts)
    except (JsSyntax, RecursionError, IndexError):
        return Unknown("value")


def _parse_requests(src: str, scope: Scope, notes: list[str]) -> tuple[list[Request], int]:
    requests: list[Request] = []
    batch = 0
    for match in _REQUEST.finditer(src):
        kind = match.group(1)
        consts = scope.at(match.start())
        args, _ = _call_args(src, match.end() - 1)
        if kind in ("batch", "asyncRequest"):
            batch += 1
            continue
        if kind == "request":
            if len(args) < 2:
                continue
            method_value = _safe_read(args[0], consts)
            method = str(method_value).upper() if isinstance(method_value, str) else "GET"
            url_arg, body_arg, params_arg = (
                args[1],
                (args[2] if len(args) > 2 else None),
                (args[3] if len(args) > 3 else None),
            )
        else:
            if not args:
                continue
            method = _HTTP_METHODS[kind]
            url_arg = args[0]
            if kind in ("get", "head"):
                body_arg, params_arg = None, (args[1] if len(args) > 1 else None)
            else:
                body_arg, params_arg = (args[1] if len(args) > 1 else None), (args[2] if len(args) > 2 else None)
        url = _text(_safe_read(url_arg, consts))
        request = Request(pos=match.start(), method=method, url=url, res_var=_assigned_var(src, match.start()))
        if params_arg:
            params = _safe_read(params_arg, consts)
            if isinstance(params, dict):
                tags = params.get("tags")
                if isinstance(tags, dict) and isinstance(tags.get("name"), str):
                    request.name = tags["name"]
                headers = params.get("headers")
                if isinstance(headers, dict):
                    request.headers = {str(k): _text(v) for k, v in headers.items()}
                elif headers is not None:
                    request.headers = {"__unread__": "yes"}
        if body_arg is not None:
            _read_body(request, body_arg, consts)
        requests.append(request)
    return requests, batch


def _read_body(request: Request, text: str, consts: dict) -> None:
    stripped = text.strip()
    value = _safe_read(stripped, consts)
    if value is None:
        return
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            request.body_note = "a text body that is not JSON"
            return
        if isinstance(parsed, dict):
            request.body = parsed
        else:
            request.body_note = "a JSON body that is not an object"
        return
    if isinstance(value, dict):
        request.body = _plain(value)
        request.body_note = "form fields (the plan sends them as JSON)"
        return
    request.body_note = "a body built at run time"


_CHECK_CALL = re.compile(r"(?<![\w$.])check\s*\(")


def _parse_checks(src: str, consts: dict, requests: list[Request], loose: list | None = None) -> list[tuple[int, int]]:
    """Attach check() conditions to the request they test. Returns the check call spans."""
    spans = []
    loose = [] if loose is None else loose
    for match in _CHECK_CALL.finditer(src):
        args, close = _call_args(src, match.end() - 1)
        spans.append((match.start(), close))
        excerpt = _excerpt(src[match.start() : close + 1])
        if len(args) < 2 or not args[1].lstrip().startswith("{"):
            loose.append((excerpt, "The conditions are not written as a { name: condition } object."))
            continue
        subject = args[0].strip()
        if not re.fullmatch(r"[A-Za-z_$][\w$]*", subject):
            loose.append((excerpt, "It checks a computed value, not a response.", subject))
            continue  # a check on a captured value, not on a response
        target = _request_before(requests, match.start(), subject)
        if target is None:
            loose.append((excerpt, "No request before it could be matched to the checked value."))
            continue
        body = args[1].strip()
        entries = split_args(body[1 : matching(body, 0)])
        for entry in entries:
            key_match = re.match(r"""\s*(['"`])(.*?)\1\s*:\s*(.*)""", entry, re.S) or re.match(
                r"""\s*([A-Za-z_$][\w$]*)()\s*:\s*(.*)""", entry, re.S
            )
            if not key_match:
                continue
            label, code = key_match.group(2) or key_match.group(1), key_match.group(3)
            assertion = _assertion_from(code)
            target.check_log.append((label, code, assertion))
            if assertion == "default":
                continue
            if assertion is None:
                target.unread_checks.append(label)
            elif assertion not in target.checks:
                target.checks.append(assertion)
    return spans


def _request_before(requests: list[Request], pos: int, var: str) -> Request | None:
    earlier = [r for r in requests if r.pos < pos]
    named = [r for r in earlier if var and r.res_var == var]
    if named:
        return named[-1]
    return earlier[-1] if earlier else None


def _assertion_from(code: str):
    code = " ".join(code.split())
    status = re.search(r"\.status\s*(===|==|!==|!=)\s*(\d{3})", code)
    if status:
        return Assertion(kind="status", op="eq" if status.group(1) in ("===", "==") else "ne", value=status.group(2))
    if re.search(r"\.status\s*(<|>=|>|<=)\s*\d{3}", code):
        return "default"
    includes = re.search(r"(!?)\s*[\w.]*\.body\.includes\(\s*(['\"`])(.*?)\2\s*\)", code)
    if includes:
        return Assertion(kind="not_contains" if includes.group(1) else "body_contains", value=includes.group(3))
    timing = re.search(r"\.timings\.duration\s*(<|<=)\s*(\d+(?:\.\d+)?)", code)
    if timing:
        return Assertion(kind="response_time", op="lt", value=timing.group(2))
    field = re.search(r"\.json\(\s*(['\"`])([^'\"`]+)\1\s*\)", code)
    path = field.group(2) if field else None
    if not path:
        chained = re.search(r"\.json\(\s*\)((?:\.[A-Za-z_$][\w$]*|\[\d+\])+)", code)
        if chained:
            path = chained.group(1).lstrip(".").replace("][", "].[")
    if path:
        compare = re.search(r"(===|==|!==|!=)\s*(['\"`]?)([^'\"`\s)&|;]+)\2", code[code.find("json") :])
        if compare and compare.group(3) not in ("undefined", "null"):
            return Assertion(
                kind="json_path",
                op="eq" if compare.group(1) in ("===", "==") else "ne",
                path=path,
                value=compare.group(3),
            )
        greater = re.search(r"\)\s*(>|<)\s*(-?\d+(?:\.\d+)?)", code[code.find("json") :])
        if greater:
            return Assertion(
                kind="json_path", op="gt" if greater.group(1) == ">" else "lt", path=path, value=greater.group(2)
            )
        return Assertion(kind="json_path", op="exists", path=path)
    return None


_CAPTURE_JSON = re.compile(
    r"(?:(?:const|let|var)\s+)?([A-Za-z_$][\w$.]*)\s*=\s*([A-Za-z_$][\w$]*)\s*\.\s*json\(\s*(?:(['\"`])([^'\"`]*)\3)?\s*\)"
    r"((?:\.[A-Za-z_$][\w$]*|\[\d+\])*)"
)
_CAPTURE_HEADER = re.compile(
    r"(?:(?:const|let|var)\s+)?([A-Za-z_$][\w$.]*)\s*=\s*([A-Za-z_$][\w$]*)\s*\.\s*(headers|cookies)\s*\[\s*(['\"`])([^'\"`]+)\4\s*\]"
)


_CAPTURE_REGEX = re.compile(
    r"(?:(?:const|let|var)\s+)?([A-Za-z_$][\w$.]*)\s*=\s*([A-Za-z_$][\w$]*)\s*\.\s*body\s*\.\s*match\(\s*"
    r"/((?:\\.|[^/\\\n])+)/[a-z]*\s*\)\s*\[\s*1\s*\]"
)
_CAPTURE_BETWEEN = re.compile(
    r"(?:(?:const|let|var)\s+)?([A-Za-z_$][\w$.]*)\s*=\s*findBetween\(\s*([A-Za-z_$][\w$]*)\s*\.\s*body\s*,\s*"
    r"(['\"`])(.*?)\3\s*,\s*(['\"`])(.*?)\5\s*\)"
)
_CAPTURE_UNREAD = [
    (
        re.compile(
            r"(?:(?:const|let|var)\s+)?[A-Za-z_$][\w$.]*\s*=\s*JSON\.parse\(\s*[A-Za-z_$][\w$]*\s*\.\s*body\s*\)[^;\n]*"
        ),
        "Values read through JSON.parse(res.body) are not converted; capture the field with a JSON path in Review.",
    ),
    (
        re.compile(
            r"(?:(?:const|let|var)\s+)?[A-Za-z_$][\w$.]*\s*=\s*[A-Za-z_$][\w$]*\s*\.\s*html\(\)[^;\n]*|parseHTML\([^;\n]*"
        ),
        "Values read from HTML are not converted; capture them with a regular expression in Review.",
    ),
    (
        re.compile(
            r"(?:(?:const|let|var)\s+)?[A-Za-z_$][\w$.]*\s*=\s*[A-Za-z_$][\w$]*\s*\.\s*body\s*\.\s*match\([^;\n]*"
        ),
        "This regular expression capture is not in the res.body.match(/…/)[1] form PerfAgent reads; add it in Review.",
    ),
]


def _add_capture(target: Request | None, extract: Extract, excerpt: str, approximated: bool = False) -> None:
    if target is not None and not any(c.var == extract.var for c in target.captures):
        target.captures.append(extract)
        target.capture_src[extract.var] = (_excerpt(excerpt), approximated)


def _parse_captures(src: str, requests: list[Request], skip: list[tuple[int, int]], loose: list | None = None) -> None:
    loose = [] if loose is None else loose
    read_at: set[int] = set()

    def inside_check(pos):
        return any(start <= pos <= end for start, end in skip)

    for match in _CAPTURE_JSON.finditer(src):
        if inside_check(match.start()):
            continue
        var = match.group(1).split(".")[-1]
        path = (match.group(4) or "") + match.group(5)
        path = path.lstrip(".").replace("][", "].[")
        if not path or not var.isidentifier():
            if not path and var.isidentifier():
                loose.append(
                    (
                        _excerpt(match.group(0)),
                        "The whole JSON body is kept in a variable; fields read "
                        "from it later are not converted. Capture each field with a JSON path in Review.",
                    )
                )
            continue
        _add_capture(
            _request_before(requests, match.start(), match.group(2)),
            Extract(var=var, source="json", path=path),
            match.group(0),
        )
    for match in _CAPTURE_HEADER.finditer(src):
        if inside_check(match.start()):
            continue
        var = match.group(1).split(".")[-1]
        if not var.isidentifier():
            continue
        source = "header" if match.group(3) == "headers" else "cookie"
        _add_capture(
            _request_before(requests, match.start(), match.group(2)),
            Extract(var=var, source=source, path=match.group(5)),
            match.group(0),
        )
    for match in _CAPTURE_REGEX.finditer(src):
        if inside_check(match.start()):
            continue
        var = match.group(1).split(".")[-1]
        if var.isidentifier():
            read_at.add(match.start())
            _add_capture(
                _request_before(requests, match.start(), match.group(2)),
                Extract(var=var, source="regex", path=match.group(3)),
                match.group(0),
            )
    for match in _CAPTURE_BETWEEN.finditer(src):
        var = match.group(1).split(".")[-1]
        if var.isidentifier() and match.group(4) and match.group(6):
            pattern = re.escape(_unescape(match.group(4))) + "(.*?)" + re.escape(_unescape(match.group(6)))
            _add_capture(
                _request_before(requests, match.start(), match.group(2)),
                Extract(var=var, source="regex", path=pattern),
                match.group(0),
                approximated=True,
            )
    for pattern, reason in _CAPTURE_UNREAD:
        for match in pattern.finditer(src):
            if inside_check(match.start()) or match.start() in read_at:
                continue
            loose.append((_excerpt(match.group(0)), reason))


_SLEEP = re.compile(r"(?<![\w$.])sleep\s*\(")


def sleep_range(text: str, consts: dict) -> tuple[float, float] | None:
    text = " ".join(text.split())
    plain = _safe_read(text, consts)
    if isinstance(plain, (int, float)) and not isinstance(plain, bool):
        return float(plain), float(plain)
    between = re.fullmatch(r"randomIntBetween\(\s*([\d.]+)\s*,\s*([\d.]+)\s*\)", text)
    if between:
        return float(between.group(1)), float(between.group(2))
    rand = re.fullmatch(r"\(?\s*(?:([\d.]+)\s*\+\s*)?Math\.random\(\)\s*\*\s*([\d.]+)\s*(?:\+\s*([\d.]+))?\s*\)?", text)
    if rand:
        low = float(rand.group(1) or rand.group(3) or 0)
        return low, low + float(rand.group(2))
    return None


def parse_script(script: str) -> ParsedScript:
    if len(script) > MAX_SCRIPT_CHARS:
        raise K6ParseError(f"The script is larger than {MAX_SCRIPT_CHARS // 1000} KB; paste a smaller script.")
    src = strip_comments(script)
    notes: list[str] = []
    functions = _functions(src)
    base: dict = {}
    for fn in functions:
        returned = re.fullmatch(r"\s*return\s*(\{.*\})\s*;?\s*", src[fn.start + 1 : fn.end], re.S)
        if returned:
            base[RETURNS + fn.name] = returned.group(1)
    scope = _consts(src, base)
    options = None
    options_match = re.search(r"export\s+(?:const|let|var)\s+options\s*=\s*\{", src)
    if options_match:
        brace = options_match.end() - 1
        try:
            options = JsReader(src[brace : matching(src, brace) + 1], scope.at(options_match.start())).expr()
        except (JsSyntax, RecursionError, IndexError):
            notes.append("The options block could not be read; set the load and pass rules in Review.")
    consts = scope.at(len(src))
    requests, batch = _parse_requests(src, scope, notes)
    loose_checks: list = []
    loose_captures: list = []
    unread_sleeps: list = []
    spans = _parse_checks(src, consts, requests, loose_checks)
    _parse_captures(src, requests, spans, loose_captures)
    # A helper that returns res.json('token') captures into the caller's variable.
    helper_returns: dict[str, tuple[Request, str]] = {}
    for fn in functions:
        body = src[fn.start : fn.end]
        returned = re.search(r"\breturn\s+([A-Za-z_$][\w$]*)\s*\.\s*json\(\s*(['\"`])([^'\"`]+)\2\s*\)", body)
        if returned:
            owner_requests = [r for r in requests if fn.start < r.pos < fn.end + 1 and r.res_var == returned.group(1)]
            if owner_requests:
                helper_returns[fn.name] = (owner_requests[-1], returned.group(3))

    events: dict[str, list] = {fn.name: [] for fn in functions}
    function_names = {fn.name for fn in functions}
    for request in requests:
        owner = _innermost(functions, request.pos)
        events.setdefault(owner.name if owner else "", []).append((request.pos, "request", request))
    for match in re.finditer(r"\bperfagentThink\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*\)", src):
        owner = _innermost(functions, match.start())
        if owner and "perfagentThink" in function_names:
            try:
                spread, minimum = map(float, match.groups())
            except ValueError:
                continue
            events[owner.name].append((match.start(), "sleep", (minimum, minimum + spread)))
    for match in _SLEEP.finditer(src):
        owner = _innermost(functions, match.start())
        args, close = _call_args(src, match.end() - 1)
        if args:
            pause = sleep_range(args[0], scope.at(match.start()))
            if pause:
                events.setdefault(owner.name if owner else "", []).append((match.start(), "sleep", pause))
            else:
                unread_sleeps.append((_excerpt(src[match.start() : close + 1]), owner.name if owner else ""))
    for name in function_names:
        for match in re.finditer(r"(?<![\w$.])" + re.escape(name) + r"\s*\(", src):
            owner = _innermost(functions, match.start())
            if owner is None or owner.name == name:
                continue
            if re.search(r"function\s+$", src[max(0, match.start() - 30) : match.start()]):
                continue
            events[owner.name].append((match.start(), "call", name))
            assigned = _assigned_var(src, match.start())
            if name in helper_returns and assigned.isidentifier():
                request, path = helper_returns[name]
                _add_capture(
                    request,
                    Extract(var=assigned, source="json", path=path),
                    f"{assigned} = {name}()  // {name} returns res.json('{path}')",
                )
    ordered = {
        name: [(kind, item) for _, kind, item in sorted(items, key=lambda e: e[0])] for name, items in events.items()
    }
    return ParsedScript(
        requests,
        functions,
        consts,
        options if isinstance(options, dict) else None,
        ordered,
        notes,
        batch,
        loose_checks,
        loose_captures,
        unread_sleeps,
    )


def flatten(parsed: ParsedScript, name: str, depth: int = 0, seen: frozenset = frozenset()) -> list:
    """The requests and pauses a function performs, including helper functions it calls."""
    out = []
    for kind, item in parsed.events.get(name, []):
        if kind == "call":
            if depth < 4 and item not in seen and item not in ("setup", "teardown", "handleSummary"):
                out += flatten(parsed, item, depth + 1, seen | {name})
        else:
            out.append((kind, item))
    return out


# ----------------------------------------------------------------------------- load and pass rules

_DURATION = re.compile(r"(\d+(?:\.\d+)?)(ms|h|m|s)")


def duration_seconds(value) -> int | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return max(1, round(value / 1000))  # k6 reads bare numbers as milliseconds
    if not isinstance(value, str) or not value.strip():
        return None
    parts = _DURATION.findall(value.strip())
    if not parts or "".join(a + b for a, b in parts) != value.strip().replace(" ", ""):
        return None
    total = 0.0
    for amount, unit in parts:
        total += float(amount) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
    return max(1, round(total))


def _int(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value)
    return None


@dataclass
class LoadInfo:
    executor: str = "ramping-vus"
    stages: list = field(default_factory=list)  # [(seconds, target)]
    vus: int | None = None
    duration: int | None = None
    iterations: int | None = None
    rate: int | None = None
    time_unit: int = 1
    start_rate: int = 0
    rate_stages: list = field(default_factory=list)
    pre_allocated: int | None = None
    start_vus: int = 0
    scenario_execs: dict = field(default_factory=dict)  # k6 scenario name -> (exec function, peak users)
    found: bool = False

    @property
    def peak(self) -> int:
        if self.stages:
            return max(target for _, target in self.stages)
        return self.vus or self.pre_allocated or 1

    @property
    def total(self) -> int:
        if self.stages and self.executor in ("ramping-vus",):
            return sum(seconds for seconds, _ in self.stages)
        if self.rate_stages:
            return sum(seconds for seconds, _ in self.rate_stages)
        return self.duration or (sum(seconds for seconds, _ in self.stages) if self.stages else 0)


def _stages(value) -> list:
    out = []
    for stage in value if isinstance(value, list) else []:
        if not isinstance(stage, dict):
            continue
        seconds, target = duration_seconds(stage.get("duration")), _int(stage.get("target"))
        if seconds and target is not None:
            out.append((seconds, target))
    return out


def read_load(options: dict | None, notes: list[str]) -> LoadInfo:
    info = LoadInfo()
    if not options:
        return info
    scenarios = options.get("scenarios")
    if isinstance(scenarios, dict) and scenarios:
        infos = []
        for key, config in scenarios.items():
            if not isinstance(config, dict):
                continue
            one = _scenario_load(config)
            one.found = True
            exec_name = config.get("exec") if isinstance(config.get("exec"), str) else "default"
            infos.append((key, exec_name, one))
        if infos:
            info = replace(infos[0][2])
            executors = {one.executor for _, _, one in infos}
            if len(executors) > 1:
                notes.append(
                    "The script's scenarios use different executors "
                    f"({', '.join(sorted(executors))}); the plan uses {info.executor} for all journeys."
                )
            shapes = {tuple(s for s, _ in one.stages) for _, _, one in infos}
            if info.executor == "ramping-vus" and len(infos) > 1 and len(shapes) == 1:
                combined = [
                    (seconds, sum(one.stages[i][1] for _, _, one in infos))
                    for i, (seconds, _) in enumerate(info.stages)
                ]
                info.stages = combined
            elif len(infos) > 1 and info.executor in ("ramping-vus", "constant-vus"):
                total_peak = sum(one.peak for _, _, one in infos)
                if info.executor == "constant-vus":
                    info.vus = total_peak
                else:
                    notes.append(
                        "The scenarios ramp differently; the plan uses the first scenario's ramp "
                        "scaled to the combined number of users."
                    )
                    scale = total_peak / max(1, info.peak)
                    info.stages = [(s, round(t * scale)) for s, t in info.stages]
            info.scenario_execs = {key: (exec_name, max(1, one.peak)) for key, exec_name, one in infos}
            info.found = True
            return info
    if options.get("stages"):
        info.stages = _stages(options.get("stages"))
        info.found = bool(info.stages)
    vus = _int(options.get("vus"))
    duration = duration_seconds(options.get("duration"))
    iterations = _int(options.get("iterations"))
    if not info.stages:
        if iterations:
            info.executor = "shared-iterations"
            info.vus, info.iterations, info.duration = vus or 1, iterations, duration or 600
            info.found = True
        elif vus or duration:
            info.executor = "constant-vus"
            info.vus, info.duration = vus or 1, duration or 30
            info.found = True
    return info


def _scenario_load(config: dict) -> LoadInfo:
    info = LoadInfo(executor=str(config.get("executor") or "ramping-vus"))
    info.duration = duration_seconds(config.get("duration") or config.get("maxDuration"))
    info.vus = _int(config.get("vus"))
    info.iterations = _int(config.get("iterations"))
    info.start_vus = _int(config.get("startVUs")) or 0
    info.pre_allocated = _int(config.get("preAllocatedVUs")) or _int(config.get("maxVUs"))
    info.time_unit = duration_seconds(config.get("timeUnit")) or 1
    if info.executor == "ramping-vus":
        info.stages = _stages(config.get("stages"))
    elif info.executor == "constant-arrival-rate":
        info.rate = _int(config.get("rate"))
    elif info.executor == "ramping-arrival-rate":
        info.start_rate = _int(config.get("startRate")) or 0
        info.rate_stages = _stages(config.get("stages"))
    return info


def load_description(info: LoadInfo) -> str:
    if not info.found:
        return "No load settings were found, so k6 would run one user for one iteration."
    if info.executor == "ramping-vus" and info.stages:
        steps = ", then ".join(f"{_seconds_text(s)} to {t} user{'s' if t != 1 else ''}" for s, t in info.stages)
        return f"Ramps virtual users: {steps} (peak {info.peak}, {_seconds_text(info.total)} in total)."
    if info.executor == "constant-vus":
        return (
            f"Keeps {info.vus} virtual user{'s' if info.vus != 1 else ''} busy for {_seconds_text(info.duration or 0)}."
        )
    if info.executor == "constant-arrival-rate":
        unit = f"{info.time_unit}s" if info.time_unit != 1 else "second"
        return (
            f"Starts {info.rate} iteration{'s' if info.rate != 1 else ''} per {unit} for "
            f"{_seconds_text(info.duration or 0)}, with up to {info.pre_allocated or 'k6 default'} pre-allocated users."
        )
    if info.executor == "ramping-arrival-rate":
        steps = ", then ".join(f"{_seconds_text(s)} to {t}/s" for s, t in info.rate_stages)
        return f"Ramps the iteration rate from {info.start_rate}/s: {steps}."
    if info.executor in ("shared-iterations", "per-vu-iterations"):
        each = " each" if info.executor == "per-vu-iterations" else " in total"
        return f"Runs {info.iterations} iteration{'s' if info.iterations != 1 else ''}{each} with {info.vus} virtual users."
    return f"Uses the {info.executor} executor."


def script_load(script: str) -> dict:
    """The load an imported or edited k6 script sets in its own options, for Verify.

    ``duration_seconds`` and ``peak_users`` are None when the script does not state them
    (k6 then runs one user for one iteration, or the options are computed at run time)."""
    try:
        parsed = parse_script(script)
    except Exception:  # noqa: BLE001 - static reading is best effort; Verify says "set by the script"
        return {
            "load_source": "script",
            "arrival_rate": None,
            "duration_seconds": None,
            "peak_users": None,
            "load_description": "The script sets its own duration and users.",
        }
    info = read_load(parsed.options, [])
    if not info.found:
        return {
            "load_source": "script",
            "arrival_rate": None,
            "duration_seconds": None,
            "peak_users": None,
            "load_description": load_description(info),
        }
    return {
        "load_source": "script",
        "arrival_rate": None,
        "duration_seconds": info.total or None,
        "peak_users": info.peak or None,
        "load_description": load_description(info),
    }


def _seconds_text(seconds: int) -> str:
    if seconds and seconds % 3600 == 0:
        return f"{seconds // 3600}h"
    if seconds >= 60:
        minutes, rest = divmod(seconds, 60)
        return f"{minutes}m{rest}s" if rest else f"{minutes}m"
    return f"{seconds}s"


def load_dict(info: LoadInfo) -> dict:
    return {
        "executor": info.executor,
        "stages": [{"duration_seconds": s, "target": t} for s, t in info.stages],
        "vus": info.vus,
        "duration_seconds": info.duration,
        "iterations": info.iterations,
        "rate": info.rate,
        "rate_stages": [{"duration_seconds": s, "target": t} for s, t in info.rate_stages],
        "peak_users": info.peak if info.found else 1,
        "total_seconds": info.total if info.found else None,
        "description": load_description(info),
        "found": info.found,
    }


_RULE = re.compile(r"^\s*(p\((\d+(?:\.\d+)?)\)|avg|med|min|max|rate|count)\s*(<=|>=|<|>|==)\s*(-?\d+(?:\.\d+)?)\s*$")
_PERCENTILE_METRICS = {"50": "p50_ms", "90": "p90_ms", "95": "p95_ms", "99": "p99_ms"}


def threshold_rules(options: dict | None) -> list[tuple[str, str]]:
    """(k6 metric, condition) for every threshold expression in options."""
    return [(metric, condition) for metric, condition, _ in _threshold_entries(options)]


def _threshold_entries(options: dict | None) -> list[tuple[str, str, bool]]:
    """(k6 metric, condition, abortOnFail) for every threshold expression in options."""
    rules = []
    thresholds = (options or {}).get("thresholds")
    if not isinstance(thresholds, dict):
        return rules
    for metric, conditions in thresholds.items():
        for condition in conditions if isinstance(conditions, list) else [conditions]:
            abort = False
            if isinstance(condition, dict):
                abort = condition.get("abortOnFail") is True
                condition = condition.get("threshold")
            if isinstance(condition, str):
                rules.append((str(metric), condition.strip(), abort))
    return rules


def threshold_meaning(metric: str, condition: str) -> str:
    match = _RULE.match(condition)
    base = metric.split("{")[0]
    scope = ""
    tag = re.search(r"\{(.+)\}", metric)
    if tag:
        scope = f" for requests tagged {tag.group(1)}"
    if not match:
        return f"Custom condition on {metric}: {condition}."
    agg, pct, op, value = match.group(1), match.group(2), match.group(3), float(match.group(4))
    words = {"<": "under", "<=": "at most", ">": "over", ">=": "at least", "==": "exactly"}[op]
    if base in ("http_req_duration", "http_req_waiting", "iteration_duration"):
        what = {
            "http_req_duration": "requests finish",
            "http_req_waiting": "requests wait for the server",
            "iteration_duration": "iterations finish",
        }[base]
        if pct:
            return f"{float(pct):g}% of {what} in {words} {value:g} ms{scope}."
        label = {"avg": "On average", "med": "The median", "max": "The slowest", "min": "The fastest"}.get(agg, agg)
        return f"{label} {what.split()[0]} take {words} {value:g} ms{scope}."
    if base in ("http_req_failed", "errors") and agg == "rate":
        return f"{words.capitalize()} {value:.0%} of requests fail{scope}."
    if base == "checks" and agg == "rate":
        return f"{words.capitalize()} {value:.0%} of checks pass{scope}."
    return f"{metric} {condition}."


def plan_thresholds(
    rules: list[tuple],
    notes: list[str],
    report: FidelityReport | None = None,
    endpoint_tags: set[str] | None = None,
    scenario_names: dict[str, str] | None = None,
) -> list[Threshold]:
    """Plan pass rules from (metric, condition[, abortOnFail]) entries; the rest become notes."""
    out: dict[tuple[str, str, str], Threshold] = {}
    skipped = []
    for rule in rules:
        metric, condition = rule[0], rule[1]
        abort = bool(rule[2]) if len(rule) > 2 else False
        match = _RULE.match(condition)
        threshold = None
        reason = "PerfAgent has no equivalent for this metric or condition."
        step = ""
        journey = ""
        base_metric = metric
        selector = re.fullmatch(r"http_req_duration\{name:([^,{}]+)\}", metric)
        if selector and selector[1] in (endpoint_tags or set()):
            step = selector[1]
            base_metric = "http_req_duration"
        scenario_selector = re.fullmatch(r"checks\{scenario:([^,{}]+)\}", metric)
        if scenario_selector:
            journey = (scenario_names or {}).get(scenario_selector[1], "")
            if journey:
                base_metric = "checks"
        if match and metric.startswith("http_req_duration{scenario:"):
            reason = "This measures individual HTTP requests in a scenario. A journey latency rule measures the whole journey."
        elif match and "{" in metric and not (step or journey):
            reason = "This selector could not be mapped to one uniquely named request. Review its scope."
        elif match and match.group(3) == "==":
            reason = "Plans compare with <, <=, > or >=, not ==."
        elif match:
            agg, pct, op, value = match.group(1), match.group(2), match.group(3), float(match.group(4))
            if base_metric == "http_req_duration":
                name = (
                    _PERCENTILE_METRICS.get(f"{float(pct):g}")
                    if pct
                    else {"avg": "avg_ms", "med": "median_ms", "max": "max_ms"}.get(agg)
                )
                if name:
                    threshold = Threshold(metric=name, op=op, value=value, step=step, abort_on_fail=abort)
                else:
                    reason = "Plans keep p50, p90, p95, p99, average, median and maximum request times."
            elif base_metric == "checks" and agg == "rate" and 0 <= value <= 1:
                threshold = Threshold(metric="checks_rate", op=op, value=value, journey=journey, abort_on_fail=abort)
            elif metric in ("http_req_failed", "errors") and agg == "rate" and 0 <= value <= 1:
                threshold = Threshold(metric="error_rate", op=op, value=value, abort_on_fail=abort)
        source = f"{metric}: {condition}" + (" (abortOnFail)" if abort else "")
        if threshold is None:
            skipped.append(f"{metric}: {condition}")
            if report is not None:
                report.add("thresholds", metric, "unsupported", source, "Not carried over.", reason)
        elif (threshold.metric, step, journey) not in out:
            out[threshold.metric, step, journey] = threshold
            if report is not None:
                note = ""
                scope = ""
                if step:
                    scope = f" for request {step}"
                if journey:
                    scope = f" for journey {journey}"
                    note = "The regenerated journey includes default HTTP status checks in its check rate."
                if metric == "errors":
                    note = "The custom errors rate becomes the plan's error rate (failed requests and checks)."
                report.add(
                    "thresholds",
                    metric,
                    "changed" if note else "preserved",
                    source,
                    f"{threshold.metric} {threshold.op} {threshold.value:g}{scope}"
                    + (", stops the test early" if abort else ""),
                    note,
                )
        elif report is not None:
            kept = out[threshold.metric, step, journey]
            report.add(
                "thresholds",
                metric,
                "changed",
                source,
                f"Dropped; the plan keeps {kept.metric} {kept.op} {kept.value:g}.",
                "The draft keeps the first rule for this metric and scope.",
            )
    if skipped:
        notes.append(
            "These pass rules have no equivalent in the plan yet and were not carried over: "
            + "; ".join(skipped[:6])
            + ("…" if len(skipped) > 6 else "")
            + "."
        )
    return list(out.values())


# ----------------------------------------------------------------------------- explain

_PLACEHOLDER_HEAD = re.compile(r"^\$\{([A-Za-z_]\w*)\}")


def _split_url(url: str) -> tuple[str, str, str]:
    """(origin, path, env var used as the base) for a resolved URL string."""
    env = ""
    head = _PLACEHOLDER_HEAD.match(url)
    if head:
        env, url = head.group(1), url[head.end() :]
    if url.startswith(("http://", "https://")):
        parts = urlsplit(url)
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        return f"{parts.scheme}://{parts.netloc}", path, env
    if not url.startswith("/"):
        url = "/" + url
    return "", url, env


def explain_script(script: str) -> dict:
    parsed = parse_script(script)
    notes = list(parsed.notes)
    load = read_load(parsed.options, notes)
    rules = threshold_rules(parsed.options)
    requests = []
    for request in parsed.requests:
        owner = _innermost(parsed.functions, request.pos)
        requests.append(
            {
                "method": request.method,
                "url": request.url,
                "name": request.name or f"{request.method} {_split_url(request.url)[1]}",
                "function": owner.name if owner else None,
            }
        )
    if parsed.batch_calls:
        notes.append(
            f"{parsed.batch_calls} http.batch or async call(s) send several requests at once; "
            "they are not listed one by one."
        )
    if any(fn.name == "setup" for fn in parsed.functions):
        notes.append("setup() runs once before the test (often a login); its requests are not part of each journey.")
    if re.search(r"\bSharedArray\b|\bopen\s*\(", script):
        notes.append("The script reads a data file; upload the same file in PerfAgent to reuse its values.")
    envs = sorted(set(re.findall(r"__ENV\.([A-Za-z_]\w*)", script)))
    if envs:
        notes.append("Environment variables used: " + ", ".join(envs) + ".")
    hosts = Counter(_split_url(r.url)[0] for r in parsed.requests if _split_url(r.url)[0])
    target = hosts.most_common(1)[0][0] if hosts else None
    distinct = list(dict.fromkeys(f"{r['method']} {_split_url(r['url'])[1]}" for r in requests))
    journeys = sorted({r["function"] for r in requests if r["function"] and r["function"] != "setup"})
    count = len(requests)
    pieces = [f"This k6 script sends {count} request{'s' if count != 1 else ''}"]
    if distinct:
        shown = ", ".join(distinct[:4]) + (f" and {len(distinct) - 4} more" if len(distinct) > 4 else "")
        pieces.append(f" ({shown})")
    if target:
        pieces.append(f" to {target}")
    if len(journeys) > 1:
        pieces.append(f" across {len(journeys)} functions ({', '.join(journeys)})")
    summary = "".join(pieces) + ". " + load_description(load)
    summary += (
        f" It has {len(rules)} pass rule{'s' if len(rules) != 1 else ''}."
        if rules
        else " It has no pass rules, so the run cannot fail on latency or errors."
    )
    return {
        "summary": summary,
        "target": target,
        "requests": requests,
        "load": load_dict(load),
        "thresholds": [{"metric": m, "condition": c, "meaning": threshold_meaning(m, c)} for m, c in rules],
        "notes": notes,
    }


# ----------------------------------------------------------------------------- extract a plan


def _step_name(request: Request, path: str) -> str:
    if request.name.strip():
        return request.name.strip()[:80]
    clean = path.split("?")[0].strip("/") or "home"
    return f"{request.method} {clean}"[:80]


FIDELITY_AREAS = (
    "requests",
    "checks",
    "correlation",
    "data",
    "pacing",
    "load",
    "thresholds",
    "journeys",
    "setup",
    "other",
)
FIDELITY_STATUSES = ("preserved", "changed", "unsupported")


class FidelityReport:
    """Side-by-side record of what a migrated script keeps, approximates or drops.

    Each row is ``{area, item, status, source, result, note}``: ``source`` is what the
    original script does, ``result`` what the PerfAgent plan will do instead.
    """

    def __init__(self) -> None:
        self.rows: list[dict] = []
        self._seen: set[tuple] = set()

    def add(self, area: str, item: str, status: str, source: str, result: str, note: str = "") -> None:
        assert area in FIDELITY_AREAS and status in FIDELITY_STATUSES, (area, status)
        row = {
            "area": area,
            "item": _excerpt(item, 100),
            "status": status,
            "source": _excerpt(source),
            "result": _excerpt(result, 200),
            "note": note,
        }
        key = tuple(row.values())
        if key not in self._seen:
            self._seen.add(key)
            self.rows.append(row)

    def sorted_rows(self) -> list[dict]:
        order = {area: i for i, area in enumerate(FIDELITY_AREAS)}
        return sorted(self.rows, key=lambda row: order[row["area"]])  # stable: keeps source order


def fidelity_summary(rows: list[dict]) -> dict:
    """Counts per status, overall and per area."""
    counts = {status: 0 for status in FIDELITY_STATUSES}
    areas: dict[str, dict] = {}
    for row in rows:
        counts[row["status"]] += 1
        area = areas.setdefault(row["area"], {status: 0 for status in FIDELITY_STATUSES})
        area[row["status"]] += 1
    return {**counts, "total": len(rows), "areas": areas}


def _assertion_text(assertion: Assertion) -> str:
    if assertion.kind == "status":
        return f"Status {'is' if assertion.op == 'eq' else 'is not'} {assertion.value}"
    if assertion.kind == "body_contains":
        return f"Body contains “{assertion.value}”"
    if assertion.kind == "not_contains":
        return f"Body does not contain “{assertion.value}”"
    if assertion.kind == "response_time":
        return f"Response time under {assertion.value} ms"
    if assertion.op == "exists":
        return f"JSON field {assertion.path} exists"
    words = {"eq": "equals", "ne": "does not equal", "gt": "is greater than", "lt": "is less than"}
    return f"JSON field {assertion.path} {words.get(assertion.op, assertion.op)} {assertion.value}"


_EXTRA_CONDITION = re.compile(
    r"\.length\b|typeof\b|\.(?:some|every|find|filter|indexOf|startsWith|endsWith|test)\(|"
    r"[<>]=?|[!=]==?"
)


def _check_row(report: FidelityReport, step_name: str, label: str, code: str, assertion, left_out: str = "") -> None:
    item = f"{step_name}: {label}"
    source = " ".join(code.split())
    if left_out:
        report.add("checks", item, "unsupported", source, "Not in the plan.", left_out)
        return
    if assertion is None:
        report.add(
            "checks",
            item,
            "unsupported",
            source,
            "Not converted; add an equivalent check in Review.",
            "Plans check status codes, body text, JSON fields and response time.",
        )
        return
    if assertion == "default":
        exact = re.search(r"status\s*<\s*400", source) and not re.search(r"status\s*>=?\s*(?!200\b)\d", source)
        report.add(
            "checks",
            item,
            "preserved" if exact else "changed",
            source,
            "Covered by the plan's built-in check: status 200–399.",
            "" if exact else "The plan's status range differs from this condition.",
        )
        return
    result = _assertion_text(assertion)
    body = source.split("=>", 1)[-1]
    note = ""
    if re.search(r"&&|\|\|", body):
        note = "Only one part of this combined condition was converted."
    elif assertion.kind == "json_path" and assertion.op == "exists":
        rest = re.sub(r"(!==?|===?)\s*(undefined|null)\b", "", body[body.find("json") :])
        if _EXTRA_CONDITION.search(rest):
            note = "The plan only checks that the field is present, not the comparison."
    elif assertion.kind == "response_time" and re.search(r"<=", body):
        note = "“at most” became “under”."
    report.add("checks", item, "changed" if note else "preserved", source, result, note)


_CAPTURE_FROM = {
    "json": "JSON field {}.",
    "header": "response header {}.",
    "cookie": "cookie {}.",
    "regex": "the body with /{}/.",
}


def _request_source(item: Request) -> str:
    call = {"DELETE": "del"}.get(item.method, item.method.lower())
    if call not in ("get", "post", "put", "patch", "del", "head", "options"):
        return f"http.request('{item.method}', '{item.url}')"
    return f"http.{call}('{item.url}')"


def _seconds_range(low: float, high: float) -> str:
    return f"{low:g} s" if low == high else f"{low:g}–{high:g} s"


def _profile_text(profile: LoadProfile) -> str:
    executor = profile.executor
    try:
        total = _seconds_text(int(profile.total_seconds or 0))
    except (TypeError, ValueError):
        total = "?"
    if profile.arrival_rate:
        return f"{executor}: {profile.arrival_rate} iterations/s for {total}, up to {profile.peak_users} users."
    return f"{executor}: peak {profile.peak_users} user{'s' if profile.peak_users != 1 else ''}, {total} in total."


_PROTOCOLS = {
    "k6/ws": "WebSocket",
    "k6/experimental/websockets": "WebSocket",
    "k6/websockets": "WebSocket",
    "k6/net/grpc": "gRPC",
    "k6/browser": "Browser",
    "k6/experimental/browser": "Browser",
    "k6/experimental/redis": "Redis",
    "k6/experimental/streams": "Streams",
}
_HANDLED_MODULES = {"k6", "k6/http", "k6/metrics", "k6/data"}
_HANDLED_OPTIONS = {"stages", "vus", "duration", "iterations", "scenarios", "thresholds", "insecureSkipTLSVerify"}
_RUNTIME_MODULES = {
    "k6/crypto": "Values computed with k6/crypto (signatures, hashes) are not reproduced.",
    "k6/encoding": "Values computed with k6/encoding are not reproduced.",
    "k6/execution": "Logic that reads k6/execution (VU, iteration, scenario) is not reproduced.",
    "k6/html": "HTML parsing is not reproduced.",
}


def _script_rows(report: FidelityReport, script: str, src: str, parsed: ParsedScript, load: LoadInfo) -> None:
    """Rows for constructs found anywhere in the script: modules, data, metrics, lifecycle."""
    for module in dict.fromkeys(re.findall(r"""(?:\bfrom\s+|\brequire\(\s*|\bimport\s+)(['"])([^'"]+)\1""", src)):
        name = module[1]
        if name in _PROTOCOLS or name.startswith("k6/x/"):
            kind = _PROTOCOLS.get(name, f"Extension {name}")
            report.add(
                "other",
                f"{kind} traffic",
                "unsupported",
                f"import … from '{name}'",
                "Not in the plan; only HTTP requests are migrated.",
                "PerfAgent plans describe HTTP journeys.",
            )
        elif name in _RUNTIME_MODULES:
            report.add(
                "other", name, "unsupported", f"import … from '{name}'", "Not reproduced.", _RUNTIME_MODULES[name]
            )
        elif name.startswith(("http://", "https://")) and not re.search(r"k6-utils|papaparse", name):
            report.add(
                "other",
                name.rsplit("/", 1)[-1],
                "unsupported",
                f"import … from '{name}'",
                "Not reproduced.",
                "Remote helper libraries are not migrated.",
            )
    # data files
    files = list(dict.fromkeys(m.group(2) for m in re.finditer(r"""(?<![\w$.])open\(\s*(['"`])([^'"`]+)\1""", src)))
    shared = list(dict.fromkeys(re.findall(r"""new\s+SharedArray\(\s*['"`]([^'"`]+)""", src)))
    for name in files or shared or (["data file"] if re.search(r"\bSharedArray\b|(?<![\w$.])open\s*\(", src) else []):
        how = "SharedArray" if re.search(r"\bSharedArray\b", src) else "open()"
        report.add(
            "data",
            name,
            "unsupported",
            f"{how} reads {name}",
            "No data file attached; upload it in Review and use its columns as ${column}.",
            "The file itself is not part of the script, so PerfAgent cannot copy its rows.",
        )
    envs = sorted({name for name in re.findall(r"__ENV\.([A-Za-z_]\w*)", src) if not name.startswith("PERFAGENT_")})
    if envs:
        report.add(
            "data",
            "Environment variables",
            "changed",
            "__ENV." + ", __ENV.".join(envs),
            "Defaults written in the script are used; values without one become ${NAME} placeholders.",
            "Give each placeholder a value in Review or the environment before running.",
        )
    if any(re.search(r"(?<![\w$])__(?:VU|ITER)\b", line) and "console." not in line for line in src.splitlines()):
        report.add(
            "data",
            "__VU / __ITER",
            "unsupported",
            "Values derived from the VU or iteration number",
            "Not reproduced.",
            "Use a data file row mode (sequential or unique) for per-user values.",
        )
    # custom metrics
    for kind, name in re.findall(r"""new\s+(Trend|Counter|Rate|Gauge)\(\s*['"`]([^'"`]+)""", src):
        if kind == "Rate" and name == "errors":
            report.add(
                "other",
                f"Custom {kind} '{name}'",
                "changed",
                f"new {kind}('{name}')",
                "The plan's error rate (failed requests and checks).",
                "PerfAgent records its own error rate.",
            )
        else:
            report.add(
                "other",
                f"Custom {kind} '{name}'",
                "unsupported",
                f"new {kind}('{name}')",
                "Not recorded.",
                "Custom metrics and anything added to them are not migrated.",
            )
    # lifecycle
    names = {fn.name for fn in parsed.functions}
    for life, what in (("setup", "runs once before the test"), ("teardown", "runs once after the test")):
        if life in names:
            calls = [item for kind, item in flatten(parsed, life) if kind == "request"]
            report.add(
                "setup",
                f"{life}()",
                "unsupported",
                f"{life}() {what}" + (f" and sends {len(calls)} request(s)" if calls else ""),
                "Not in the plan.",
                (
                    "Add a login step to a journey if each user needs it."
                    if life == "setup"
                    else "Clean-up after the run is not migrated."
                ),
            )
    if "handleSummary" in names:
        report.add(
            "setup",
            "handleSummary()",
            "changed",
            "handleSummary() writes a custom end-of-test summary",
            "PerfAgent writes its own report and summary.",
            "",
        )
    if parsed.batch_calls:
        report.add(
            "requests",
            "http.batch / async requests",
            "unsupported",
            f"{parsed.batch_calls} http.batch or async call(s)",
            "Not converted.",
            "Add those requests as steps in Review; they would run one after another.",
        )
    captured = {c.var for r in parsed.requests for c in r.captures}
    for excerpt, reason, *subject in parsed.loose_checks:
        var = re.split(r"[.\[]", subject[0])[-1] if subject else ""
        if var in captured and re.search(r"!==?\s*(?:undefined|null|'')", excerpt):
            report.add(
                "checks",
                f"check({subject[0]})",
                "preserved",
                excerpt,
                f"The plan checks that ${{{var}}} was captured.",
                "",
            )
        else:
            report.add("checks", "check()", "unsupported", excerpt, "Not converted.", reason)
    for excerpt, reason in parsed.loose_captures:
        report.add("correlation", "Captured value", "unsupported", excerpt, "Not converted.", reason)
    think_helper = (
        any(kind == "sleep" for items in parsed.events.values() for kind, _ in items) and "perfagentThink" in names
    )
    for excerpt, owner in parsed.unread_sleeps:
        if owner == "perfagentThink" and think_helper:
            continue  # PerfAgent's own pause helper: its calls were read as think time
        report.add(
            "pacing",
            f"Pause in {owner or 'script'}",
            "unsupported",
            excerpt,
            "Not converted.",
            "The pause length is computed at run time.",
        )
    # options the plan does not represent
    options = parsed.options or {}
    for key in options:
        if key not in _HANDLED_OPTIONS:
            report.add(
                "other",
                f"options.{key}",
                "unsupported",
                f"{key}: {_excerpt(_text(options[key]), 60)}",
                "Not carried over.",
                "The plan has no setting for this option.",
            )
    if options.get("insecureSkipTLSVerify") is True:
        report.add(
            "other",
            "options.insecureSkipTLSVerify",
            "preserved",
            "insecureSkipTLSVerify: true",
            "TLS certificates are not verified.",
            "",
        )
    scenarios = options.get("scenarios") if isinstance(options.get("scenarios"), dict) else {}
    for key, config in scenarios.items():
        if not isinstance(config, dict):
            continue
        for setting in ("startTime", "gracefulRampDown", "env", "tags"):
            if setting in config:
                report.add(
                    "load",
                    f"Scenario {key}: {setting}",
                    "unsupported",
                    f"{setting}: {_excerpt(_text(config[setting]), 60)}",
                    "Not carried over.",
                    "All journeys start together and stop with the test.",
                )


def extract_plan_report(
    script: str, *, target_base_url: str = "", test_name: str = "", fallback_target: str = ""
) -> tuple[LoadModel, list[str], list[dict]]:
    """Like extract_plan, plus a migration fidelity report (see FidelityReport)."""
    reset = _COMPUTED.set({})
    try:
        return _extract_plan_report(
            script, target_base_url=target_base_url, test_name=test_name, fallback_target=fallback_target
        )
    finally:
        _COMPUTED.reset(reset)


def _extract_plan_report(
    script: str, *, target_base_url: str, test_name: str, fallback_target: str
) -> tuple[LoadModel, list[str], list[dict]]:
    parsed = parse_script(script)
    src = strip_comments(script)
    report = FidelityReport()
    warnings = list(parsed.notes)
    if parsed.batch_calls:
        warnings.append(
            f"{parsed.batch_calls} http.batch or async call(s) were not converted; add those requests as steps."
        )

    load_start = len(warnings)
    load = read_load(parsed.options, warnings)
    load_notes = warnings[load_start:]
    origins = Counter(_split_url(r.url)[0] for r in parsed.requests if _split_url(r.url)[0])
    script_target = origins.most_common(1)[0][0] if origins else ""
    env_bases = {_split_url(r.url)[2] for r in parsed.requests} - {""}
    target = target_base_url.strip().rstrip("/") or script_target
    if not target and fallback_target.startswith(("http://", "https://")):
        target = fallback_target.rstrip("/")
        warnings.append(
            f"The script does not name the host it tests; the plan uses the test's saved target "
            f"{target}. Check it in Review."
        )
    if not target:
        target = "http://localhost"
        warnings.append(
            "The script does not say which host it tests"
            + (f" (it reads {', '.join(sorted(env_bases))} at run time)" if env_bases else "")
            + "; the target is set to http://localhost. Change it in Review."
        )
    elif target_base_url and script_target and target_base_url.rstrip("/") != script_target:
        warnings.append(f"The script calls {script_target}; the plan targets {target} as you asked.")
    if len(origins) > 1:
        others = [origin for origin in origins if origin != script_target]
        warnings.append("Requests to other hosts were left out (a plan tests one host): " + ", ".join(others) + ".")

    header_start = len(warnings)
    headers = _common_headers(parsed, script_target, warnings)
    headers_unread = len(warnings) > header_start
    reported: set[int] = set()
    tagged_steps: list[tuple[str, Step]] = []

    def report_left_out(item: Request, path: str, reason: str) -> None:
        if id(item) in reported:
            return
        reported.add(id(item))
        name = _step_name(item, path)
        report.add("requests", name, "unsupported", _request_source(item), "Not in the plan.", reason)
        for label, code, _ in item.check_log:
            _check_row(report, name, label, code, None, left_out="Its request is not in the plan.")
        for var, (excerpt, _) in item.capture_src.items():
            report.add(
                "correlation",
                f"{name}: {var}",
                "unsupported",
                excerpt,
                "Not captured.",
                "Its request is not in the plan; later uses of ${" + var + "} need another source.",
            )

    def report_step(item: Request, step: Step) -> None:
        if id(item) in reported:
            return
        reported.add(id(item))
        source = _request_source(item)
        changes = []
        if item.body_note:
            changes.append(f"It sends {item.body_note}.")
        if "__unread__" in item.headers:
            changes.append("Its headers are built at run time and were not carried over.")
        computed = _COMPUTED.get() or {}
        sent = step.path + json.dumps(step.body) + (step.raw_body or "") + json.dumps(step.query_params)
        for name in dict.fromkeys(re.findall(r"\$\{([A-Za-z_]\w*)\}", sent)):
            if name in computed:
                changes.append(
                    f"It sends ${{{name}}} in place of the JavaScript `{_excerpt(computed[name], 60)}`; "
                    "replace it with a generated value or a capture in Review."
                )
        result = f"Step {step.method.value} {step.path}"
        report.add("requests", step.name, "changed" if changes else "preserved", source, result, " ".join(changes))
        for label, code, assertion in item.check_log:
            _check_row(report, step.name, label, code, assertion)
        for capture in step.extract:
            excerpt, approximated = item.capture_src.get(capture.var, (f"{capture.var} = …", False))
            report.add(
                "correlation",
                f"{step.name}: {capture.var}",
                "changed" if approximated else "preserved",
                excerpt,
                f"Captures ${{{capture.var}}} from " + _CAPTURE_FROM[capture.source].format(capture.path),
                "findBetween() became an equivalent regular expression." if approximated else "",
            )

    def steps_for(function: str) -> tuple[list[Step], list[tuple[float, float]]]:
        items = flatten(parsed, function)
        steps, pauses = [], []
        by_step = {}
        preceding_step = None
        exact = True
        for kind, item in items:
            if kind == "sleep":
                pauses.append(item)
                if preceding_step is None or preceding_step in by_step:
                    exact = False
                else:
                    by_step[preceding_step] = item
                continue
            preceding_step = None
            origin, path, _ = _split_url(item.url)
            if origin and script_target and origin != script_target:
                report_left_out(item, path, f"It calls another host ({origin}); a plan tests one host.")
                continue
            if item.method not in HttpMethod.__members__:
                warnings.append(f"{item.method} {path} was left out; plans support GET, POST, PUT, PATCH and DELETE.")
                report_left_out(item, path, f"Plans do not support the {item.method} method.")
                continue
            try:
                step = Step(
                    name=_step_name(item, path),
                    method=item.method,
                    path=path,
                    body=item.body if item.method != "GET" else None,
                    headers={
                        k: v
                        for k, v in item.headers.items()
                        if k != "__unread__" and k.lower() != "content-type" and headers.get(k) != v
                    },
                    extract=item.captures,
                    assertions=item.checks,
                )
            except ValidationError:
                warnings.append(f"{item.method} {path} could not be read as a request and was left out.")
                report_left_out(item, path, "The request could not be read.")
                continue
            if item.body_note:
                warnings.append(f"Step '{step.name}' sends {item.body_note}; check its body in Review.")
            if item.unread_checks:
                warnings.append(
                    f"Step '{step.name}': checks not converted ({', '.join(item.unread_checks[:4])}); "
                    "add them in Review."
                )
            preceding_step = len(steps)
            steps.append(step)
            if item.name:
                tagged_steps.append((item.name, step))
            report_step(item, step)
        if pauses and exact:
            for index, step in enumerate(steps):
                low, high = by_step.get(index, (0, 0))
                step.think_time = ThinkTime(min_seconds=low, max_seconds=high)
        return steps, pauses

    def think(pauses) -> ThinkTime:
        if not pauses:
            return ThinkTime(min_seconds=0, max_seconds=0)
        low = min(p[0] for p in pauses)
        high = max(p[1] for p in pauses)
        return ThinkTime(min_seconds=max(0.0, low), max_seconds=max(low, high))

    def report_pacing(name: str, steps: list[Step], pauses: list, think_time: ThinkTime) -> None:
        if not pauses:
            report.add(
                "pacing", f"{name}: think time", "preserved", "No sleep() between requests", "No think time.", ""
            )
            return
        source = f"{len(pauses)} pause(s) per iteration: " + ", ".join(
            dict.fromkeys(_seconds_range(lo, hi) for lo, hi in pauses)
        )
        result = f"{_seconds_range(think_time.min_seconds, think_time.max_seconds)} after each of {len(steps)} step(s)."
        if all(step.think_time is not None for step in steps):
            result = ", ".join(
                f"{step.name}: {_seconds_range(step.think_time.min_seconds, step.think_time.max_seconds)}"
                for step in steps
            )
            trailing = load.executor.endswith("arrival-rate") and steps[-1].think_time.max_seconds > 0
            report.add(
                "pacing",
                f"{name}: think time",
                "changed" if trailing else "preserved",
                source,
                result,
                "The generated arrival-rate workload omits the final pause." if trailing else "",
            )
            # A uniform journey pause remains editable as a single journey setting.
            if all(step.think_time == think_time for step in steps):
                for step in steps:
                    step.think_time = None
        else:
            planned = len(steps) * (think_time.min_seconds + think_time.max_seconds) / 2
            scripted = sum((lo + hi) / 2 for lo, hi in pauses)
            if abs(planned - scripted) <= 0.1 * max(scripted, 0.1):
                note = (
                    "The plan pauses a random time after every step instead of where the script paused; "
                    f"think time per iteration stays about {scripted:g} s."
                )
            else:
                note = (
                    "The plan pauses after every step, not where the script paused: about "
                    f"{planned:g} s of think time per iteration instead of {scripted:g} s, which "
                    "changes how many iterations each user completes."
                )
            report.add("pacing", f"{name}: think time", "changed", source, result, note)

    journeys: list[tuple[str, str, float]] = []  # (journey name, function, weight)
    if load.scenario_execs:
        for key, (function, peak) in load.scenario_execs.items():
            journeys.append((_group_name(script, parsed, function) or key, function, float(peak)))
    elif any(fn.name == "default" for fn in parsed.functions):
        journeys.append(("Main journey", "default", 1.0))

    scenarios: list[Scenario] = []
    functions_of: dict[str, str] = {}  # plan journey name -> script function
    for name, function, weight in journeys:
        steps, pauses = steps_for(function)
        if not steps:
            warnings.append(f"Scenario '{name}' has no requests PerfAgent could read; it was left out.")
            report.add(
                "journeys",
                name,
                "unsupported",
                f"Function {function}()",
                "Not in the plan.",
                "It has no HTTP requests PerfAgent could read.",
            )
            continue
        _dedupe_names(steps)
        scenario = Scenario(name=name[:120], weight=weight, steps=steps, think_time=think(pauses))
        scenarios.append(scenario)
        functions_of[scenario.name] = function
        report_pacing(scenario.name, steps, pauses, scenario.think_time)
    if not scenarios:
        # No recognisable entry point: one journey with every request in file order.
        loose = [
            r
            for r in parsed.requests
            if (_innermost(parsed.functions, r.pos) or Function("", 0, 0)).name
            not in ("setup", "teardown", "handleSummary")
        ]
        parsed.events["__all__"] = [("request", r) for r in loose]
        steps, pauses = steps_for("__all__")
        if steps:
            _dedupe_names(steps)
            scenarios.append(Scenario(name="Main journey", steps=steps, think_time=think(pauses)))
            report.add(
                "journeys",
                "Main journey",
                "changed",
                "No default function or scenario was found",
                "One journey with every request in file order.",
                "Check the order of steps in Review.",
            )
            report_pacing("Main journey", steps, pauses, scenarios[0].think_time)
    if len(scenarios) == 1:
        scenarios[0].weight = 1.0  # one journey takes all the traffic
    if not scenarios:
        raise K6ParseError(
            "No HTTP requests were found that PerfAgent can turn into steps. "
            "The script needs http.get, http.post (or similar) calls with a readable URL."
        )
    if any(fn.name == "setup" for fn in parsed.functions) and parsed.events.get("setup"):
        warnings.append(
            "setup() requests run once before the test (often a login); they are not in the plan. "
            "Add a login step to a journey if each user needs it."
        )

    # journeys and groups
    if load.scenario_execs and len(scenarios) > 1:
        report.add(
            "journeys",
            "k6 scenarios",
            "changed",
            f"{len(load.scenario_execs)} scenarios, each with its own executor",
            "Journeys share one load profile; users are split by weight ("
            + ", ".join(f"{sc.name} {sc.weight:g}" for sc in scenarios)
            + ").",
            "Each k6 scenario ran its own load; check the mix in Review.",
        )
    for scenario in scenarios:
        function = functions_of.get(scenario.name, "")
        fn = next((f for f in parsed.functions if f.name == function), None)
        labels = (
            list(
                dict.fromkeys(
                    label for _, label in re.findall(r"(?<![\w$.])group\s*\(\s*(['\"`])(.+?)\1", src[fn.start : fn.end])
                )
            )
            if fn
            else []
        )
        if len(labels) == 1 and scenario.name == labels[0]:
            report.add(
                "journeys",
                f"group('{labels[0]}')",
                "preserved",
                f"group('{labels[0]}') in {function}()",
                f"Journey “{scenario.name}”.",
                "",
            )
        elif labels:
            report.add(
                "journeys",
                ", ".join(f"group('{label}')" for label in labels[:4]),
                "changed",
                f"{len(labels)} group(s) in {function}()",
                f"Their requests run in order in journey “{scenario.name}”.",
                "Group names and their group_duration timings are not kept.",
            )
    for request in parsed.requests:
        if id(request) in reported:
            continue
        owner = (_innermost(parsed.functions, request.pos) or Function("", 0, 0)).name
        if owner in ("setup", "teardown", "handleSummary"):
            report_left_out(request, _split_url(request.url)[1], f"It runs in {owner}(), not in a journey.")
        else:
            report_left_out(
                request, _split_url(request.url)[1], f"It is in {owner or 'top-level code'}(), which no journey calls."
            )

    if not load.found:
        warnings.append("No load settings were found; the plan uses 1 user for 30 seconds. Set the load in Review.")
    profile_start = len(warnings)
    profile = _profile(load, warnings)
    load_notes += warnings[profile_start:]
    profile = _graceful_stop(parsed.options, profile, report)
    if load.found:
        report.add(
            "load",
            "Load profile",
            "changed" if load_notes else "preserved",
            load_description(load),
            _profile_text(profile),
            " ".join(load_notes),
        )
    else:
        report.add(
            "load",
            "Load profile",
            "changed",
            load_description(load),
            _profile_text(profile),
            "Set the load you mean to test in Review.",
        )
    tag_counts = Counter(request.name for request in parsed.requests if request.name)
    step_counts = Counter(step.name for scenario in scenarios for step in scenario.steps)
    retained_tags = Counter(tag for tag, _ in tagged_steps)
    endpoint_tags = {
        tag
        for tag, step in tagged_steps
        if step.name == tag and retained_tags[tag] == tag_counts[tag] == step_counts[tag] == 1
    }
    journey_counts = Counter(sc.name for sc in scenarios)
    scenario_names = {}
    for key, (function, _) in load.scenario_execs.items():
        name = (_group_name(script, parsed, function) or key)[:120]
        if (
            journey_counts[name] == 1
            and functions_of.get(name) == function
            and re.fullmatch(r"[^,{}]+", name)
            and name == name.strip()
        ):
            scenario_names[key] = name
    thresholds = plan_thresholds(_threshold_entries(parsed.options), warnings, report, endpoint_tags, scenario_names)
    if re.search(r"\bSharedArray\b|\bopen\s*\(", script):
        warnings.append("The script reads a data file; upload it and attach it in Review so ${column} values resolve.")
    if headers:
        report.add(
            "requests", "Shared headers", "preserved", ", ".join(sorted(headers)), "Sent with every request.", ""
        )
    if headers_unread:
        report.add(
            "requests",
            "Run-time headers",
            "changed",
            "Headers built at run time",
            "Not carried over.",
            "Add them in Review.",
        )
    _script_rows(report, script, src, parsed, load)
    model = LoadModel(
        test_name=test_name.strip()[:120],
        target_base_url=target,
        scenarios=scenarios,
        load_profile=profile,
        thresholds=thresholds,
        headers=headers,
        insecure_tls=bool((parsed.options or {}).get("insecureSkipTLSVerify") is True),
    )
    return model, list(dict.fromkeys(warnings)), report.sorted_rows()


def extract_plan(
    script: str, *, target_base_url: str = "", test_name: str = "", fallback_target: str = ""
) -> tuple[LoadModel, list[str]]:
    """A draft LoadModel from a k6 script, plus warnings about what still needs review."""
    model, warnings, _ = extract_plan_report(
        script, target_base_url=target_base_url, test_name=test_name, fallback_target=fallback_target
    )
    return model, warnings


def _stop_seconds(value) -> int | None:
    if value in (0, "0", "0s"):
        return 0
    return duration_seconds(value)


def _graceful_stop(options: dict | None, profile: LoadProfile, report: FidelityReport) -> LoadProfile:
    """Carry k6's gracefulStop over to the plan (one value for every journey)."""
    scenarios = (options or {}).get("scenarios")
    values = {
        key: config.get("gracefulStop")
        for key, config in (scenarios.items() if isinstance(scenarios, dict) else [])
        if isinstance(config, dict) and "gracefulStop" in config
    }
    if not values:
        return profile
    seconds = {key: _stop_seconds(value) for key, value in values.items()}
    readable = [s for s in seconds.values() if s is not None and 0 <= s <= 3600]
    source = ", ".join(f"{key}: {_text(value)}" for key, value in values.items())
    if not readable:
        report.add(
            "load", "gracefulStop", "unsupported", source, "The plan keeps its default.", "The value could not be read."
        )
        return profile
    chosen = max(readable)
    exact = len(set(seconds.values())) == 1
    report.add(
        "load",
        "gracefulStop",
        "preserved" if exact else "changed",
        source,
        f"Iterations get {chosen} s to finish when the test stops.",
        "" if exact else "The plan uses one graceful stop for every journey (the longest).",
    )
    return profile.model_copy(update={"graceful_stop_seconds": chosen})


def _group_name(script: str, parsed: ParsedScript, function: str) -> str:
    """The single group() label inside a function, which reads better than a scenario key."""
    fn = next((f for f in parsed.functions if f.name == function), None)
    if fn is None:
        return ""
    names = set(re.findall(r"(?<![\w$.])group\s*\(\s*(['\"`])(.+?)\1", strip_comments(script)[fn.start : fn.end]))
    labels = {label for _, label in names}
    return labels.pop()[:120] if len(labels) == 1 else ""


def _dedupe_names(steps: list[Step]) -> None:
    seen: dict[str, int] = {}
    for step in steps:
        key = step.name.strip().lower()
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            step.name = f"{step.name} ({seen[key]})"[:80]


def _profile(load: LoadInfo, warnings: list[str]) -> LoadProfile:
    try:
        if load.executor == "ramping-vus" and load.stages:
            stages = [Stage(duration_seconds=s, target_users=t) for s, t in load.stages]
            if not any(stage.target_users for stage in stages):
                warnings.append("Every stage targets 0 users; the plan keeps the shape but no user would run.")
            return LoadProfile(stages=stages, start_users=load.start_vus)
        if load.executor == "constant-arrival-rate" and load.rate:
            if load.time_unit != 1:
                warnings.append(
                    f"The script starts {load.rate} iterations every {load.time_unit}s; "
                    "the plan uses iterations per second, so check the rate."
                )
            vus = load.pre_allocated or load.vus or 10
            return LoadProfile(
                stages=[Stage(duration_seconds=load.duration or 60, target_users=vus)],
                arrival_rate=max(1, round(load.rate / load.time_unit)) if load.time_unit else load.rate,
                pre_allocated_vus=vus,
            )
        if load.executor == "ramping-arrival-rate" and load.rate_stages:
            vus = load.pre_allocated or load.vus or 10
            total = sum(s for s, _ in load.rate_stages)
            return LoadProfile(
                stages=[Stage(duration_seconds=total, target_users=vus)],
                executor_options=ExecutorOptions(
                    executor="ramping-arrival-rate",
                    start_rate=load.start_rate,
                    rate_stages=[RateStage(duration_seconds=s, target_rate=t) for s, t in load.rate_stages],
                ),
            )
        if load.executor in ("shared-iterations", "per-vu-iterations") and load.iterations:
            vus = load.vus or 1
            return LoadProfile(
                stages=[Stage(duration_seconds=load.duration or 600, target_users=vus)],
                executor_options=ExecutorOptions(executor=load.executor, iterations=load.iterations),
            )
        if load.executor == "constant-vus" or (load.vus and load.duration):
            return LoadProfile(
                stages=[Stage(duration_seconds=load.duration or 30, target_users=load.vus or 1)],
                executor_options=ExecutorOptions(executor="constant-vus"),
            )
        if load.found:
            warnings.append(
                f"The {load.executor} executor could not be converted; the plan ramps to "
                f"{load.peak} users. Check the load in Review."
            )
            return LoadProfile(stages=[Stage(duration_seconds=load.total or 60, target_users=load.peak)])
    except (ValidationError, ValueError) as exc:
        warnings.append(
            f"The load settings could not be used as they are ({_first_error(exc)}); "
            "the plan uses 1 user for 30 seconds. Set the load in Review."
        )
    return LoadProfile(stages=[Stage(duration_seconds=30, target_users=1)])


def _first_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return exc.errors()[0].get("msg", "invalid")
    return str(exc)


def k_in(headers: dict, key: str, value: str) -> bool:
    return headers.get(key) == value


def _common_headers(parsed: ParsedScript, target: str, warnings: list[str]) -> dict[str, str]:
    """Headers every request sends become plan headers; others are reported."""
    relevant = [
        r
        for r in parsed.requests
        if r.method in HttpMethod.__members__ and (not target or _split_url(r.url)[0] in ("", target))
    ]
    if not relevant:
        return {}
    if any("__unread__" in r.headers for r in relevant):
        warnings.append("Some request headers are built at run time and were not carried over; add them in Review.")
    sets = [{k: v for k, v in r.headers.items() if k.lower() != "content-type" and k != "__unread__"} for r in relevant]
    common = {}
    for key, value in {k: v for s in sets for k, v in s.items()}.items():
        first = next(i for i, s in enumerate(sets) if k_in(s, key, value))
        if all(k_in(s, key, value) for s in sets[first:]) and (first == 0 or "${" in value):
            common[key] = value
    return common


__all__ = [
    "K6ParseError",
    "FIDELITY_AREAS",
    "FIDELITY_STATUSES",
    "FidelityReport",
    "explain_script",
    "extract_plan",
    "extract_plan_report",
    "fidelity_summary",
    "parse_script",
    "duration_seconds",
    "threshold_meaning",
    "sleep_range",
    "read_js",
    "strip_comments",
]
