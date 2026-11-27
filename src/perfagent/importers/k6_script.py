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
from dataclasses import dataclass, field, replace
from urllib.parse import urlsplit

from pydantic import ValidationError

from perfagent.contracts.load_model import (
    Assertion, ExecutorOptions, Extract, HttpMethod, LoadModel, LoadProfile, RateStage,
    Scenario, Stage, Step, ThinkTime, Threshold,
)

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


RETURNS = "\0returns:"   # consts key prefix: the object literal a helper function returns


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
            raw = self.s[self.i + 1:end - 1]
            self.i = end
            return _unescape(raw)
        if ch == "`":
            end = _skip_template(self.s, self.i)
            raw = self.s[self.i + 1:end - 1]
            self.i = end
            return self.template(raw)
        if ch == "(":
            end = matching(self.s, self.i)
            inner = JsReader(self.s[self.i + 1:end], self.consts)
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
        raise JsSyntax(f"cannot read {self.s[self.i:self.i + 20]!r}")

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
                key = self.s[self.i + 1:end].strip().strip("'\"`")
                chain.append(key)
                self.i = end + 1
            elif self.s.startswith("(", self.i):
                end = matching(self.s, self.i)
                args = self.s[self.i + 1:end]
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
                inner = raw[i + 2:end]
                try:
                    value = JsReader(inner, self.consts).expr()
                except JsSyntax:
                    value = Unknown(_var_name(re.findall(r"[A-Za-z_]\w*", inner) or ["value"]))
                out.append(_text(value))
                i = end + 1
            else:
                out.append(raw[i])
                i += 1
        return _unescape("".join(out))

    def obj(self) -> dict:
        end = matching(self.s, self.i)
        body = self.s[self.i + 1:end]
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
            key = key_match.group(2) if key_match.group(2) is not None else (
                key_match.group(3) or key_match.group(4) or key_match.group(5))
            key = key.strip("'\"`")
            rest = entry[key_match.end():]
            if key_match.group(6) is None:
                if re.match(r"\s*\(", rest):
                    result[key] = Unknown(key)          # method shorthand: foo() {...}
                    continue
                result[key] = JsReader(key, self.consts).expr()   # shorthand {token}
                continue
            if re.match(r"\s*(?:async\s+)?(?:function\b|\(?[\w\s,]*\)?\s*=>)", rest):
                result[key] = Unknown(key)
                continue
            reader = JsReader(rest, self.consts)
            result[key] = reader.expr()
        return result

    def arr(self) -> list:
        end = matching(self.s, self.i)
        body = self.s[self.i + 1:end]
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
    events: dict            # function name -> ordered list of ("request", Request) / ("call", name) / ("sleep", (a, b))
    notes: list[str]
    batch_calls: int = 0


_REQUEST = re.compile(r"\bhttp\s*\.\s*(get|post|put|patch|del|delete|head|options|request|batch|asyncRequest)\s*\(")
_CONST = re.compile(r"(?<![\w$.])(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*")
_FUNCS = [
    re.compile(r"export\s+default\s+(?:async\s+)?function\s*([A-Za-z_$][\w$]*)?\s*\("),
    re.compile(r"export\s+default\s+(?:async\s*)?\(([^)]*)\)\s*=>\s*(?=\{)"),
    re.compile(r"(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\("),
    re.compile(r"(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?"
               r"(?:function\s*[\w$]*\s*\(|\([^)]*\)\s*=>\s*(?=\{)|[A-Za-z_$][\w$]*\s*=>\s*(?=\{))"),
]
_HTTP_METHODS = {"get": "GET", "post": "POST", "put": "PUT", "patch": "PATCH", "del": "DELETE",
                 "delete": "DELETE", "head": "HEAD", "options": "OPTIONS"}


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
            elif depth == 0 and (ch == ";" or (ch == "\n" and not src[start:i].rstrip().endswith(("+", "||", "??", "=")))):
                break
            i += 1
        text = src[start:i]
        if re.match(r"\s*(?:async\s+)?(?:function\b|\(?[\w\s,]*\)?\s*=>|new\s|http\.|open\(|JSON\.parse|SharedArray)", text):
            continue
        try:
            value = JsReader(text, scope.at(match.start())).expr()
        except (JsSyntax, RecursionError, IndexError):
            value = Unknown(match.group(1))
        if isinstance(value, Unknown) and not value.env:
            value = Unknown(match.group(1))     # a run-time value: refer to it by its own name
        scope.decls.append((match.start(), match.group(1), value))
    return scope


def _call_args(src: str, open_paren: int) -> tuple[list[str], int]:
    close = matching(src, open_paren)
    return split_args(src[open_paren + 1:close]), close


def _assigned_var(src: str, pos: int) -> str:
    before = src[max(0, pos - 120):pos]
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
            url_arg, body_arg, params_arg = args[1], (args[2] if len(args) > 2 else None), (args[3] if len(args) > 3 else None)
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


def _parse_checks(src: str, consts: dict, requests: list[Request]) -> list[tuple[int, int]]:
    """Attach check() conditions to the request they test. Returns the check call spans."""
    spans = []
    for match in _CHECK_CALL.finditer(src):
        args, close = _call_args(src, match.end() - 1)
        spans.append((match.start(), close))
        if len(args) < 2 or not args[1].lstrip().startswith("{"):
            continue
        subject = args[0].strip()
        if not re.fullmatch(r"[A-Za-z_$][\w$]*", subject):
            continue        # a check on a captured value, not on a response
        target = _request_before(requests, match.start(), subject)
        if target is None:
            continue
        body = args[1].strip()
        entries = split_args(body[1:matching(body, 0)])
        for entry in entries:
            key_match = re.match(r"""\s*(['"`])(.*?)\1\s*:\s*(.*)""", entry, re.S) or \
                re.match(r"""\s*([A-Za-z_$][\w$]*)()\s*:\s*(.*)""", entry, re.S)
            if not key_match:
                continue
            label, code = key_match.group(2) or key_match.group(1), key_match.group(3)
            assertion = _assertion_from(code)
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
        compare = re.search(r"(===|==|!==|!=)\s*(['\"`]?)([^'\"`\s)&|;]+)\2", code[code.find("json"):])
        if compare and compare.group(3) not in ("undefined", "null"):
            return Assertion(kind="json_path", op="eq" if compare.group(1) in ("===", "==") else "ne",
                             path=path, value=compare.group(3))
        greater = re.search(r"\)\s*(>|<)\s*(-?\d+(?:\.\d+)?)", code[code.find("json"):])
        if greater:
            return Assertion(kind="json_path", op="gt" if greater.group(1) == ">" else "lt",
                             path=path, value=greater.group(2))
        return Assertion(kind="json_path", op="exists", path=path)
    return None


_CAPTURE_JSON = re.compile(
    r"(?:(?:const|let|var)\s+)?([A-Za-z_$][\w$.]*)\s*=\s*([A-Za-z_$][\w$]*)\s*\.\s*json\(\s*(?:(['\"`])([^'\"`]*)\3)?\s*\)"
    r"((?:\.[A-Za-z_$][\w$]*|\[\d+\])*)")
_CAPTURE_HEADER = re.compile(
    r"(?:(?:const|let|var)\s+)?([A-Za-z_$][\w$.]*)\s*=\s*([A-Za-z_$][\w$]*)\s*\.\s*(headers|cookies)\s*\[\s*(['\"`])([^'\"`]+)\4\s*\]")


def _parse_captures(src: str, requests: list[Request], skip: list[tuple[int, int]]) -> None:
    def inside_check(pos):
        return any(start <= pos <= end for start, end in skip)

    for match in _CAPTURE_JSON.finditer(src):
        if inside_check(match.start()):
            continue
        var = match.group(1).split(".")[-1]
        path = (match.group(4) or "") + match.group(5)
        path = path.lstrip(".").replace("][", "].[")
        if not path or not var.isidentifier():
            continue
        target = _request_before(requests, match.start(), match.group(2))
        if target is not None and not any(c.var == var for c in target.captures):
            target.captures.append(Extract(var=var, source="json", path=path))
    for match in _CAPTURE_HEADER.finditer(src):
        if inside_check(match.start()):
            continue
        var = match.group(1).split(".")[-1]
        if not var.isidentifier():
            continue
        target = _request_before(requests, match.start(), match.group(2))
        if target is not None and not any(c.var == var for c in target.captures):
            source = "header" if match.group(3) == "headers" else "cookie"
            target.captures.append(Extract(var=var, source=source, path=match.group(5)))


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
        returned = re.fullmatch(r"\s*return\s*(\{.*\})\s*;?\s*", src[fn.start + 1:fn.end], re.S)
        if returned:
            base[RETURNS + fn.name] = returned.group(1)
    scope = _consts(src, base)
    options = None
    options_match = re.search(r"export\s+(?:const|let|var)\s+options\s*=\s*\{", src)
    if options_match:
        brace = options_match.end() - 1
        try:
            options = JsReader(src[brace:matching(src, brace) + 1], scope.at(options_match.start())).expr()
        except (JsSyntax, RecursionError, IndexError):
            notes.append("The options block could not be read; set the load and pass rules in Review.")
    consts = scope.at(len(src))
    requests, batch = _parse_requests(src, scope, notes)
    spans = _parse_checks(src, consts, requests)
    _parse_captures(src, requests, spans)
    # A helper that returns res.json('token') captures into the caller's variable.
    helper_returns: dict[str, tuple[Request, str]] = {}
    for fn in functions:
        body = src[fn.start:fn.end]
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
        args, _ = _call_args(src, match.end() - 1)
        if args:
            pause = sleep_range(args[0], scope.at(match.start()))
            if pause:
                events.setdefault(owner.name if owner else "", []).append((match.start(), "sleep", pause))
    for name in function_names:
        for match in re.finditer(r"(?<![\w$.])" + re.escape(name) + r"\s*\(", src):
            owner = _innermost(functions, match.start())
            if owner is None or owner.name == name:
                continue
            if re.search(r"function\s+$", src[max(0, match.start() - 30):match.start()]):
                continue
            events[owner.name].append((match.start(), "call", name))
            assigned = _assigned_var(src, match.start())
            if name in helper_returns and assigned.isidentifier():
                request, path = helper_returns[name]
                if not any(c.var == assigned for c in request.captures):
                    request.captures.append(Extract(var=assigned, source="json", path=path))
    ordered = {name: [(kind, item) for _, kind, item in sorted(items, key=lambda e: e[0])]
               for name, items in events.items()}
    return ParsedScript(requests, functions, consts, options if isinstance(options, dict) else None,
                        ordered, notes, batch)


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
        return max(1, round(value / 1000))     # k6 reads bare numbers as milliseconds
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
    stages: list = field(default_factory=list)       # [(seconds, target)]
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
                notes.append("The script's scenarios use different executors "
                             f"({', '.join(sorted(executors))}); the plan uses {info.executor} for all journeys.")
            shapes = {tuple(s for s, _ in one.stages) for _, _, one in infos}
            if info.executor == "ramping-vus" and len(infos) > 1 and len(shapes) == 1:
                combined = [(seconds, sum(one.stages[i][1] for _, _, one in infos))
                            for i, (seconds, _) in enumerate(info.stages)]
                info.stages = combined
            elif len(infos) > 1 and info.executor in ("ramping-vus", "constant-vus"):
                total_peak = sum(one.peak for _, _, one in infos)
                if info.executor == "constant-vus":
                    info.vus = total_peak
                else:
                    notes.append("The scenarios ramp differently; the plan uses the first scenario's ramp "
                                 "scaled to the combined number of users.")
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
        return f"Keeps {info.vus} virtual user{'s' if info.vus != 1 else ''} busy for {_seconds_text(info.duration or 0)}."
    if info.executor == "constant-arrival-rate":
        unit = f"{info.time_unit}s" if info.time_unit != 1 else "second"
        return (f"Starts {info.rate} iteration{'s' if info.rate != 1 else ''} per {unit} for "
                f"{_seconds_text(info.duration or 0)}, with up to {info.pre_allocated or 'k6 default'} pre-allocated users.")
    if info.executor == "ramping-arrival-rate":
        steps = ", then ".join(f"{_seconds_text(s)} to {t}/s" for s, t in info.rate_stages)
        return f"Ramps the iteration rate from {info.start_rate}/s: {steps}."
    if info.executor in ("shared-iterations", "per-vu-iterations"):
        each = " each" if info.executor == "per-vu-iterations" else " in total"
        return f"Runs {info.iterations} iteration{'s' if info.iterations != 1 else ''}{each} with {info.vus} virtual users."
    return f"Uses the {info.executor} executor."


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
    rules = []
    thresholds = (options or {}).get("thresholds")
    if not isinstance(thresholds, dict):
        return rules
    for metric, conditions in thresholds.items():
        for condition in conditions if isinstance(conditions, list) else [conditions]:
            if isinstance(condition, dict):
                condition = condition.get("threshold")
            if isinstance(condition, str):
                rules.append((str(metric), condition.strip()))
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
        what = {"http_req_duration": "requests finish", "http_req_waiting": "requests wait for the server",
                "iteration_duration": "iterations finish"}[base]
        if pct:
            return f"{float(pct):g}% of {what} in {words} {value:g} ms{scope}."
        label = {"avg": "On average", "med": "The median", "max": "The slowest", "min": "The fastest"}.get(agg, agg)
        return f"{label} {what.split()[0]} take {words} {value:g} ms{scope}."
    if base in ("http_req_failed", "errors") and agg == "rate":
        return f"{words.capitalize()} {value:.0%} of requests fail{scope}."
    if base == "checks" and agg == "rate":
        return f"{words.capitalize()} {value:.0%} of checks pass{scope}."
    return f"{metric} {condition}."


def plan_thresholds(rules: list[tuple[str, str]], notes: list[str]) -> list[Threshold]:
    out: dict[str, Threshold] = {}
    skipped = []
    for metric, condition in rules:
        match = _RULE.match(condition)
        threshold = None
        if match and "{" not in metric:
            agg, pct, op, value = match.group(1), match.group(2), match.group(3), float(match.group(4))
            if op != "==":
                if metric == "http_req_duration":
                    name = (_PERCENTILE_METRICS.get(f"{float(pct):g}") if pct else
                            {"avg": "avg_ms", "med": "median_ms", "max": "max_ms"}.get(agg))
                    if name:
                        threshold = Threshold(metric=name, op=op, value=value)
                elif metric == "checks" and agg == "rate" and 0 <= value <= 1:
                    threshold = Threshold(metric="checks_rate", op=op, value=value)
                elif metric in ("http_req_failed", "errors") and agg == "rate" and 0 <= value <= 1:
                    threshold = Threshold(metric="error_rate", op=op, value=value)
        if threshold is None:
            skipped.append(f"{metric}: {condition}")
        elif threshold.metric not in out:
            out[threshold.metric] = threshold
    if skipped:
        notes.append("These pass rules have no equivalent in the plan yet and were not carried over: "
                     + "; ".join(skipped[:6]) + ("…" if len(skipped) > 6 else "") + ".")
    return list(out.values())


# ----------------------------------------------------------------------------- explain

_PLACEHOLDER_HEAD = re.compile(r"^\$\{([A-Za-z_]\w*)\}")


def _split_url(url: str) -> tuple[str, str, str]:
    """(origin, path, env var used as the base) for a resolved URL string."""
    env = ""
    head = _PLACEHOLDER_HEAD.match(url)
    if head:
        env, url = head.group(1), url[head.end():]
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
        requests.append({"method": request.method, "url": request.url,
                         "name": request.name or f"{request.method} {_split_url(request.url)[1]}",
                         "function": owner.name if owner else None})
    if parsed.batch_calls:
        notes.append(f"{parsed.batch_calls} http.batch or async call(s) send several requests at once; "
                     "they are not listed one by one.")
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
    summary += (f" It has {len(rules)} pass rule{'s' if len(rules) != 1 else ''}." if rules
                else " It has no pass rules, so the run cannot fail on latency or errors.")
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


def extract_plan(script: str, *, target_base_url: str = "", test_name: str = "",
                 fallback_target: str = "") -> tuple[LoadModel, list[str]]:
    """A draft LoadModel from a k6 script, plus warnings about what still needs review."""
    parsed = parse_script(script)
    warnings = list(parsed.notes)
    if parsed.batch_calls:
        warnings.append(f"{parsed.batch_calls} http.batch or async call(s) were not converted; add those requests as steps.")

    load = read_load(parsed.options, warnings)
    origins = Counter(_split_url(r.url)[0] for r in parsed.requests if _split_url(r.url)[0])
    script_target = origins.most_common(1)[0][0] if origins else ""
    env_bases = {_split_url(r.url)[2] for r in parsed.requests} - {""}
    target = target_base_url.strip().rstrip("/") or script_target
    if not target and fallback_target.startswith(("http://", "https://")):
        target = fallback_target.rstrip("/")
        warnings.append(f"The script does not name the host it tests; the plan uses the test's saved target "
                        f"{target}. Check it in Review.")
    if not target:
        target = "http://localhost"
        warnings.append("The script does not say which host it tests"
                        + (f" (it reads {', '.join(sorted(env_bases))} at run time)" if env_bases else "")
                        + "; the target is set to http://localhost. Change it in Review.")
    elif target_base_url and script_target and target_base_url.rstrip("/") != script_target:
        warnings.append(f"The script calls {script_target}; the plan targets {target} as you asked.")
    if len(origins) > 1:
        others = [origin for origin in origins if origin != script_target]
        warnings.append("Requests to other hosts were left out (a plan tests one host): " + ", ".join(others) + ".")

    headers = _common_headers(parsed, script_target, warnings)

    def steps_for(function: str) -> tuple[list[Step], list[tuple[float, float]]]:
        items = flatten(parsed, function)
        steps, pauses = [], []
        for kind, item in items:
            if kind == "sleep":
                pauses.append(item)
                continue
            origin, path, _ = _split_url(item.url)
            if origin and script_target and origin != script_target:
                continue
            if item.method not in HttpMethod.__members__:
                warnings.append(f"{item.method} {path} was left out; plans support GET, POST, PUT, PATCH and DELETE.")
                continue
            try:
                step = Step(name=_step_name(item, path), method=item.method, path=path,
                            body=item.body if item.method != "GET" else None,
                            headers={k:v for k,v in item.headers.items() if k != "__unread__" and k.lower() != "content-type" and headers.get(k) != v},
                            extract=item.captures, assertions=item.checks)
            except ValidationError:
                warnings.append(f"{item.method} {path} could not be read as a request and was left out.")
                continue
            if item.body_note:
                warnings.append(f"Step '{step.name}' sends {item.body_note}; check its body in Review.")
            if item.unread_checks:
                warnings.append(f"Step '{step.name}': checks not converted ({', '.join(item.unread_checks[:4])}); "
                                "add them in Review.")
            steps.append(step)
        return steps, pauses

    def think(pauses) -> ThinkTime:
        if not pauses:
            return ThinkTime(min_seconds=0, max_seconds=0)
        low = min(p[0] for p in pauses)
        high = max(p[1] for p in pauses)
        return ThinkTime(min_seconds=max(0.0, low), max_seconds=max(low, high))

    journeys: list[tuple[str, str, float]] = []    # (journey name, function, weight)
    if load.scenario_execs:
        for key, (function, peak) in load.scenario_execs.items():
            journeys.append((_group_name(script, parsed, function) or key, function, float(peak)))
    elif any(fn.name == "default" for fn in parsed.functions):
        journeys.append(("Main journey", "default", 1.0))

    scenarios: list[Scenario] = []
    for name, function, weight in journeys:
        steps, pauses = steps_for(function)
        if not steps:
            warnings.append(f"Scenario '{name}' has no requests PerfAgent could read; it was left out.")
            continue
        _dedupe_names(steps)
        scenarios.append(Scenario(name=name[:120], weight=weight, steps=steps, think_time=think(pauses)))
    if not scenarios:
        # No recognisable entry point: one journey with every request in file order.
        loose = [r for r in parsed.requests if (_innermost(parsed.functions, r.pos) or Function("", 0, 0)).name
                 not in ("setup", "teardown", "handleSummary")]
        parsed.events["__all__"] = [("request", r) for r in loose]
        steps, pauses = steps_for("__all__")
        if steps:
            _dedupe_names(steps)
            scenarios.append(Scenario(name="Main journey", steps=steps, think_time=think(pauses)))
    if len(scenarios) == 1:
        scenarios[0].weight = 1.0       # one journey takes all the traffic
    if not scenarios:
        raise K6ParseError("No HTTP requests were found that PerfAgent can turn into steps. "
                           "The script needs http.get, http.post (or similar) calls with a readable URL.")
    if any(fn.name == "setup" for fn in parsed.functions) and parsed.events.get("setup"):
        warnings.append("setup() requests run once before the test (often a login); they are not in the plan. "
                        "Add a login step to a journey if each user needs it.")

    if not load.found:
        warnings.append("No load settings were found; the plan uses 1 user for 30 seconds. Set the load in Review.")
    profile = _profile(load, warnings)
    thresholds = plan_thresholds(threshold_rules(parsed.options), warnings)
    if re.search(r"\bSharedArray\b|\bopen\s*\(", script):
        warnings.append("The script reads a data file; upload it and attach it in Review so ${column} values resolve.")
    model = LoadModel(
        test_name=test_name.strip()[:120],
        target_base_url=target,
        scenarios=scenarios,
        load_profile=profile,
        thresholds=thresholds,
        headers=headers,
        insecure_tls=bool((parsed.options or {}).get("insecureSkipTLSVerify") is True),
    )
    return model, list(dict.fromkeys(warnings))


def _group_name(script: str, parsed: ParsedScript, function: str) -> str:
    """The single group() label inside a function, which reads better than a scenario key."""
    fn = next((f for f in parsed.functions if f.name == function), None)
    if fn is None:
        return ""
    names = set(re.findall(r"(?<![\w$.])group\s*\(\s*(['\"`])(.+?)\1", strip_comments(script)[fn.start:fn.end]))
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
                warnings.append(f"The script starts {load.rate} iterations every {load.time_unit}s; "
                                "the plan uses iterations per second, so check the rate.")
            vus = load.pre_allocated or load.vus or 10
            return LoadProfile(stages=[Stage(duration_seconds=load.duration or 60, target_users=vus)],
                               arrival_rate=max(1, round(load.rate / load.time_unit)) if load.time_unit else load.rate,
                               pre_allocated_vus=vus)
        if load.executor == "ramping-arrival-rate" and load.rate_stages:
            vus = load.pre_allocated or load.vus or 10
            total = sum(s for s, _ in load.rate_stages)
            return LoadProfile(
                stages=[Stage(duration_seconds=total, target_users=vus)],
                executor_options=ExecutorOptions(
                    executor="ramping-arrival-rate", start_rate=load.start_rate,
                    rate_stages=[RateStage(duration_seconds=s, target_rate=t) for s, t in load.rate_stages]))
        if load.executor in ("shared-iterations", "per-vu-iterations") and load.iterations:
            vus = load.vus or 1
            return LoadProfile(stages=[Stage(duration_seconds=load.duration or 600, target_users=vus)],
                               executor_options=ExecutorOptions(executor=load.executor, iterations=load.iterations))
        if load.executor == "constant-vus" or (load.vus and load.duration):
            return LoadProfile(stages=[Stage(duration_seconds=load.duration or 30, target_users=load.vus or 1)],
                               executor_options=ExecutorOptions(executor="constant-vus"))
        if load.found:
            warnings.append(f"The {load.executor} executor could not be converted; the plan ramps to "
                            f"{load.peak} users. Check the load in Review.")
            return LoadProfile(stages=[Stage(duration_seconds=load.total or 60, target_users=load.peak)])
    except (ValidationError, ValueError) as exc:
        warnings.append(f"The load settings could not be used as they are ({_first_error(exc)}); "
                        "the plan uses 1 user for 30 seconds. Set the load in Review.")
    return LoadProfile(stages=[Stage(duration_seconds=30, target_users=1)])


def _first_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return exc.errors()[0].get("msg", "invalid")
    return str(exc)


def k_in(headers: dict, key: str, value: str) -> bool:
    return headers.get(key) == value


def _common_headers(parsed: ParsedScript, target: str, warnings: list[str]) -> dict[str, str]:
    """Headers every request sends become plan headers; others are reported."""
    relevant = [r for r in parsed.requests
                if r.method in HttpMethod.__members__ and (not target or _split_url(r.url)[0] in ("", target))]
    if not relevant:
        return {}
    if any("__unread__" in r.headers for r in relevant):
        warnings.append("Some request headers are built at run time and were not carried over; add them in Review.")
    sets = [{k: v for k, v in r.headers.items() if k.lower() != "content-type" and k != "__unread__"}
            for r in relevant]
    common = {}
    for key, value in {k: v for s in sets for k, v in s.items()}.items():
        first = next(i for i, s in enumerate(sets) if k_in(s, key, value))
        if all(k_in(s, key, value) for s in sets[first:]) and (first == 0 or "${" in value):
            common[key] = value
    return common


__all__ = ["K6ParseError", "explain_script", "extract_plan", "parse_script", "duration_seconds",
           "threshold_meaning", "sleep_range", "read_js", "strip_comments"]
