"""Deterministic Gatling renderer: LoadModel -> a runnable Gatling simulation (Scala).

Gatling is popular for high-performance load testing. This produces a standard
Gatling simulation: one scenario per journey, HTTP requests per step, checks for
status/assertions, and an injection profile sized by weight. No LLM — pure templating.

Dynamic generators map to Gatling feeders/session functions where clean; otherwise a
Gatling EL expression `#{var}` is emitted for the user to wire up. k6 remains the
primary tool; this is for teams standardized on Gatling.
"""

from __future__ import annotations

import json
import re

from perfagent.contracts.load_model import LoadModel
from perfagent.generator.catalog import experimental_header


def _ident(text: str, fallback: str) -> str:
    cleaned = re.sub(r"\W+", "_", text.strip()).strip("_")
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = "s_" + cleaned
    return cleaned


def _scala(value) -> str:
    """A Scala string literal: every quote, backslash and control character escaped.

    Plan text (names, paths, bodies, checks) comes from users, imports and the AI,
    so it must never be able to close the string and add Scala code.
    """
    out = []
    for ch in str(value):
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 0x20 or ord(ch) == 0x7F or ch in "\u2028\u2029":
            out.append(f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _comment(value) -> str:
    """Text for a // comment: line breaks of every kind become spaces."""
    return " ".join(str(value).splitlines())


def _el_literal(text) -> str:
    """Plan text Gatling will not evaluate: a literal "#{" is written "##{" (Gatling's EL escape)."""
    return str(text).replace("#{", "##{")


_TOKEN = re.compile(r"\$\{([^}]+)\}")
_RANDOM_INT = re.compile(r"randomInt\(\s*(-?\d{1,9})\s*,\s*(-?\d{1,9})\s*\)")
_SESSION_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMBER = re.compile(r"-?\d+(\.\d+)?")
_STATUS_OPS = {"eq": "is", "ne": "not", "lt": "lt", "gt": "gt"}


def _gen_to_gatling(value: str) -> str:
    """Map our ${...} tokens to Gatling EL; every other character stays literal text.

    Built-in generators become Gatling's own EL functions; anything else becomes a #{name}
    session reference for the user to set (a feeder or a saveAs capture)."""

    def token(tok: str) -> str | None:
        tok = tok.strip()
        if tok == "uuid":
            return "#{randomUuid()}"
        if tok == "timestamp":
            return "#{currentTimeMillis()}"
        match = _RANDOM_INT.fullmatch(tok)
        if match:
            return f"#{{randomInt({match.group(1)},{match.group(2)})}}"
        name = tok.split("(")[0].strip()
        return "#{" + name + "}" if _SESSION_NAME.fullmatch(name) else None

    out, last = [], 0
    for match in _TOKEN.finditer(value):
        out.append(_el_literal(value[last : match.start()]))
        mapped = token(match.group(1))
        out.append(mapped if mapped is not None else _el_literal(match.group(0)))
        last = match.end()
    out.append(_el_literal(value[last:]))
    return "".join(out)


def _check(a) -> str | None:
    """The Gatling check with the same meaning as one assertion, or None when there is none."""
    value = str(a.value).strip()
    if a.kind == "status":
        return f"status.{_STATUS_OPS[a.op]}({int(value)})" if value.isdigit() and a.op in _STATUS_OPS else None
    if a.kind == "body_contains":
        return f"substring({_scala(_el_literal(a.value))}).exists"
    if a.kind == "not_contains":
        return f"substring({_scala(_el_literal(a.value))}).notExists"
    if a.kind == "response_time" and a.op == "lt" and value.isdigit():
        return f"responseTimeInMillis.lt({int(value)})"
    if a.kind == "json_path" and a.path:
        path = _scala(_el_literal("$." + a.path))
        if a.op == "exists":
            return f"jsonPath({path}).exists"
        if a.op == "eq":
            return f"jsonPath({path}).is({_scala(_el_literal(a.value))})"
        if a.op == "ne":
            return f"jsonPath({path}).not({_scala(_el_literal(a.value))})"
        if a.op in ("lt", "gt") and _NUMBER.fullmatch(value):
            return f"jsonPath({path}).ofType[Double].{a.op}({float(value)})"
    return None


def _request(step) -> str:
    method = step.method.value.lower()
    lines = [f"    exec(http({_scala(_el_literal(step.name))})"]
    lines.append(f"      .{method}({_scala(_gen_to_gatling(step.path))})")
    if step.body_format == "raw" and step.raw_body:
        content_type = step.content_type or "text/plain"
        lines.append(f'      .header("Content-Type", {_scala(_el_literal(content_type))})')
        lines.append(f"      .body(StringBody({_scala(_gen_to_gatling(step.raw_body))}))")
    elif step.body:
        lines.append('      .header("Content-Type", "application/json")')
        lines.append(f"      .body(StringBody({_scala(_gen_to_gatling(json.dumps(step.body)))}))")
    checks, skipped = [], []
    for a in getattr(step, "assertions", []) or []:
        check = _check(a)
        if check is None:
            skipped.append(a.label)
        else:
            checks.append(check)
    # Gatling drops its default status check once a request has one; keep 2xx/3xx otherwise.
    if not any(check.startswith("status.") for check in checks):
        checks.insert(0, "status.in(200 to 399)")
    lines.append("      .check(" + ", ".join(checks) + ")")
    if skipped:
        # A check with no Gatling equivalent is listed, never replaced by a different one.
        lines.append(f"      // not translated: {_comment('; '.join(skipped))}")
    lines.append("    )")
    return "\n".join(lines)


def render_gatling(model: LoadModel, filename: str = "LoadSimulation.scala") -> str:
    peak = model.load_profile.peak_users
    total = model.load_profile.total_seconds
    ramp = max(1, int(total * 0.2))
    fractions = model.normalised_weights()

    scenario_defs = []
    inject_lines = []
    for i, (sc, frac) in enumerate(zip(model.scenarios, fractions, strict=False)):
        var = _ident(sc.name, f"scenario{i}")
        think = sc.think_time
        body = []
        for st in sc.steps:
            body.append(_request(st))
            body.append(f"    .pause({think.min_seconds}, {think.max_seconds})")
        # chain the scenario: scenario("X").exec(...).pause(...)
        chained = []
        for b in body:
            b2 = b.lstrip()
            if b2.startswith("exec(") or b2.startswith(".pause"):
                chained.append("    ." + b2 if b2.startswith("exec(") else "    " + b2)
            else:
                chained.append("    " + b2)
        scn = f"  val {var} = scenario({_scala(sc.name)})\n" + "\n".join(chained)
        scenario_defs.append(scn)
        users = max(1, round(peak * frac))
        inject_lines.append(f"    {var}.inject(rampUsers({users}).during({ramp}.seconds))")

    scenarios = "\n\n".join(scenario_defs)
    injects = ",\n".join(inject_lines)

    bypass = model.access.bypass_header if model.access else None
    # The bot protection bypass header (F6): its value is read from the environment where Gatling runs.
    bypass_line = f'\n    .header({_scala(bypass.name)}, sys.env.getOrElse({_scala(bypass.env)}, ""))' if bypass else ""
    note = experimental_header("gatling", "//")
    return (
        note
        + f"""import io.gatling.core.Predef._
import io.gatling.http.Predef._
import scala.concurrent.duration._

// Auto-generated Gatling simulation. Target: {_comment(model.target_base_url)}
class LoadSimulation extends Simulation {{

  val httpProtocol = http
    .baseUrl({_scala(model.target_base_url)})
    .acceptHeader("application/json"){bypass_line}

{scenarios}

  setUp(
{injects}
  ).protocols(httpProtocol)
   .maxDuration({total}.seconds)
}}
"""
    )
