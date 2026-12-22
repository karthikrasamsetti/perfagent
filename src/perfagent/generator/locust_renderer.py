"""Deterministic Locust renderer: LoadModel -> runnable Locust script.

No LLM. Same input always yields the same output. This is pure templating plus a
little arithmetic to turn the load profile into Locust LoadTestShape stages.

Experimental: each journey becomes a SequentialTaskSet so steps run in order, with
captures, checks, headers, data rows and think time handled by a small runtime in
the generated file. See generator/catalog.py for the known gaps.
"""

from __future__ import annotations

import math
import re

from jinja2 import Environment, PackageLoader, StrictUndefined

from perfagent.contracts.load_model import LoadModel
from perfagent.generator.catalog import experimental_header
from perfagent.generator.k6_data import uses_data

# Renders Python, not HTML; each value is written with repr.
_env = Environment(  # nosec B701
    loader=PackageLoader("perfagent.generator", "templates"),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
    trim_blocks=True,
    lstrip_blocks=True,
)


def _identifier(text: str, fallback: str) -> str:
    """Turn an arbitrary label into a safe Python identifier."""
    cleaned = re.sub(r"\W+", "_", text.strip(), flags=re.ASCII).strip("_")
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = f"_{cleaned}"
    return cleaned


def _class_name(name: str, index: int) -> str:
    ident = _identifier(name, f"scenario_{index}")
    return "".join(part.capitalize() for part in ident.split("_")) or f"Scenario{index}"


def _doc_text(text: str) -> str:
    """Text that is safe inside a triple-quoted docstring on one line."""
    return " ".join(text.replace('"', "'").replace("\\", "/").splitlines())


def _literal(value, level: int = 0) -> str:
    """A readable Python literal for plain data (dicts, lists, strings, numbers, None)."""
    pad, inner = "    " * level, "    " * (level + 1)
    if isinstance(value, dict) and value:
        items = [f"{inner}{key!r}: {_literal(item, level + 1)}," for key, item in value.items()]
        return "{\n" + "\n".join(items) + f"\n{pad}}}"
    if isinstance(value, (list, tuple)) and value and any(isinstance(v, (dict, list)) for v in value):
        items = [f"{inner}{_literal(item, level + 1)}," for item in value]
        return "[\n" + "\n".join(items) + f"\n{pad}]"
    if isinstance(value, tuple):
        value = list(value)
    if isinstance(value, list):
        return "[" + ", ".join(_literal(item, level + 1) for item in value) + "]"
    return repr(value)


def _prepare_scenarios(model: LoadModel) -> list[dict]:
    scenarios = []
    # Names the generated file already uses; a journey class must not shadow them.
    used_classes = {
        "Journey",
        "HttpUser",
        "LoadTestShape",
        "SequentialTaskSet",
        "GeneratedLoadShape",
        "StopUser",
        "Path",
    }
    for i, sc in enumerate(model.scenarios):
        steps = []
        step_data = []
        used: set[str] = set()
        for j, st in enumerate(sc.steps):
            # SequentialTaskSet runs tasks in definition order; the numeric prefix
            # keeps names unique and makes the order obvious when reading the file.
            func = f"step_{j + 1}_{_identifier(st.name, 'request')}".lower()
            while func in used:
                func += "_"
            used.add(func)
            steps.append({"func_name": func, "name": st.name})
            step_data.append(
                {
                    "name": st.name,
                    "method": st.method.value,
                    "path": st.path,
                    "body": st.body,
                    "body_format": st.body_format,
                    "raw_body": st.raw_body,
                    "content_type": st.content_type,
                    "files": [
                        {
                            "field": part.field,
                            "filename": part.filename,
                            "content_type": part.content_type,
                            "content": part.content,
                            "encoding": part.encoding,
                        }
                        for part in st.files
                    ],
                    "graphql": st.graphql_query or "",
                    "extract": [{"var": e.var, "source": e.source, "path": e.path} for e in st.extract],
                    "checks": [{"kind": a.kind, "op": a.op, "path": a.path, "value": a.value} for a in st.assertions],
                }
            )
        class_name = _class_name(sc.name, i)
        while class_name in used_classes or class_name + "Journey" in used_classes:
            class_name += "_"
        used_classes.update({class_name, class_name + "Journey"})
        scenarios.append(
            {
                "class_name": class_name,
                "name": sc.name,
                "doc_name": _doc_text(sc.name),
                "weight": sc.weight,
                # Locust weights are integers; scale relative weights to whole numbers.
                "weight_int": max(1, round(sc.weight * 10)),
                "min_think": sc.think_time.min_seconds,
                "max_think": max(sc.think_time.min_seconds, sc.think_time.max_seconds),
                "steps": steps,
                "steps_literal": _literal(step_data, 1),
            }
        )
    return scenarios


def _shape_stages(model: LoadModel) -> list[dict]:
    """Convert absolute-duration stages into cumulative-time Locust shape entries."""
    stages = []
    cumulative = 0
    prev_users = 0
    for stage in model.load_profile.stages:
        cumulative += stage.duration_seconds
        # Spawn rate: reach the target change over this stage, at least 1/sec.
        delta = abs(stage.target_users - prev_users)
        spawn_rate = max(1, math.ceil(delta / max(1, stage.duration_seconds)))
        stages.append(
            {
                "cumulative": cumulative,
                "users": stage.target_users,
                "spawn_rate": spawn_rate,
            }
        )
        prev_users = stage.target_users
    return stages


def _rule_text(rule) -> str:
    scope = f" for journey {rule.journey!r}" if rule.journey else f" for tag {rule.tag!r}"
    return f"{rule.metric} {rule.op} {rule.value:g}{scope}"


def render_locust(model: LoadModel, filename: str = "locustfile.py") -> str:
    """Render a LoadModel to Locust script source (returns the file content)."""
    template = _env.get_template("locust.py.j2")
    peak = model.load_profile.peak_users
    total = model.load_profile.total_seconds
    data = model.data_file if uses_data(model) else None
    bypass = model.access.bypass_header if model.access else None
    # Whole-test and step rules are checked from Locust's statistics. Journey and tag rules have
    # no Locust equivalent: they are listed, never applied to the whole test instead.
    http_rules = [t for t in model.thresholds if not t.page and not t.browser_journey]
    checked = [t for t in http_rules if not t.tag and not t.journey]
    not_checked = [t for t in http_rules if t.tag or t.journey]
    return template.render(
        target_base_url=_doc_text(model.target_base_url),
        filename=_doc_text(filename),
        experimental_note=experimental_header("locust", "").rstrip(),
        profile_type=model.load_profile.type.value,
        peak_users=peak,
        total_seconds=total,
        spawn_rate=max(1, math.ceil(peak / max(1, total // 10 or 1))),
        headers_literal=_literal(dict(model.headers or {})),
        data_file_literal=repr(data.filename if data else None),
        data_format_literal=repr(data.source_format if data else "csv"),
        row_mode_literal=repr(data.row_mode if data else "random"),
        bypass_header=repr(bypass.name) if bypass else "",
        bypass_env=repr(bypass.env) if bypass else "",
        thresholds_literal=_literal([[t.metric, t.op, t.value, t.step] for t in checked]),
        not_checked_literal=_literal([_rule_text(t) for t in not_checked]),
        insecure_tls=bool(model.insecure_tls),
        scenarios=_prepare_scenarios(model),
        shape_stages=_shape_stages(model),
    )
