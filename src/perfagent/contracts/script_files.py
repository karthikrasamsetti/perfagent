"""Files a k6 script needs beside it, carried inside the script itself.

A gRPC step without server reflection needs its service's .proto file next to the script. The
renderer writes each file as one comment line at the end of the script, so the script stays the
single thing PerfAgent stores, verifies, runs and exports; every place that writes `loadtest.js`
to disk calls `write_side_files` to put the files beside it.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
from pathlib import Path

MAX_PROTO_BYTES = 256 * 1024
MAX_PROTO_FILES = 5

_LINE = re.compile(r"^// perfagent-file (perfagent-[0-9a-f]{12}\.proto) ([A-Za-z0-9+/]+={0,2})$", re.MULTILINE)
_COMMENTS = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)
_IMPORT = re.compile(r"\bimport\s+(?:public\s+|weak\s+)?\"([^\"]+)\"\s*;")
_PACKAGE = re.compile(r"\bpackage\s+([A-Za-z_][\w.]*)\s*;")


def proto_filename(text: str) -> str:
    """The file name for a .proto text: the same text always gets the same name."""
    return f"perfagent-{hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]}.proto"


def embed_lines(files: dict[str, str]) -> str:
    """Comment lines that carry `files` (name -> text) inside a script."""
    return "".join(
        f"// perfagent-file {name} {base64.b64encode(text.encode('utf-8')).decode('ascii')}\n"
        for name, text in sorted(files.items())
    )


def side_files(script: str) -> dict[str, str]:
    """The files carried in `script`. A line whose text does not match its name is ignored."""
    found: dict[str, str] = {}
    for name, encoded in _LINE.findall(script):
        try:
            text = base64.b64decode(encoded, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            continue
        if len(text.encode("utf-8")) <= MAX_PROTO_BYTES and proto_filename(text) == name:
            found[name] = text
        if len(found) >= MAX_PROTO_FILES:
            break
    return found


def write_side_files(directory: str | Path, script: str, *, read_only: bool = False) -> list[str]:
    """Write the files carried in `script` into `directory`; returns their names."""
    names = []
    for name, text in side_files(script).items():
        path = Path(directory) / name
        path.write_text(text, encoding="utf-8")
        if read_only:
            path.chmod(0o444)
        names.append(name)
    return names


def _block(code: str, opening: str) -> str | None:
    """The text inside the braces that `opening` (a pattern ending in its "{") starts."""
    start = re.search(opening, code)
    if not start:
        return None
    depth = 1
    for index in range(start.end(), len(code)):
        depth += {"{": 1, "}": -1}.get(code[index], 0)
        if not depth:
            return code[start.end() : index]
    return None


_STREAM_KIND = {(False, False): "none", (False, True): "server", (True, False): "client", (True, True): "both"}
_STREAM_WORDS = {
    "none": "a single call",
    "server": "a server stream",
    "client": "a client stream",
    "both": "a two-way stream",
}


def check_proto(text: str, method: str, step_name: str, streaming: str = "none") -> None:
    """Light checks that a .proto file can serve `method` (/package.Service/Method) as `streaming`.

    k6 parses the file itself when the test starts; these checks catch the common mistakes earlier
    and explain them in plain words."""
    label = f"gRPC step {step_name!r}"
    if len(text.encode("utf-8")) > MAX_PROTO_BYTES:
        raise ValueError(f"{label}: a .proto file can be at most 256 KB.")
    code = _COMMENTS.sub(" ", text)
    if not re.search(r"\b(service|message)\b", code):
        raise ValueError(f"{label}: this does not look like a .proto file (no service or message).")
    if re.search(r"\bsyntax\s*=", code) and not re.match(r"\s*syntax\s*=", code):
        raise ValueError(f'{label}: the .proto file must start with its syntax line, such as syntax = "proto3";')
    others = [name for name in _IMPORT.findall(code) if not name.startswith("google/protobuf/")]
    if others:
        raise ValueError(
            f"{label}: the .proto file imports {others[0]!r}. Only one file is supported, with Google's "
            "standard types (google/protobuf/...); copy what it needs from other files into this one."
        )
    full_service, _, rpc = method.lstrip("/").partition("/")
    package, _, service = full_service.rpartition(".")
    declared = _PACKAGE.search(code)
    if (declared.group(1) if declared else "") != package:
        where = f"package {declared.group(1)}" if declared else "no package"
        raise ValueError(
            f"{label} calls {full_service}, but the .proto file has {where}. "
            "Check the method name or upload the service's own file."
        )
    body = _block(code, rf"\bservice\s+{re.escape(service)}\s*\{{")
    if body is None:
        raise ValueError(f"{label}: the .proto file has no service {service}.")
    call = re.search(
        rf"\brpc\s+{re.escape(rpc)}\s*\(\s*(stream\s+)?[\w.]+\s*\)\s*returns\s*\(\s*(stream\s+)?[\w.]+\s*\)",
        body,
    )
    if not call:
        raise ValueError(f"{label}: service {service} in the .proto file has no method {rpc}.")
    declared_kind = _STREAM_KIND[(bool(call.group(1)), bool(call.group(2)))]
    if declared_kind != streaming:
        raise ValueError(
            f"{label}: {rpc} is {_STREAM_WORDS[declared_kind]} in the .proto file, but the step is set up as "
            f"{_STREAM_WORDS[streaming]}. Change the step's call type to match."
        )
