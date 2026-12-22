"""Deterministic JMeter renderer: LoadModel -> a runnable .jmx test plan (XML).

JMeter is widely used in enterprise QA. This produces a standard JMeter Test Plan
with a Thread Group per scenario (sized by weight), an HTTP sampler per step, and a
Response Assertion for each step's status/assertions. No LLM — pure templating.

Note: dynamic generators (${uuid}, ${randomEmail}) and correlation are mapped to
JMeter's own functions/extractors where a clean equivalent exists; otherwise the
placeholder is left as a JMeter variable `${var}` for the user to wire up. k6 remains
the primary, fully-featured tool — this is for teams standardized on JMeter.
"""

from __future__ import annotations

import re
from xml.sax.saxutils import escape

from perfagent.contracts.load_model import LoadModel
from perfagent.generator.catalog import experimental_header


def _largest_remainder(peak: int, fractions: list[float]) -> list[int]:
    raw = [peak * f for f in fractions]
    floors = [int(x) for x in raw]
    rem = peak - sum(floors)
    order = sorted(range(len(raw)), key=lambda i: raw[i] - floors[i], reverse=True)
    for i in range(rem):
        floors[order[i % len(order)]] += 1
    return [max(1, v) if fractions[i] > 0 else 0 for i, v in enumerate(floors)]


_TOKEN = re.compile(r"\$\{([^}]+)\}")
_INT = re.compile(r"-?\d{1,9}")
_VAR = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_RANDOM_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789"


def _literal(text: str) -> str:
    """Plain text JMeter will not evaluate.

    JMeter runs ${__function(...)} in names, paths, bodies and assertion strings, and
    ${__groovy(...)} runs any code. Every "$" in plan text is written as ${__char(36)},
    which JMeter turns back into "$" without evaluating what follows.
    """
    return text.replace("$", "${__char(36)}")


def _gen_to_jmeter(value: str) -> str:
    """Map our ${...} tokens to JMeter functions; everything else stays literal text."""

    def token(tok: str) -> str | None:
        tok = tok.strip()
        if tok == "uuid":
            return "${__UUID()}"
        if tok == "timestamp":
            return "${__time()}"
        if tok == "randomEmail":
            return f"user_${{__RandomString(8,{_RANDOM_CHARS})}}@loadtest.test"
        if tok.startswith("randomInt(") and tok.endswith(")"):
            parts = [p.strip() for p in tok[len("randomInt(") : -1].split(",")]
            if len(parts) == 2 and all(_INT.fullmatch(p) for p in parts):
                return f"${{__Random({parts[0]},{parts[1]})}}"
            return None
        if tok.startswith("randomString(") and tok.endswith(")"):
            n = tok[len("randomString(") : -1].strip()
            return f"${{__RandomString({n},{_RANDOM_CHARS})}}" if _INT.fullmatch(n) else None
        # fall back to a JMeter variable of the same name
        name = tok.split("(")[0]
        return "${" + name + "}" if _VAR.fullmatch(name) and not name.startswith("__") else None

    out, last = [], 0
    for m in _TOKEN.finditer(value):
        out.append(_literal(value[last : m.start()]))
        mapped = token(m.group(1))
        out.append(mapped if mapped is not None else _literal(m.group(0)))
        last = m.end()
    out.append(_literal(value[last:]))
    return "".join(out)


def _x(text) -> str:
    """XML text or attribute value, quotes included."""
    return escape(str(text), {'"': "&quot;", "'": "&apos;"})


def _label(text) -> str:
    """A name or assertion string: literal for JMeter, escaped for XML."""
    return _x(_literal(str(text)))


def _http_sampler(step, base_host: str, base_path: str, scheme: str, port: str = "") -> str:
    import json as _j

    method = step.method.value
    path = _gen_to_jmeter(step.path)
    body = ""
    post_bodyraw = "false"
    if step.body_format == "raw" and step.raw_body:
        post_bodyraw = "true"
        body = _x(_gen_to_jmeter(step.raw_body))
    elif step.body:
        post_bodyraw = "true"
        body = _x(_gen_to_jmeter(_j.dumps(step.body)))
    assertions = _response_assertions(step)
    return f'''        <HTTPSamplerProxy guiclass="HttpTestSampleGui" testclass="HTTPSamplerProxy" testname="{_label(step.name)}" enabled="true">
          <elementProp name="HTTPsampler.Arguments" elementType="Arguments">
            <collectionProp name="Arguments.arguments">
              {'<elementProp name="" elementType="HTTPArgument"><boolProp name="HTTPArgument.always_encode">false</boolProp><stringProp name="Argument.value">' + body + '</stringProp><stringProp name="Argument.metadata">=</stringProp></elementProp>' if body else ""}
            </collectionProp>
          </elementProp>
          <stringProp name="HTTPSampler.domain">{_label(base_host)}</stringProp>
          <stringProp name="HTTPSampler.port">{port}</stringProp>
          <stringProp name="HTTPSampler.protocol">{scheme}</stringProp>
          <stringProp name="HTTPSampler.path">{_x(_literal(base_path) + path)}</stringProp>
          <stringProp name="HTTPSampler.method">{method}</stringProp>
          <boolProp name="HTTPSampler.postBodyRaw">{post_bodyraw}</boolProp>
        </HTTPSamplerProxy>
        <hashTree>
{assertions}        </hashTree>'''


def _code_regex(low: int, high: int) -> str:
    """A regular expression matching every HTTP status code from low to high (100..599)."""
    low, high = max(low, 100), min(high, 599)
    parts = []
    for hundred in range(low // 100, high // 100 + 1):
        lo, hi = max(low, hundred * 100), min(high, hundred * 100 + 99)
        if lo == hundred * 100 and hi == hundred * 100 + 99:
            parts.append(f"{hundred}\\d\\d")
            continue
        for ten in range(lo // 10, hi // 10 + 1):
            t_lo, t_hi = max(lo, ten * 10), min(hi, ten * 10 + 9)
            if t_lo == ten * 10 and t_hi == ten * 10 + 9:
                parts.append(f"{ten}\\d")
            elif t_lo == t_hi:
                parts.append(str(t_lo))
            else:
                parts.append(f"{ten}[{t_lo % 10}-{t_hi % 10}]")
    return parts[0] if len(parts) == 1 else "(" + "|".join(parts) + ")"


# JMeter ResponseAssertion test types (bit flags): matches 1, contains 2, not 4, equals 8, substring 16.
_MATCHES, _NOT, _EQUALS, _SUBSTRING = 1, 4, 8, 16


def _status_test(op: str, value: str) -> tuple[str, int] | None:
    """(pattern, test type) for a status check, or None when JMeter cannot express it."""
    value = value.strip()
    if not value.isdigit():
        return None
    code = int(value)
    if op == "eq":
        return value, _EQUALS
    if op == "ne":
        return value, _EQUALS | _NOT
    if op == "lt":
        return (_code_regex(100, code - 1), _MATCHES) if code > 100 else None
    if op == "gt":
        return (_code_regex(code + 1, 599), _MATCHES) if code < 599 else None
    return None


def _assertion_xml(name: str, field: str, pattern: str, test_type: int, assume_success: bool = False) -> str:
    success = '\n            <boolProp name="Assertion.assume_success">true</boolProp>' if assume_success else ""
    return f"""          <ResponseAssertion guiclass="AssertionGui" testclass="ResponseAssertion" testname="{_label(name)}" enabled="true">
            <collectionProp name="Asserion.test_strings"><stringProp name="0">{_label(pattern)}</stringProp></collectionProp>
            <stringProp name="Assertion.test_field">{field}</stringProp>
            <intProp name="Assertion.test_type">{test_type}</intProp>{success}
          </ResponseAssertion>
          <hashTree/>"""


def _response_assertions(step) -> str:
    """One ResponseAssertion per check JMeter can express with the same meaning.

    A check JMeter cannot express (a JSON comparison, a response time) is not turned into a
    different check: it is listed in a disabled, named element so the gap is visible in JMeter.
    """
    parts, skipped = [], []
    for a in getattr(step, "assertions", []) or []:
        if a.kind == "status":
            test = _status_test(a.op, str(a.value))
            if test is None:
                skipped.append(a.label)
                continue
            pattern, test_type = test
            # JMeter fails 4xx and 5xx responses by itself; an expected error status must pass.
            expects_error = a.op == "eq" and int(str(a.value).strip()) >= 400
            parts.append(
                _assertion_xml(f"status {a.op} {a.value}", "Assertion.response_code", pattern, test_type, expects_error)
            )
        elif a.kind == "body_contains":
            parts.append(_assertion_xml(f"contains {a.value}", "Assertion.response_data", a.value, _SUBSTRING))
        elif a.kind == "not_contains":
            parts.append(
                _assertion_xml(f"does not contain {a.value}", "Assertion.response_data", a.value, _SUBSTRING | _NOT)
            )
        elif a.kind == "json_path" and a.op == "exists" and a.path:
            key = a.path.split(".")[-1].split("[")[0]
            parts.append(_assertion_xml(a.label, "Assertion.response_data", f'"{key}"', _SUBSTRING))
        elif a.kind == "json_path" and a.op in ("eq", "contains") and a.value:
            parts.append(_assertion_xml(a.label, "Assertion.response_data", a.value, _SUBSTRING))
        else:
            skipped.append(a.label)
    if skipped:
        names = "; ".join(skipped)
        parts.append(f"""          <ResponseAssertion guiclass="AssertionGui" testclass="ResponseAssertion" testname="{_label("not translated: " + names)}" enabled="false">
            <collectionProp name="Asserion.test_strings"/>
            <stringProp name="Assertion.test_field">Assertion.response_data</stringProp>
            <intProp name="Assertion.test_type">16</intProp>
          </ResponseAssertion>
          <hashTree/>""")
    return ("\n".join(parts) + "\n") if parts else ""


def _bypass_header_manager(model: LoadModel) -> str:
    """The bot protection bypass header (F6), read from a JMeter property: run with -J<NAME>=value."""
    bypass = model.access.bypass_header if model.access else None
    if bypass is None:
        return ""
    return f"""      <HeaderManager guiclass="HeaderPanel" testclass="HeaderManager" testname="Bot protection bypass header (run with -J{bypass.env}=...)" enabled="true">
        <collectionProp name="HeaderManager.headers">
          <elementProp name="" elementType="Header">
            <stringProp name="Header.name">{_x(bypass.name)}</stringProp>
            <stringProp name="Header.value">${{__P({bypass.env},)}}</stringProp>
          </elementProp>
        </collectionProp>
      </HeaderManager>
      <hashTree/>
"""


def render_jmeter(model: LoadModel, filename: str = "loadtest.jmx") -> str:
    from urllib.parse import urlsplit

    sp = urlsplit(model.target_base_url)
    scheme = sp.scheme or "http"
    host = sp.hostname or "localhost"
    base_path = sp.path.rstrip("/")
    port = str(sp.port or "")

    peak = model.load_profile.peak_users
    total = model.load_profile.total_seconds
    ramp = max(1, int(total * 0.2))
    fractions = model.normalised_weights()
    per_scenario = _largest_remainder(peak, fractions)

    thread_groups = []
    for sc, vus in zip(model.scenarios, per_scenario, strict=False):
        samplers = "\n".join(_http_sampler(st, host, base_path, scheme, port) for st in sc.steps)
        thread_groups.append(f'''      <ThreadGroup guiclass="ThreadGroupGui" testclass="ThreadGroup" testname="{_label(sc.name)}" enabled="true">
        <stringProp name="ThreadGroup.num_threads">{vus}</stringProp>
        <stringProp name="ThreadGroup.ramp_time">{ramp}</stringProp>
        <boolProp name="ThreadGroup.scheduler">true</boolProp>
        <stringProp name="ThreadGroup.duration">{total}</stringProp>
        <elementProp name="ThreadGroup.main_controller" elementType="LoopController">
          <boolProp name="LoopController.continue_forever">true</boolProp>
          <intProp name="LoopController.loops">-1</intProp>
        </elementProp>
      </ThreadGroup>
      <hashTree>
{samplers}
      </hashTree>''')

    groups_xml = "\n".join(thread_groups)
    # XML comments may not contain "--".
    note = experimental_header("jmeter", "").replace("--", "- -").rstrip()
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<!--
{note}
-->
<jmeterTestPlan version="1.2" properties="5.0" jmeter="5.6">
  <hashTree>
    <TestPlan guiclass="TestPlanGui" testclass="TestPlan" testname="{_label(model.target_base_url)} load test" enabled="true">
      <boolProp name="TestPlan.functional_mode">false</boolProp>
      <elementProp name="TestPlan.user_defined_variables" elementType="Arguments"/>
    </TestPlan>
    <hashTree>
{_bypass_header_manager(model)}{groups_xml}
    </hashTree>
  </hashTree>
</jmeterTestPlan>
'''
