"""Import a JMeter test plan (.jmx) as requests and a suggested load.

Reads HTTP samplers in order (through transaction and logic controllers), HTTP request
defaults, header managers by scope, raw, form and file-upload bodies, user-defined
variables, the thread group's users, ramp-up and duration, CSV Data Set file names,
and JSON, regular-expression and boundary extractors as captures. Response code and
"contains" assertions become checks. Anything else is listed in the warnings.

The XML is parsed with defusedxml when it is installed; otherwise a plan that declares
a DOCTYPE or entities is refused, so no external entity or entity expansion is read.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlsplit
from xml.etree import ElementTree

from perfagent.importers.endpoints import ImportedEndpoint, ImportError_, ImportResult
from perfagent.importers.request_parts import classify_body, sample_file, split_headers

_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
_SAMPLERS = {"HTTPSamplerProxy", "HTTPSampler", "HTTPSampler2"}
_THREAD_GROUPS = {
    "ThreadGroup",
    "com.blazemeter.jmeter.threads.concurrency.ConcurrencyThreadGroup",
    "kg.apc.jmeter.threads.UltimateThreadGroup",
    "SetupThreadGroup",
    "PostThreadGroup",
}
_PLAIN_CONTROLLERS = {
    "TransactionController",
    "GenericController",
    "LoopController",
    "OnceOnlyController",
    "RecordingController",
}
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MAX_SAMPLERS = 500


def _parse_xml(content: str) -> ElementTree.Element:
    try:
        from defusedxml import ElementTree as SafeTree  # type: ignore[import-not-found]
    except ImportError:
        SafeTree = None
    if SafeTree is not None:
        try:
            return SafeTree.fromstring(content)
        except Exception as exc:  # defusedxml raises its own errors for DTDs and entities
            raise ImportError_(f"The JMeter plan could not be read: {exc}") from exc
    if re.search(r"<!DOCTYPE|<!ENTITY", content, re.IGNORECASE):
        raise ImportError_("The JMeter plan declares a DOCTYPE or entities, which are not read for safety.")
    try:
        return ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise ImportError_(f"The JMeter plan is not valid XML: {exc}") from exc


def _prop(element: ElementTree.Element, name: str, default: str = "") -> str:
    for child in element:
        if child.get("name") == name and child.tag in ("stringProp", "boolProp", "intProp", "longProp"):
            return (child.text or "").strip() if child.tag != "stringProp" else (child.text or "")
    return default


def _element_prop(element: ElementTree.Element, name: str) -> ElementTree.Element | None:
    for child in element:
        if child.tag == "elementProp" and child.get("name") == name:
            return child
    return None


def _collection(element: ElementTree.Element | None, name: str) -> list[ElementTree.Element]:
    if element is None:
        return []
    for child in element:
        if child.tag == "collectionProp" and child.get("name") == name:
            return [item for item in child if item.tag == "elementProp"]
    return []


def _children(tree: ElementTree.Element | None) -> list[tuple[ElementTree.Element, ElementTree.Element | None]]:
    """(element, its hashTree of children) pairs, skipping disabled elements."""
    if tree is None:
        return []
    items = list(tree)
    out = []
    for index, element in enumerate(items):
        if element.tag == "hashTree":
            continue
        sub = items[index + 1] if index + 1 < len(items) and items[index + 1].tag == "hashTree" else None
        if element.get("enabled", "true") != "false":
            out.append((element, sub))
    return out


class _Reader:
    def __init__(self) -> None:
        self.result = ImportResult(source="jmeter")
        self.variables: dict[str, str] = {}
        self.notes: dict[str, int] = {}
        self.functions: set[str] = set()
        self.hosts: set[str] = set()
        self.samplers = 0
        self.dynamic: set[str] = set()  # set while the test runs (extractors, CSV columns)

    def note(self, text: str) -> None:
        self.notes[text] = self.notes.get(text, 0) + 1

    # ---- values -------------------------------------------------------------------
    def value(self, text: str) -> str:
        """JMeter ${...} to PerfAgent placeholders; constant variables filled in."""

        def repl(match: re.Match) -> str:
            inner = match.group(1)
            if inner.startswith("__"):
                func, _, args = inner[2:].partition("(")
                args = args[:-1] if args.endswith(")") else args
                params = [part.strip() for part in args.split(",")] if args else []
                lower = func.lower()
                if lower == "uuid":
                    return "${uuid}"
                if lower == "random" and len(params) >= 2:
                    return f"${{randomInt({params[0]},{params[1]})}}"
                if lower == "randomstring" and params:
                    return f"${{randomString({params[0]})}}"
                if lower == "time":
                    return "${timestamp}"
                if lower in ("p", "property") and params:
                    default = params[-1] if len(params) > 1 else ""
                    return default
                self.functions.add("__" + func)
                return match.group(0)
            if inner in self.variables and inner not in self.dynamic:
                return self.variables[inner]
            return match.group(0)

        for _ in range(3):  # variables may refer to other variables
            text, count = re.subn(r"\$\{([^${}]+(?:\([^)]*\))?)\}", repl, text)
            if not count or "${" not in text:
                break
        return text

    # ---- structure ----------------------------------------------------------------
    def read(self, root: ElementTree.Element) -> ImportResult:
        top = root.find("hashTree")
        if root.tag != "jmeterTestPlan" or top is None:
            raise ImportError_("This is not a JMeter test plan (.jmx).")
        for element in root.iter():
            for key in (
                "JSONPostProcessor.referenceNames",
                "RegexExtractor.refname",
                "BoundaryExtractor.refname",
                "variableNames",
            ):
                self.dynamic.update(name.strip() for name in re.split(r"[;,]", _prop(element, key)) if name.strip())
        for element, sub in _children(top):
            if element.tag == "TestPlan":
                for arg in _collection(
                    _element_prop(element, "TestPlan.user_defined_variables"), "Arguments.arguments"
                ):
                    self.variables[_prop(arg, "Argument.name")] = _prop(arg, "Argument.value")
                self.walk(sub, {"headers": [], "defaults": {}}, top_level=True)
        if not self.result.endpoints:
            raise ImportError_("No HTTP requests found in the JMeter plan.")
        self.finish()
        return self.result

    def scope(self, tree, inherited: dict) -> dict:
        """Config elements apply to everything in their branch, wherever they sit in it."""
        scope = {"headers": list(inherited["headers"]), "defaults": dict(inherited["defaults"])}
        for element, _sub in _children(tree):
            tag = element.tag
            if tag == "HeaderManager":
                for header in _collection(element, "HeaderManager.headers"):
                    scope["headers"].append((_prop(header, "Header.name"), _prop(header, "Header.value")))
            elif tag == "ConfigTestElement" and "HTTPSampler.domain" in {c.get("name") for c in element}:
                for key in ("domain", "port", "protocol", "path", "contentEncoding"):
                    value = _prop(element, "HTTPSampler." + key)
                    if value:
                        scope["defaults"][key] = value
            elif tag == "Arguments":
                for arg in _collection(element, "Arguments.arguments"):
                    self.variables.setdefault(_prop(arg, "Argument.name"), _prop(arg, "Argument.value"))
            elif tag == "CSVDataSet":
                names = [name.strip() for name in _prop(element, "variableNames").split(",") if name.strip()]
                entry = {"filename": _prop(element, "filename"), "columns": names}
                if entry not in self.result.data_files:
                    self.result.data_files.append(entry)
        return scope

    def walk(self, tree, inherited: dict, top_level: bool = False) -> None:
        scope = self.scope(tree, inherited)
        for element, sub in _children(tree):
            tag = element.tag
            if tag in _THREAD_GROUPS:
                if tag in ("SetupThreadGroup", "PostThreadGroup"):
                    self.note("setUp and tearDown thread groups were left out")
                    continue
                self.thread_group(element)
                self.walk(sub, scope)
            elif tag in _SAMPLERS:
                if self.samplers >= _MAX_SAMPLERS:
                    self.note(f"only the first {_MAX_SAMPLERS} requests were imported")
                    continue
                self.samplers += 1
                self.sampler(element, sub, scope)
            elif tag in _PLAIN_CONTROLLERS:
                if tag == "OnceOnlyController":
                    self.note(
                        "a once-only controller's requests were imported as ordinary steps; "
                        "set 'How often this request runs' in Review"
                    )
                self.walk(sub, scope)
            elif tag.endswith("Controller"):
                self.note(f"logic controllers ({tag}) were read as a straight sequence of requests")
                self.walk(sub, scope)
            elif tag.endswith("Sampler") or tag in ("JDBCSampler", "JSR223Sampler", "DebugSampler"):
                self.note(f"non-HTTP samplers ({tag}) were left out")
            elif top_level and tag.endswith("Timer"):
                self.note("timers were not imported; set think time in Review")

    def thread_group(self, element: ElementTree.Element) -> None:
        if self.result.suggested_load is not None:
            self.note("only the first thread group's load was used as the suggested load")
            return

        def number(name: str, fallback: int = 0) -> int:
            text = self.value(_prop(element, name)).strip()
            try:
                return int(float(text))
            except (ValueError, OverflowError):
                return fallback

        load: dict = {"name": element.get("testname", "")}
        if element.tag == "ThreadGroup":
            load["users"] = max(1, number("ThreadGroup.num_threads", 1))
            load["ramp_up_seconds"] = max(0, number("ThreadGroup.ramp_time"))
            if _prop(element, "ThreadGroup.scheduler") == "true" and number("ThreadGroup.duration"):
                load["duration_seconds"] = number("ThreadGroup.duration")
            loops = _element_prop(element, "ThreadGroup.main_controller")
            if loops is not None:
                try:
                    count = int(self.value(_prop(loops, "LoopController.loops", "1")))
                except ValueError:
                    count = 1
                if count > 0 and "duration_seconds" not in load:
                    load["iterations_per_user"] = count
        elif element.tag.endswith("ConcurrencyThreadGroup"):
            unit = 60 if _prop(element, "Unit", "S").upper() == "M" else 1
            load["users"] = max(1, number("TargetLevel", 1))
            load["ramp_up_seconds"] = number("RampUp") * unit
            hold = number("Hold") * unit
            if hold:
                load["duration_seconds"] = load["ramp_up_seconds"] + hold
        else:
            self.note("an Ultimate Thread Group's schedule was not read; set the load in Describe")
            return
        self.result.suggested_load = load

    # ---- one request ---------------------------------------------------------------
    def sampler(self, element: ElementTree.Element, sub, scope: dict) -> None:
        own = self.scope(sub, scope)
        defaults = own["defaults"]
        get = lambda key: self.value(_prop(element, "HTTPSampler." + key) or defaults.get(key, ""))  # noqa: E731
        path = get("path") or "/"
        protocol, domain, port = get("protocol") or "http", get("domain"), get("port")
        if "://" in path:
            try:
                parts = urlsplit(path)
                protocol, domain, port = parts.scheme, parts.hostname or "", str(parts.port or "")
            except ValueError:
                self.note("requests with invalid HTTP addresses were left out")
                return
            if parts.username is not None:
                self.note("requests with inline credentials in the URL were left out")
                return
            path = parts.path + (("?" + parts.query) if parts.query else "")
        if domain:
            if (
                protocol not in {"http", "https"}
                or any(char in domain for char in "@/?#\\")
                or any(char.isspace() for char in domain)
                or port
                and not re.fullmatch(r"[0-9]{1,5}", port)
                or port
                and not 1 <= int(port) <= 65535
            ):
                self.note("requests with invalid HTTP addresses were left out")
                return
            host = f"[{domain}]" if ":" in domain and not domain.startswith("[") else domain
            default_port = {"http": "80", "https": "443"}[protocol]
            origin = f"{protocol}://{host}" + (f":{port}" if port and port != default_port else "")
            self.hosts.add(origin)
            if not self.result.base_url:
                self.result.base_url = origin
            elif self.result.base_url != origin:
                return
        path = path if path.startswith("/") else "/" + path
        path, _, query = path.partition("?")
        method = (_prop(element, "HTTPSampler.method") or "GET").upper()
        name = element.get("testname", "")
        if method not in _METHODS:
            self.note(f"requests with the method {method} were left out")
            return
        endpoint = ImportedEndpoint(method=method, path=path, description=name[:120])
        endpoint.query_params = dict(parse_qsl(query, keep_blank_values=True))
        headers = [(key, self.value(value)) for key, value in own["headers"]]
        endpoint.headers, endpoint.secret_headers, content_type = split_headers(headers)
        self.body(element, endpoint, content_type)
        self.post_processors(sub, endpoint)
        self.result.endpoints.append(endpoint)

    def body(self, element: ElementTree.Element, endpoint: ImportedEndpoint, content_type: str) -> None:
        args = _collection(_element_prop(element, "HTTPsampler.Arguments"), "Arguments.arguments")
        files = _collection(_element_prop(element, "HTTPsampler.Files"), "HTTPFileArgs.files")
        multipart = _prop(element, "HTTPSampler.DO_MULTIPART_POST") == "true" or bool(files)
        sends_body = endpoint.method not in ("GET", "HEAD", "OPTIONS", "DELETE")
        if _prop(element, "HTTPSampler.postBodyRaw") == "true" and args:
            text = self.value(_prop(args[0], "Argument.value"))
            body = classify_body(text, content_type)
            endpoint.body_format = body.get("body_format")
            endpoint.example_body = body.get("example_body")
            endpoint.raw_body = body.get("raw_body", "")
            endpoint.content_type = body.get("content_type", "")
        elif multipart and sends_body:
            endpoint.body_format = "multipart"
            endpoint.example_body = {
                _prop(arg, "Argument.name"): self.value(_prop(arg, "Argument.value"))
                for arg in args
                if _prop(arg, "Argument.name")
            }
            for item in files:
                path = _prop(item, "File.path")
                endpoint.files.append(
                    sample_file(_prop(item, "File.paramname") or "file", path, _prop(item, "File.mimetype"))
                )
                self.note(
                    "files to upload live on the JMeter machine, so small sample files are sent "
                    "instead; replace them in Review"
                )
        elif args:
            fields = {
                _prop(arg, "Argument.name"): self.value(_prop(arg, "Argument.value"))
                for arg in args
                if _prop(arg, "Argument.name")
            }
            if sends_body:
                endpoint.body_format = "form"
                endpoint.example_body = fields
            else:
                endpoint.query_params.update(fields)
        elif content_type and sends_body:
            endpoint.headers["Content-Type"] = content_type
        if endpoint.body_format == "json":
            endpoint.body_format = None  # JSON is the plan's default

    def post_processors(self, sub, endpoint: ImportedEndpoint) -> None:
        for element, _child in _children(sub):
            tag = element.tag
            if tag == "JSONPostProcessor":
                names = _prop(element, "JSONPostProcessor.referenceNames").split(";")
                paths = _prop(element, "JSONPostProcessor.jsonPathExprs").split(";")
                for var, expr in zip(names, paths, strict=False):
                    path = _json_path(expr.strip())
                    if _IDENT.match(var.strip()) and path:
                        endpoint.extract.append({"var": var.strip(), "source": "json", "path": path})
                    else:
                        self.note(
                            "some JSON extractors use JSONPath filters or names that could not be "
                            "imported; add those captures in Review"
                        )
            elif tag == "RegexExtractor":
                var = _prop(element, "RegexExtractor.refname").strip()
                pattern = _prop(element, "RegexExtractor.regex")
                use = _prop(element, "RegexExtractor.useHeaders", "false")
                template = _prop(element, "RegexExtractor.template", "$1$").strip()
                if _IDENT.match(var) and pattern and use in ("false", "") and template == "$1$":
                    endpoint.extract.append({"var": var, "source": "regex", "path": pattern})
                else:
                    self.note(
                        "some regular-expression extractors read headers or other groups; add those captures in Review"
                    )
            elif tag == "BoundaryExtractor":
                var = _prop(element, "BoundaryExtractor.refname").strip()
                left = _prop(element, "BoundaryExtractor.lboundary")
                right = _prop(element, "BoundaryExtractor.rboundary")
                if _IDENT.match(var) and left and right:
                    endpoint.extract.append(
                        {"var": var, "source": "regex", "path": re.escape(left) + "(.*?)" + re.escape(right)}
                    )
            elif tag == "ResponseAssertion":
                self.assertion(element, endpoint)
            elif tag.endswith(("Extractor", "PostProcessor")):
                self.note(f"other extractors ({tag}) were not imported")
        if endpoint.extract:
            seen: set[str] = set()
            endpoint.extract = [
                item for item in endpoint.extract if not (item["var"] in seen or seen.add(item["var"]))
            ][:20]

    def assertion(self, element: ElementTree.Element, endpoint: ImportedEndpoint) -> None:
        field = _prop(element, "Assertion.test_field")
        kind = _prop(element, "Assertion.test_type")
        strings = [(item.text or "") for coll in element if coll.tag == "collectionProp" for item in coll]
        checks = endpoint.assertions
        try:
            test_type = int(kind or "0")
        except ValueError:
            test_type = 0
        negate = bool(test_type & 4)
        for text in strings[:5]:
            if field == "Assertion.response_code" and re.fullmatch(r"[1-5]\d\d", text.strip()) and not negate:
                checks.append({"kind": "status", "op": "eq", "value": text.strip()})
            elif field == "Assertion.response_data" and test_type & (2 | 16) and text:
                checks.append(
                    {"kind": "not_contains" if negate else "body_contains", "op": "eq", "value": self.value(text)}
                )
            else:
                self.note("some response assertions were not imported; add those checks in Review")

    def finish(self) -> None:
        result = self.result
        if len(self.hosts) > 1:
            result.warnings.append(
                f"The plan calls {len(self.hosts)} hosts; the test targets {result.base_url}, so "
                "requests to other origins were skipped."
            )
        for entry in result.data_files:
            columns = ", ".join(entry["columns"]) or "the columns in its first row"
            result.warnings.append(
                f"The plan reads {entry['filename'] or 'a CSV file'} ({columns}). Upload it as the "
                "data file so ${column} values are filled in."
            )
        if self.functions:
            result.warnings.append(
                "These JMeter functions have no PerfAgent match and are sent as written: "
                + ", ".join(sorted(self.functions))
                + "."
            )
        secrets = sorted({name for e in result.endpoints for name in e.secret_headers})
        if secrets:
            result.warnings.append("Sign-in values (" + ", ".join(secrets) + ") are kept for the test but hidden here.")
        for text, count in self.notes.items():
            result.warnings.append(text[0].upper() + text[1:] + (f" ({count}x)." if count > 1 else "."))


def _json_path(expr: str) -> str:
    """$.data.items[0].id -> data.items[0].id; filters and deep scans are not supported."""
    if not expr.startswith("$"):
        return ""
    path = expr[1:].lstrip(".")
    path = re.sub(r"\['([^']+)'\]", r".\1", path).lstrip(".")
    if not path or any(token in path for token in ("..", "*", "?", "(", "@")):
        return ""
    return path


def parse_jmeter(content: str) -> ImportResult:
    return _Reader().read(_parse_xml(content))
