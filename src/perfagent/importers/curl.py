"""Import requests from pasted ``curl`` commands (bash style, as browser devtools copy them).

One or many commands, with line continuations, ``-H``, ``-d``/``--data``/``--data-raw``/
``--data-binary``/``--data-urlencode``/``--json``, ``-X``, ``-F``, ``-u``, ``-b``, ``-G``,
``--compressed`` and the usual quiet flags. Sign-in values (Authorization, cookies, API
keys, ``-u`` credentials) are kept to send but returned separately so screens show them
masked. Nothing is run and nothing is fetched. Windows ``cmd`` and PowerShell copies are
not supported.
"""

from __future__ import annotations

import base64
import re
from urllib.parse import parse_qsl, quote_plus, urlsplit

from perfagent.importers.endpoints import ImportedEndpoint, ImportError_, ImportResult
from perfagent.importers.request_parts import classify_body, sample_file, split_headers

_BROWSER_HEADERS = {
    "accept-language", "referer", "origin", "dnt", "pragma", "cache-control",
    "if-none-match", "if-modified-since", "purpose", "x-client-data",
}  # fmt: skip

MAX_COMMANDS = 200
_SEP = object()  # an unquoted newline, ';', '&&', '||' or '|': the command ends

_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}

# Options that take a value. Short forms map to their long name.
_SHORT = {
    "X": "request",
    "H": "header",
    "d": "data",
    "F": "form",
    "u": "user",
    "b": "cookie",
    "A": "user-agent",
    "e": "referer",
    "o": "output",
    "m": "max-time",
    "w": "write-out",
    "x": "proxy",
    "E": "cert",
    "T": "upload-file",
    "c": "cookie-jar",
    "K": "config",
    "r": "range",
    "U": "proxy-user",
    "y": "speed-time",
    "Y": "speed-limit",
    "z": "time-cond",
    "C": "continue-at",
    "Q": "quote",
    "t": "telnet-option",
    "P": "ftp-port",
}
_SHORT_FLAGS = {"G": "get", "I": "head", "k": "insecure"}
_WITH_VALUE = set(_SHORT.values()) | {
    "url",
    "data-raw",
    "data-binary",
    "data-ascii",
    "data-urlencode",
    "json",
    "form-string",
    "connect-timeout",
    "retry",
    "retry-delay",
    "retry-max-time",
    "cacert",
    "capath",
    "key",
    "resolve",
    "oauth2-bearer",
    "max-redirs",
    "interface",
    "dns-servers",
    "limit-rate",
    "max-filesize",
    "proto",
    "proto-redir",
    "noproxy",
    "proxy-header",
    "request-target",
    "cert-type",
    "key-type",
    "pass",
    "ciphers",
    "connect-to",
    "aws-sigv4",
    "unix-socket",
    "url-query",
    "variable",
    "expand-url",
    "trace",
    "trace-ascii",
    "stderr",
    "dump-header",
}


def _ansi_c(text: str, i: int) -> tuple[str, int]:
    """Read a bash $'...' string starting after the opening quote."""
    out = []
    escapes = {
        "n": "\n",
        "t": "\t",
        "r": "\r",
        "\\": "\\",
        "'": "'",
        '"': '"',
        "a": "\a",
        "b": "\b",
        "e": "\x1b",
        "f": "\f",
        "v": "\v",
        "0": "\0",
        "?": "?",
    }
    while i < len(text):
        ch = text[i]
        if ch == "'":
            return "".join(out), i + 1
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt == "x":
                match = re.match(r"[0-9A-Fa-f]{1,2}", text[i + 2 :])
                if match:
                    out.append(chr(int(match.group(), 16)))
                    i += 2 + len(match.group())
                    continue
            if nxt in "uU":
                match = re.match(r"[0-9A-Fa-f]{1,8}" if nxt == "U" else r"[0-9A-Fa-f]{1,4}", text[i + 2 :])
                if match:
                    out.append(chr(int(match.group(), 16)))
                    i += 2 + len(match.group())
                    continue
            out.append(escapes.get(nxt, "\\" + nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    raise ImportError_("A quoted value ($'...') is not closed.")


def tokenize(text: str) -> list:
    """Split shell text into words and command separators, the way bash quotes them."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    tokens: list = []
    word: list[str] = []
    in_word = False
    i = 0

    def end_word():
        nonlocal word, in_word
        if in_word:
            tokens.append("".join(word))
        word, in_word = [], False

    while i < len(text):
        ch = text[i]
        if ch == "\\":
            if i + 1 < len(text) and text[i + 1] == "\n":
                i += 2  # line continuation
                continue
            if i + 1 < len(text):
                word.append(text[i + 1])
                in_word = True
                i += 2
                continue
            i += 1
            continue
        if ch in " \t":
            end_word()
            i += 1
            continue
        if ch == "\n" or ch == ";":
            end_word()
            tokens.append(_SEP)
            i += 1
            continue
        if ch == "&" and in_word and text[i + 1 : i + 2] not in ("&", "", " ", "\t", "\n"):
            word.append(ch)  # an unquoted '&' inside an address: keep it, as people mean it
            i += 1
            continue
        if ch in "&|":
            end_word()
            tokens.append(_SEP)
            i += 2 if text[i : i + 2] in ("&&", "||") else 1
            continue
        if ch == "#" and not in_word:
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        if ch == "'":
            end = text.find("'", i + 1)
            if end < 0:
                raise ImportError_("A quoted value ('...') is not closed.")
            word.append(text[i + 1 : end])
            in_word = True
            i = end + 1
            continue
        if ch == "$" and text[i + 1 : i + 2] == "'":
            value, i = _ansi_c(text, i + 2)
            word.append(value)
            in_word = True
            continue
        if ch == '"':
            i += 1
            while i < len(text) and text[i] != '"':
                if text[i] == "\\" and i + 1 < len(text) and text[i + 1] in '"\\$`\n':
                    if text[i + 1] != "\n":
                        word.append(text[i + 1])
                    i += 2
                    continue
                word.append(text[i])
                i += 1
            if i >= len(text):
                raise ImportError_('A quoted value ("...") is not closed.')
            in_word = True
            i += 1
            continue
        word.append(ch)
        in_word = True
        i += 1
    end_word()
    return tokens


def split_commands(text: str) -> tuple[list[list[str]], int]:
    """The curl commands in the text, and how many other commands were skipped."""
    commands, current, skipped = [], [], 0
    for token in [*tokenize(text), _SEP]:
        if token is _SEP:
            if current:
                if current[0] == "$":
                    current = current[1:]
                if current and current[0].lower() in ("curl", "curl.exe"):
                    commands.append(current[1:])
                elif current:
                    skipped += 1
            current = []
        else:
            current.append(token)
    return commands, skipped


def _options(args: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """(long option name, value) pairs in order, and the URLs given."""
    options, urls = [], []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg.startswith("--") and len(arg) > 2:
            name, eq, value = arg[2:].partition("=")
            if name in _WITH_VALUE:
                if not eq:
                    i += 1
                    value = args[i] if i < len(args) else ""
                options.append((name, value))
            else:
                options.append((name, ""))
        elif arg.startswith("-") and len(arg) > 1:
            letters = arg[1:]
            j = 0
            while j < len(letters):
                letter = letters[j]
                if letter in _SHORT:
                    value = letters[j + 1 :]
                    if not value:
                        i += 1
                        value = args[i] if i < len(args) else ""
                    options.append((_SHORT[letter], value))
                    break
                options.append((_SHORT_FLAGS.get(letter, "flag-" + letter), ""))
                j += 1
        else:
            urls.append(arg)
        i += 1
    return options, urls


def _form_part(spec: str, literal: bool, endpoint: ImportedEndpoint, fields: dict, notes: list[str]) -> None:
    name, _, value = spec.partition("=")
    if not name:
        return
    if not literal and value.startswith("@"):
        path, *params = value[1:].split(";")
        attrs = dict(p.split("=", 1) for p in params if "=" in p)
        part = sample_file(name, attrs.get("filename") or path, attrs.get("type", ""))
        if attrs.get("filename"):
            part["filename"] = sample_file(name, attrs["filename"])["filename"]
        endpoint.files.append(part)
        notes.append(
            f"the file for field '{name}' ({path}) is on your computer, so a small sample file is sent instead"
        )
        return
    if not literal and value.startswith("<"):
        fields[name] = ""
        notes.append(f"field '{name}' reads {value[1:]} from your computer; it is sent empty")
        return
    if not literal and ";type=" in value:
        value = value.split(";type=")[0]
    fields[name] = value


def _command_endpoint(args: list[str], index: int, result: ImportResult) -> ImportedEndpoint | None:
    options, urls = _options(args)
    for name, value in options:
        if name == "url":
            urls.append(value)
    if not urls:
        result.warnings.append(f"Command {index}: no address found, so it was skipped.")
        return None
    url = urls[0]
    if "://" not in url:
        url = "http://" + url
    try:
        parts = urlsplit(url)
        hostname, port = parts.hostname, parts.port
    except ValueError:
        result.warnings.append(f"Command {index}: invalid HTTP address, so it was skipped.")
        return None
    if parts.scheme not in {"http", "https"} or not hostname or parts.username is not None:
        result.warnings.append(f"Command {index}: use an HTTP or HTTPS address without inline credentials.")
        return None
    host = f"[{hostname}]" if ":" in hostname else hostname
    default_port = {"http": 80, "https": 443}[parts.scheme]
    origin = f"{parts.scheme}://{host}" + (f":{port}" if port and port != default_port else "")
    if not result.base_url:
        result.base_url = origin
    elif origin != result.base_url:
        result.warnings.append(f"Command {index} targets a different origin and was skipped.")
        return None

    method = ""
    raw_headers: list[tuple[str, str]] = []
    data: list[str] = []
    form: list[tuple[str, bool]] = []
    as_get = head = False
    notes: list[str] = []
    endpoint = ImportedEndpoint(method="GET", path=parts.path or "/")
    for name, value in options:
        if name == "request":
            method = value.upper()
        elif name == "header":
            header, sep, header_value = value.partition(":")
            if sep:
                raw_headers.append((header.strip(), header_value.strip()))
        elif name in ("data", "data-raw", "data-binary", "data-ascii"):
            if name != "data-raw" and value.startswith("@"):
                notes.append(f"the body is read from {value[1:]} on your computer; add it in Review")
                continue
            data.append(value.replace("\n", "").replace("\r", "") if name in ("data", "data-ascii") else value)
        elif name == "data-urlencode":
            key, eq, plain = value.partition("=")
            if value.startswith("@") or (not eq and "@" in key):
                notes.append("a --data-urlencode value is read from a file; add it in Review")
                continue
            data.append(f"{key}={quote_plus(plain)}" if eq and key else quote_plus(plain if eq else value))
        elif name == "json":
            data.append(value)
            raw_headers.append(("Content-Type", "application/json"))
            raw_headers.append(("Accept", "application/json"))
        elif name in ("form", "form-string"):
            form.append((value, name == "form-string"))
        elif name == "user":
            user = value if ":" in value else value + ":"
            raw_headers.append(("Authorization", "Basic " + base64.b64encode(user.encode()).decode()))
        elif name == "oauth2-bearer":
            raw_headers.append(("Authorization", "Bearer " + value))
        elif name == "cookie":
            if "=" in value:
                raw_headers.append(("Cookie", value))
            else:
                notes.append(f"cookies are read from the file {value}; add them in Review")
        elif name == "user-agent":
            raw_headers.append(("User-Agent", value))
        elif name == "referer":
            raw_headers.append(("Referer", value))
        elif name == "get":
            as_get = True
        elif name == "head":
            head = True
        elif name == "upload-file":
            notes.append(f"the upload of {value} (-T) is not imported; add the body in Review")

    # A browser's "Copy as cURL" adds headers that describe the browser, not the API call.
    raw_headers = [(name, value) for name, value in raw_headers if name.strip().lower() not in _BROWSER_HEADERS]
    endpoint.headers, endpoint.secret_headers, content_type = split_headers(raw_headers)
    endpoint.query_params = dict(parse_qsl(parts.query, keep_blank_values=True))
    body_text = "&".join(data)
    if as_get and body_text:
        endpoint.query_params.update(parse_qsl(body_text, keep_blank_values=True))
        body_text = ""
    if not method:
        method = "HEAD" if head else "GET" if as_get else "POST" if (body_text or form) else "GET"
    if method not in _METHODS:
        result.warnings.append(f"Command {index}: the method {method} is not supported, so it was skipped.")
        return None
    endpoint.method = method
    if form:
        fields: dict = {}
        for spec, literal in form:
            _form_part(spec, literal, endpoint, fields, notes)
        endpoint.body_format = "multipart"
        endpoint.example_body = fields
    elif body_text:
        body = classify_body(body_text, content_type)
        endpoint.body_format = body.get("body_format")
        endpoint.example_body = body.get("example_body")
        endpoint.raw_body = body.get("raw_body", "")
        endpoint.content_type = body.get("content_type", "")
    elif content_type and method not in ("GET", "HEAD", "OPTIONS", "DELETE"):
        endpoint.headers["Content-Type"] = content_type
    if endpoint.body_format == "json":
        endpoint.body_format = None  # JSON is the plan's default
    if notes:
        result.warnings.append(f"Command {index} ({method} {endpoint.path}): " + "; ".join(notes) + ".")
    return endpoint


def parse_curl(content: str) -> ImportResult:
    commands, skipped = split_commands(content)
    if not commands:
        raise ImportError_("No curl commands found. Paste commands that start with 'curl'.")
    if len(commands) > MAX_COMMANDS:
        raise ImportError_(f"Paste at most {MAX_COMMANDS} curl commands at a time.")
    result = ImportResult(source="curl")
    for index, args in enumerate(commands, start=1):
        endpoint = _command_endpoint(args, index, result)
        if endpoint is not None:
            result.endpoints.append(endpoint)
    if not result.endpoints:
        raise ImportError_("None of the curl commands could be imported.")
    if skipped:
        result.warnings.append(f"{skipped} line(s) that were not curl commands were left out.")
    secrets = sorted({name for e in result.endpoints for name in e.secret_headers})
    if secrets:
        result.warnings.append(
            "Sign-in values (" + ", ".join(secrets) + ") are kept for the test but hidden here. "
            "Recorded tokens and cookies expire; capture a fresh one from a sign-in step for longer tests."
        )
    return result
