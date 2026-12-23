"""Generator stage: render a LoadModel to a runnable script for a chosen tool.

Adding a new tool = adding one renderer here and one entry in _RENDERERS. Nothing
else in the pipeline changes - this is the "one plan, any tool" seam.

k6 is the primary/default tool and the only one with a live runner. Locust, JMeter,
and Gatling scripts are generated and downloadable - run them in their own tooling.
"""

from __future__ import annotations

from collections.abc import Callable

from perfagent.contracts.artifacts import PlanArtifact, ScriptArtifact
from perfagent.contracts.load_model import LoadModel
from perfagent.contracts.secret_refs import SecretsNeedK6, request_refs
from perfagent.generator.gatling_renderer import render_gatling
from perfagent.generator.jmeter_renderer import render_jmeter
from perfagent.generator.k6_renderer import render_k6
from perfagent.generator.locust_renderer import render_locust

# tool -> (default filename, render function)
_RENDERERS: dict[str, tuple[str, Callable[[LoadModel, str], str]]] = {
    "k6": ("loadtest.js", render_k6),
    "locust": ("locustfile.py", render_locust),
    "jmeter": ("loadtest.jmx", render_jmeter),
    "gatling": ("LoadSimulation.scala", render_gatling),
}

DEFAULT_TOOL = "k6"


def supported_tools() -> list[str]:
    # k6 first (primary), then the rest.
    return ["k6"] + sorted(t for t in _RENDERERS if t != "k6")


def render(model: LoadModel, tool: str = DEFAULT_TOOL) -> tuple[str, str]:
    """Render a LoadModel for `tool`. Returns (filename, content)."""
    key = tool.lower()
    if key != "k6" and request_refs(model):
        # JMeter, Gatling and Locust drop or send literally what they cannot read from the environment.
        raise SecretsNeedK6()
    if key != "k6" and model.auth is not None and model.auth.kind in ("sign_in", "browser_capture"):
        raise ValueError("Signing test accounts in (with sessions and MFA) currently supports k6 only.")
    if (model.load_profile.arrival_rate or model.load_profile.executor_options) and key != "k6":
        raise ValueError("This traffic schedule currently supports k6 only.")
    if key != "k6" and any(
        check.kind == "json_shape" for journey in model.scenarios for step in journey.steps for check in step.assertions
    ):
        raise ValueError(
            "JSON response shape checks require k6. Remove the shape check before exporting to another engine."
        )
    if key != "k6" and any(step.kind == "websocket" for journey in model.scenarios for step in journey.steps):
        raise ValueError("WebSocket steps are only supported in k6. Remove them before exporting to another engine.")
    if key != "k6" and any(step.kind == "grpc" for journey in model.scenarios for step in journey.steps):
        raise ValueError("gRPC steps are only supported in k6. Remove them before exporting to another engine.")
    if key not in _RENDERERS:
        raise ValueError(f"unsupported tool {tool!r}; supported: {', '.join(supported_tools())}")
    filename, fn = _RENDERERS[key]
    if model.script_filename:
        if not model.script_filename.endswith("." + filename.rsplit(".", 1)[-1]):
            raise ValueError(f"The filename for {key} must end in .{filename.rsplit('.', 1)[-1]}.")
        filename = model.script_filename
    content = fn(model, filename)
    return filename, content


def generate_script(plan: PlanArtifact, tool: str = DEFAULT_TOOL) -> ScriptArtifact:
    """Render from a PlanArtifact, preserving lineage back to the plan."""
    filename, content = render(plan.load_model, tool)
    return ScriptArtifact(
        plan_id=plan.id,
        tool=tool.lower(),
        filename=filename,
        content=content,
    )


__all__ = ["render", "generate_script", "supported_tools", "DEFAULT_TOOL"]
