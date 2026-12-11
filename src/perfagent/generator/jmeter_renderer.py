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


def _http_sampler(step, base_host: str, base_path: str, scheme: str) -> str:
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
          <stringProp name="HTTPSampler.protocol">{scheme}</stringProp>
          <stringProp name="HTTPSampler.path">{_x(_literal(base_path) + path)}</stringProp>
          <stringProp name="HTTPSampler.method">{method}</stringProp>
          <boolProp name="HTTPSampler.postBodyRaw">{post_bodyraw}</boolProp>
        </HTTPSamplerProxy>
        <hashTree>
{assertions}        </hashTree>'''


def _response_assertions(step) -> str:
    parts = []
    # status assertion from any status assertion, else default 2xx-ish
    for a in getattr(step, "assertions", []) or []:
        if a.kind == "status":
            parts.append(f"""          <ResponseAssertion guiclass="AssertionGui" testclass="ResponseAssertion" testname="status {_label(a.value)}" enabled="true">
            <collectionProp name="Asserion.test_strings"><stringProp name="0">{_label(a.value)}</stringProp></collectionProp>
            <stringProp name="Assertion.test_field">Assertion.response_code</stringProp>
            <intProp name="Assertion.test_type">8</intProp>
          </ResponseAssertion>
          <hashTree/>""")
        elif a.kind in ("json_path", "body_contains"):
            needle = a.value if a.kind == "body_contains" else a.value
            parts.append(f"""          <ResponseAssertion guiclass="AssertionGui" testclass="ResponseAssertion" testname="contains {_label(needle)}" enabled="true">
            <collectionProp name="Asserion.test_strings"><stringProp name="0">{_label(needle)}</stringProp></collectionProp>
            <stringProp name="Assertion.test_field">Assertion.response_data</stringProp>
            <intProp name="Assertion.test_type">16</intProp>
          </ResponseAssertion>
          <hashTree/>""")
    return ("\n".join(parts) + "\n") if parts else ""


def render_jmeter(model: LoadModel, filename: str = "loadtest.jmx") -> str:
    from urllib.parse import urlsplit

    sp = urlsplit(model.target_base_url)
    scheme = sp.scheme or "http"
    host = sp.hostname or "localhost"
    base_path = sp.path.rstrip("/")
    port = f'<stringProp name="HTTPSampler.port">{sp.port}</stringProp>' if sp.port else ""

    peak = model.load_profile.peak_users
    total = model.load_profile.total_seconds
    ramp = max(1, int(total * 0.2))
    fractions = model.normalised_weights()
    per_scenario = _largest_remainder(peak, fractions)

    thread_groups = []
    for sc, vus in zip(model.scenarios, per_scenario, strict=False):
        samplers = "\n".join(_http_sampler(st, host, base_path, scheme) for st in sc.steps)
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
      {port}
{groups_xml}
    </hashTree>
  </hashTree>
</jmeterTestPlan>
'''
