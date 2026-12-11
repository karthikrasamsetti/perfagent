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


def _gen_to_gatling(value: str) -> str:
    """Map our ${...} tokens to Gatling expressions where possible."""

    def repl(m):
        tok = m.group(1)
        if tok == "uuid":
            return "${java.util.UUID.randomUUID()}"  # replaced below into EL-safe form
        # Gatling EL uses #{var}; for generators we inline session expressions instead.
        base = tok.split("(")[0]
        return "#{" + base + "}"

    # For simplicity and determinism, convert ${x} -> #{x} (Gatling EL).
    return re.sub(r"\$\{([^}]+)\}", repl, value)


def _request(step) -> str:
    method = step.method.value.lower()
    lines = [f"    exec(http({_scala(step.name)})"]
    lines.append(f"      .{method}({_scala(_gen_to_gatling(step.path))})")
    if step.body_format == "raw" and step.raw_body:
        content_type = step.content_type or "text/plain"
        lines.append(f'      .header("Content-Type", {_scala(content_type)})')
        lines.append(f"      .body(StringBody({_scala(_gen_to_gatling(step.raw_body))}))")
    elif step.body:
        lines.append('      .header("Content-Type", "application/json")')
        lines.append(f"      .body(StringBody({_scala(_gen_to_gatling(json.dumps(step.body)))}))")
    # checks
    checks = ["status.in(200 to 399)"]
    for a in getattr(step, "assertions", []) or []:
        if a.kind == "status":
            if str(a.value).strip().isdigit():
                checks.append(f"status.is({int(str(a.value).strip())})")
        elif a.kind == "body_contains":
            checks.append(f"substring({_scala(a.value)}).exists")
        elif a.kind == "json_path":
            checks.append(f"jsonPath({_scala('$.' + a.path)}).is({_scala(a.value)})")
    lines.append("      .check(" + ", ".join(checks) + ")")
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
    .acceptHeader("application/json")

{scenarios}

  setUp(
{injects}
  ).protocols(httpProtocol)
   .maxDuration({total}.seconds)
}}
"""
    )
