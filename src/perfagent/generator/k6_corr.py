"""Correlation helpers for the k6 renderer.

Decides which ${name} placeholders are captured variables (reference vars.name) vs
data-file columns (reference row.name), and emits the k6 capture code for extracts.
"""

from __future__ import annotations

import json
import re

from perfagent.contracts.secret_refs import REFERENCE, has_reference, whole_reference
from perfagent.generator.generators import generator_js, is_generator

_POSTMAN = re.compile(r"\{\{\s*([A-Za-z_$][A-Za-z0-9_$]*(?:\([^}]*\))?)\s*\}\}")


def _normalize_postman(text):
    """Convert Postman {{var}} / {{$randomX}} to our ${var} / ${randomX} syntax."""
    return _POSTMAN.sub(lambda m: "${" + m.group(1).lstrip("$") + "}", text)


_PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*(?:\([^}]*\))?)\}")
# A ${name} placeholder (group 1) or a secret reference (F8): ${secret:NAME} or ${env:PERF_FILL_NAME}.
_PLACEHOLDER_OR_REF = re.compile(_PLACEHOLDER.pattern + "|" + REFERENCE.pattern)


def _env_js(name: str) -> str:
    """A hidden value (F6, F8): only its name is in the script, read where k6 runs."""
    return f"(__ENV.{name} || '')"


def captured_vars(model) -> set[str]:
    """All variable names captured by any step's extract across the model."""
    out: set[str] = set()
    for sc in model.scenarios:
        for st in sc.steps:
            for ex in getattr(st, "extract", []) or []:
                out.add(ex.var)
    auth = getattr(model, "auth", None)
    if auth is not None:
        out.add(auth.var)  # the sign-in helper keeps its token in vars.<var>
    return out


def uses_correlation(model) -> bool:
    return bool(captured_vars(model))


def _ref(name: str, cap: set[str], has_data: bool = True) -> str:
    """How a ${name} reference renders:
    - a generator (uuid, randomInt(...), ...) -> its JS expression
    - a captured correlation variable        -> vars.name
    - a data-file column (when a data file exists) -> row.name
    - otherwise (unknown ${name}, no data file) -> '' (safe; avoids a crash)
    """
    gen = generator_js(name) if is_generator(name) else None
    if gen is not None:
        return gen
    base = name.split("(")[0]  # strip any args for the var/column name
    if base in cap:
        return f"vars.{base}"
    if has_data:
        return f"row.{base}"
    # No data file and not a captured var or generator — a reference we can't resolve.
    # Emit an empty string rather than row.X (which would throw: row is undefined).
    return "''"


def _template_text(text: str, cap: set[str], has_data: bool, refs: bool = False) -> str:
    """Escape literal segments and render only supported placeholder syntax. With ``refs``, a
    secret reference renders as ${(__ENV.PERF_FILL_X || '')}; without it, it stays literal text."""
    parts = []
    end = 0
    for match in (_PLACEHOLDER_OR_REF if refs else _PLACEHOLDER).finditer(text):
        parts.append(_escape_template_segment(text[end : match.start()]))
        if match.group(1) is None:
            parts.append("${" + _env_js(whole_reference(match.group(0))) + "}")
        else:
            parts.append("${" + _ref(match.group(1), cap, has_data) + "}")
        end = match.end()
    parts.append(_escape_template_segment(text[end:]))
    return "".join(parts)


def _escape_template_segment(text: str) -> str:
    return json.dumps(text)[1:-1].replace('"', '"').replace("`", "\\`").replace("${", "\\${")


def path_expr(path: str, cap: set[str], has_data: bool = True) -> str:
    return _template_text(_normalize_postman(path), cap, has_data)


def raw_body_expr(text: str, cap: set[str], has_data: bool = True) -> str:
    """A raw body's template text: placeholders and secret references (F8)."""
    return _template_text(_normalize_postman(text), cap, has_data, refs=True)


def body_expr(body: dict | None, cap: set[str], has_data: bool = True, refs: bool = False) -> str:
    """Render request values, interpolating strings without treating them as code. With ``refs``
    (request bodies, F8) a secret reference reads its value from __ENV where k6 runs."""

    def render(value) -> str:
        if isinstance(value, dict):
            return "{" + ", ".join(f"{json.dumps(key)}: {render(item)}" for key, item in value.items()) + "}"
        if isinstance(value, list):
            return "[" + ", ".join(render(item) for item in value) + "]"
        if isinstance(value, str):
            value = _normalize_postman(value)
            match = _PLACEHOLDER.fullmatch(value)
            if match:
                return _ref(match.group(1), cap, has_data)
            if refs and (env := whole_reference(value)):
                return _env_js(env)
            if _PLACEHOLDER.search(value) or (refs and has_reference(value)):
                return "`" + _template_text(value, cap, has_data, refs) + "`"
        return json.dumps(value)

    return render(body or {})


def headers_expr(headers: dict, cap: set[str], has_data: bool = True) -> str:
    parts = []
    for key, value in headers.items():
        if env := whole_reference(value):
            # A hidden value (F6, F8): only its name is in the script, read where k6 runs.
            rendered = _env_js(env)
        elif isinstance(value, str) and (_PLACEHOLDER.search(value) or has_reference(value)):
            rendered = "`" + _template_text(value, cap, has_data, refs=True) + "`"
        else:
            rendered = json.dumps(value)
        parts.append(f"{json.dumps(key)}: {rendered}")
    return "{ " + ", ".join(parts) + " }"


def _json_path_to_k6(path: str) -> str:
    """Convert a JSON path with array indices to k6's dotted form.

    k6's r.json() uses dot notation for arrays: data[0].id -> data.0.id
    """
    return path.replace("[", ".").replace("]", "")


def extract_code(step, indent: str = "      ") -> str:
    """Emit k6 capture lines for a step's extracts (reads from `res`).

    Supports four sources:
      - json   -> res.json('path')   (arrays: data[0].id -> data.0.id)
      - header -> res.headers['Header-Name']
      - cookie -> res.cookies['name'][0].value
      - regex  -> first capture group of a pattern matched against the body
    """
    lines = []
    for ex in getattr(step, "extract", []) or []:
        source = getattr(ex, "source", "json")
        if source == "header":
            expr = f"res.headers[{json.dumps(ex.path)}]"
        elif source == "cookie":
            expr = (
                f"(res.cookies[{json.dumps(ex.path)}] && res.cookies[{json.dumps(ex.path)}][0] "
                f"? res.cookies[{json.dumps(ex.path)}][0].value : '')"
            )
        elif source == "regex":
            # match the pattern against the body, take capture group 1
            pat = json.dumps(ex.path)
            lines.append(
                f"{indent}try {{ var _m_{ex.var} = (res.body || '').match(new RegExp({pat})); "
                f"vars.{ex.var} = _m_{ex.var} ? _m_{ex.var}[1] : ''; }} "
                f"catch (e) {{ vars.{ex.var} = ''; }}"
            )
            continue
        elif getattr(ex, "pick", "value") == "random":
            # A random item from a JSON list (path empty = the body itself is the list),
            # or one field of that item.
            getter = f"res.json({json.dumps(_json_path_to_k6(ex.path))})" if ex.path else "res.json()"
            field = [part for part in _json_path_to_k6(ex.item_field).split(".") if part]
            lines.append(
                f"{indent}try {{ const _list_{ex.var} = {getter}; "
                f"const _item_{ex.var} = Array.isArray(_list_{ex.var}) && _list_{ex.var}.length "
                f"? _list_{ex.var}[Math.floor(Math.random() * _list_{ex.var}.length)] : undefined; "
                f"const _value_{ex.var} = {json.dumps(field)}.reduce((node, key) => "
                f"node === undefined || node === null ? undefined : node[key], _item_{ex.var}); "
                f"vars.{ex.var} = _value_{ex.var} === undefined || _value_{ex.var} === null ? '' : _value_{ex.var}; }} "
                f"catch (e) {{ vars.{ex.var} = ''; }}"
            )
            continue
        else:  # json (with array-index support)
            expr = f"res.json({json.dumps(_json_path_to_k6(ex.path))})"
        lines.append(f"{indent}try {{ vars.{ex.var} = {expr}; }} catch (e) {{ vars.{ex.var} = ''; }}")
    return "\n".join(lines)


def headers_from_env(headers: dict) -> bool:
    """True if any header value reads a hidden value: ${env:PERF_FILL_NAME} or ${secret:NAME},
    whole or inside text such as 'Bearer ${secret:API_TOKEN}'."""
    return any(has_reference(v) for v in headers.values())


def headers_dynamic(headers: dict) -> bool:
    """True if any header value contains a ${name} reference (needs per-request build)."""
    return any(isinstance(v, str) and _PLACEHOLDER.search(v) for v in headers.values())


RESPONSE_SHAPE_HELPER = """const perfagentResponseShapes = new Map();
function perfagentCheckResponseShape(response, schema) {
  try {
    if (!perfagentResponseShapes.has(schema)) perfagentResponseShapes.set(schema, JSON.parse(schema));
    return perfagentMatchesShape(response.json(), perfagentResponseShapes.get(schema));
  } catch (e) {
    return false;
  }
}
function perfagentMatchesShape(value, shape) {
  if (value === null) return shape.nullable === true || shape.type === 'null';
  if (shape.type === 'object') {
    if (typeof value !== 'object' || Array.isArray(value)) return false;
    const owns = key => Object.prototype.hasOwnProperty.call(value, key);
    return (shape.required || []).every(owns) && Object.entries(shape.properties || {}).every(
      ([key, rule]) => !owns(key) || perfagentMatchesShape(value[key], rule));
  }
  if (shape.type === 'array') {
    return Array.isArray(value) && value.every(item => perfagentMatchesShape(item, shape.items));
  }
  if (shape.type === 'integer') return Number.isInteger(value);
  if (shape.type === 'number') return Number.isFinite(value);
  return typeof value === shape.type;
}"""


def assertion_checks(step) -> str:
    """Emit k6 check() entries for a step's assertions. Returns the JS object body."""
    import json as _json

    parts = []
    for a in getattr(step, "assertions", []) or []:
        kind = a.kind
        op = a.op
        val = a.value
        path = a.path
        if kind == "status":
            # numeric status comparison
            cmp = {"eq": "===", "ne": "!==", "gt": ">", "lt": "<"}.get(op, "===")
            label = a.label
            parts.append(
                f"{_json.dumps(label)}: (r) => r.status {cmp} {int(val) if str(val).lstrip('-').isdigit() else 0}"
            )
        elif kind == "json_path":
            getter = f"r.json({_json.dumps(_json_path_to_k6(path))})"
            label = a.label
            comparison = "true"
            if op == "contains":
                comparison = f"String(field).includes({_json.dumps(val)})"
            elif op in ("gt", "lt"):
                cmp = ">" if op == "gt" else "<"
                comparison = f"Number(field) {cmp} {_num(val)}"
            elif op in ("eq", "ne"):
                cmp = "===" if op == "eq" else "!=="
                comparison = f"String(field) {cmp} {_json.dumps(val)}"
            parts.append(
                f"{_json.dumps(label)}: (r) => {{ try {{ const field = {getter}; "
                f"return field !== undefined && {comparison}; }} catch(e) {{ return false; }} }}"
            )
        elif kind == "body_contains":
            label = a.label
            parts.append(f"{_json.dumps(label)}: (r) => r.body && r.body.includes({_json.dumps(val)})")
        elif kind == "not_contains":
            label = a.label
            parts.append(f"{_json.dumps(label)}: (r) => !(r.body && r.body.includes({_json.dumps(val)}))")
        elif kind == "json_shape":
            shape = _json.dumps(val)
            parts.append(f"{_json.dumps(a.label)}: (r) => perfagentCheckResponseShape(r, {shape})")
        elif kind == "response_time":
            label = a.label
            parts.append(f"{_json.dumps(label)}: (r) => r.timings.duration < {_num(val)}")
    return ", ".join(parts)


def _num(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() else f
    except (ValueError, TypeError):
        return 0


def wait_condition_js(wait) -> str:
    """The JS predicate `(r) => ...` for a wait-until condition (same rules as a check)."""
    from types import SimpleNamespace

    entry = assertion_checks(SimpleNamespace(assertions=[wait]))
    prefix = json.dumps(wait.label) + ": "
    if not entry.startswith(prefix):  # pragma: no cover - assertion_checks changed shape
        raise ValueError("could not build the wait-until condition")
    return entry[len(prefix) :]
