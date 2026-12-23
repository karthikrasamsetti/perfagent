"""Secret references in a plan (F8): ``${secret:NAME}``.

``${secret:NAME}`` and ``${env:PERF_FILL_NAME}`` are two spellings of one value: a store secret
named ``API_KEY`` reaches k6 as ``PERF_FILL_API_KEY``, so F6, the export lists, CI secret mapping
and the ``.env`` fallback all keep one set of names. Only the name is ever in a plan.

Allowed places: plan and step header values (whole, or inside text such as ``Bearer ${secret:X}``),
JSON body string values and ``raw_body``, ``auth.client_secret`` (whole value), and every place F6
reads ``${env:PERF_FILL_*}``: sign-in fields, the MFA seed and browser fill values (whole value).
Everywhere else ``${secret:...}`` is refused by ``LoadModel``, with an error that names the field.

The ``${env:PERF_FILL_*}`` spelling keeps its F6 meaning and is not refused anywhere, so plans saved
before F8 still load. This module imports nothing from the rest of PerfAgent, so the contract, the
renderers, the export and the AI guardrails can all use it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator

FILL_PREFIX = "PERF_FILL_"
NAME_PATTERN = r"[A-Z][A-Z0-9_]{0,39}"
SECRET_NAME = re.compile(rf"^{NAME_PATTERN}$")

# One reference, either spelling. Group 1: a store name; group 2: a PERF_FILL_ name.
REFERENCE = re.compile(rf"\$\{{(?:secret:({NAME_PATTERN})|env:({FILL_PREFIX}[A-Z0-9_]{{1,40}}))\}}")
_SECRET_START = "${secret:"
_ANY_SECRET = re.compile(r"\$\{secret:[^}]*\}?")
_BARE_FILL = re.compile(rf"(?<![A-Za-z0-9_]){FILL_PREFIX}[A-Z0-9_]{{1,40}}")

ALLOWED_PLACES = "header values, request bodies, the OAuth client secret, sign-in fields and browser fill values"
NAME_RULE = (
    "A secret name uses capital letters, digits and _, starts with a letter and has at most "
    "40 characters, like ${secret:API_KEY}."
)
NON_K6_MESSAGE = "Secrets can be used in k6 tests only for now"
# What drafts and plan responses show instead of a plain OAuth client secret (B-4). Saving or
# approving the plan swaps it back from the saved plan; the value is never sent to the browser.
KEPT_CLIENT_SECRET = "${kept:client_secret}"
PLAIN_CLIENT_SECRET_MESSAGE = "Put the client secret in the secret store and use ${secret:NAME}, or keep the saved one."
NOTHING_KEPT_MESSAGE = (
    "There is no saved client secret to keep. Put the client secret in the secret store and use ${secret:NAME}."
)
INVENTED_MESSAGE = "The AI added a secret it was not given."


class SecretsNeedK6(ValueError):
    """A JMeter, Gatling or Locust script was asked for a plan that sends secret references."""

    def __init__(self):
        super().__init__(NON_K6_MESSAGE + ". Choose k6, or take the secrets out of the headers and bodies first.")


class PlainClientSecret(ValueError):
    """A plain OAuth client secret was typed in, or the kept marker has no saved value behind it."""

    def __init__(self, message: str = PLAIN_CLIENT_SECRET_MESSAGE):
        super().__init__(message)


class InventedSecret(ValueError):
    """An AI step returned a secret reference that was not in what it was given."""

    def __init__(self, message: str = INVENTED_MESSAGE):
        super().__init__(message)


def env_name(name: str) -> str:
    """The k6 environment name a store secret is sent as: API_KEY -> PERF_FILL_API_KEY."""
    return FILL_PREFIX + name


def _match_env(match: re.Match) -> str:
    return env_name(match.group(1)) if match.group(1) else match.group(2)


def whole_reference(value) -> str | None:
    """The PERF_FILL_ name when ``value`` is exactly one reference, else None."""
    if not isinstance(value, str):
        return None
    match = REFERENCE.fullmatch(value)
    return _match_env(match) if match else None


def is_reference(value) -> bool:
    return whole_reference(value) is not None


def has_reference(value) -> bool:
    return isinstance(value, str) and REFERENCE.search(value) is not None


def text_names(text: str) -> set[str]:
    """PERF_FILL_ names of every reference inside ``text``."""
    return {_match_env(m) for m in REFERENCE.finditer(text)} if isinstance(text, str) else set()


def _strings(value) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _strings(item)


def request_refs(model) -> set[str]:
    """References in what the HTTP requests send: plan and step headers, bodies, raw bodies and
    the OAuth client secret. These are the places a non-k6 script would have to fill."""
    names: set[str] = set()
    for value in (getattr(model, "headers", None) or {}).values():
        names |= text_names(value)
    for scenario in getattr(model, "scenarios", None) or []:
        for step in scenario.steps:
            for value in (step.headers or {}).values():
                names |= text_names(value)
            for value in _strings(step.body):
                names |= text_names(value)
            names |= text_names(step.raw_body or "")
    auth = getattr(model, "auth", None)
    if auth is not None and getattr(auth, "kind", "") == "client_credentials":
        if name := whole_reference(auth.client_secret):
            names.add(name)
    return names


def refs_in(model) -> set[str]:
    """PERF_FILL_ names of every reference in a plan, either spelling: the request places of
    ``request_refs`` plus sign-in fields, the MFA seed and browser fill values."""
    if model is None:
        return set()
    names = request_refs(model)
    auth = getattr(model, "auth", None)
    kind = getattr(auth, "kind", "") if auth is not None else ""
    if kind == "sign_in":
        for value in auth.fields.values():
            names |= _whole_names(value)
        if auth.mfa:
            names |= _whole_names(auth.mfa.seed)
    steps = list(auth.steps) if kind == "browser_capture" else []
    browser = getattr(model, "browser", None)
    for journey in browser.journeys if browser else []:
        steps += journey.steps
    for step in steps:
        if step.kind == "fill":
            names |= _whole_names(step.value)
    return names


def _whole_names(value: str) -> set[str]:
    name = whole_reference(value)
    return {name} if name else set()


# ---------------------------------------------------------------- plain client secret (B-4)


def is_plain_client_secret(value) -> bool:
    """True for a typed OAuth client secret: not empty, not a reference and not the kept marker."""
    return isinstance(value, str) and bool(value) and value != KEPT_CLIENT_SECRET and not is_reference(value)


def plain_secret_fields(model) -> list[str]:
    """Fields of a plan that hold a secret as plain text: ``auth.client_secret`` for now.

    The contract still accepts a plain client secret so old plans and their snapshots validate
    and run; readiness and Review use this to warn, and "Move to secret store" to fix it."""
    auth = getattr(model, "auth", None) if model is not None else None
    if auth is not None and getattr(auth, "kind", "") == "client_credentials":
        if is_plain_client_secret(auth.client_secret):
            return ["auth.client_secret"]
    return []


def hide_client_secrets(value):
    """A copy of plan JSON (a dict, list, or anything inside one) where every ``auth`` object's
    plain ``client_secret`` is the kept marker. For drafts and plan responses."""
    if isinstance(value, dict):
        out = {key: hide_client_secrets(item) for key, item in value.items()}
        auth = out.get("auth")
        if isinstance(auth, dict) and is_plain_client_secret(auth.get("client_secret")):
            out["auth"] = {**auth, "client_secret": KEPT_CLIENT_SECRET}
        return out
    if isinstance(value, list):
        return [hide_client_secrets(item) for item in value]
    return value


def hide_model_client_secret(model):
    """A copy of a LoadModel with a plain client secret replaced by the kept marker."""
    if not plain_secret_fields(model):
        return model
    return model.model_copy(update={"auth": model.auth.model_copy(update={"client_secret": KEPT_CLIENT_SECRET})})


def kept_client_secret(value, saved) -> str:
    """The client secret to store when ``value`` comes from the browser and ``saved`` is what the
    plan holds now. The marker becomes the saved value; a plain value is refused unless it is the
    saved one (an older page may still send it back). Raises ``PlainClientSecret``."""
    if value == KEPT_CLIENT_SECRET:
        if not isinstance(saved, str) or not saved or saved == KEPT_CLIENT_SECRET:
            raise PlainClientSecret(NOTHING_KEPT_MESSAGE)
        return saved
    if is_plain_client_secret(value) and value != saved:
        raise PlainClientSecret()
    return value


# ------------------------------------------------------------------------------ places


def _walk(value, path: tuple) -> Iterator[tuple[tuple, str, bool]]:
    """(path, text, is_key) for every string in a plan: field values and dictionary keys."""
    from pydantic import BaseModel

    if isinstance(value, str):
        yield path, value, False
    elif isinstance(value, BaseModel):
        for name in type(value).model_fields:
            yield from _walk(getattr(value, name, None), (*path, name))
    elif isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str):
                yield (*path, key), key, True
            yield from _walk(item, (*path, key))
    elif isinstance(value, list | tuple):
        for index, item in enumerate(value):
            yield from _walk(item, (*path, index))


def _place(path: tuple) -> str | None:
    """'text' where a reference may sit inside text, 'whole' where it must be the whole value,
    None where references are refused."""
    match path:
        case ("headers", _):
            return "text"
        case ("scenarios", int(), "steps", int(), "headers", _):
            return "text"
        case ("scenarios", int(), "steps", int(), "raw_body"):
            return "text"
        case ("scenarios", int(), "steps", int(), "body", *_):
            return "text"
        case ("auth", "client_secret") | ("auth", "fields", _) | ("auth", "mfa", "seed"):
            return "whole"
        case ("auth", "steps", int(), "value") | ("browser", "journeys", int(), "steps", int(), "value"):
            return "whole"
    return None


def _label(model, path: tuple) -> str:
    """A plain name for a field: "step 'Login', query parameter 'key'" or "auth.token_url"."""

    def dotted(parts) -> str:
        out = ""
        for part in parts:
            out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
        return out

    if len(path) >= 2 and path[0] == "scenarios" and isinstance(path[1], int):
        scenario = model.scenarios[path[1]]
        if len(path) >= 4 and path[2] == "steps" and isinstance(path[3], int):
            step = scenario.steps[path[3]]
            rest = path[4:]
            where = {
                "path": "the path",
                "name": "the step name",
                "query_params": "query parameter",
                "headers": "header",
                "body": "body field",
                "assertions": "a check",
                "wait_until": "the wait-until condition",
                "extract": "a saved value",
                "graphql_query": "the GraphQL query",
                "content_type": "the content type",
                "files": "an uploaded file",
                "tags": "a tag",
                "ws": "the WebSocket session",
                "grpc": "the gRPC call",
            }.get(rest[0] if rest else "", dotted(rest))
            if rest and rest[0] in ("query_params", "headers") and len(rest) > 1:
                where += f" {rest[1]!r}"
            if rest and rest[0] == "body" and len(rest) > 1:
                where += f" {dotted(rest[1:])!r}"
            return f"step {step.name!r}, {where}"
        return f"journey {scenario.name!r}, {dotted(path[2:]) or 'name'}"
    names = {
        ("target_base_url",): "the target address (target_base_url)",
        ("auth", "token_url"): "the token URL (auth.token_url)",
        ("auth", "url"): "the sign-in URL (auth.url)",
        ("auth", "refresh_url"): "the refresh URL (auth.refresh_url)",
        ("auth", "mfa", "url"): "the MFA URL (auth.mfa.url)",
        ("auth", "client_secret"): "the OAuth client secret (auth.client_secret)",
        ("test_name",): "the test name",
    }
    if len(path) == 2 and path[0] == "headers":
        return f"header {path[1]!r}"
    if len(path) == 3 and path[:2] == ("auth", "fields"):
        return f"sign-in field {path[2]!r}"
    return names.get(tuple(path), dotted(path))


def place_problem(model) -> str | None:
    """Why the plan's secret references are not allowed, naming the field, or None.

    Only the ``${secret:...}`` spelling is checked. A reference outside the allowed places, inside
    text where it must be the whole value, or with a badly formed name is refused."""
    for path, text, is_key in _walk(model, ()):
        if _SECRET_START not in text:
            continue
        label = _label(model, path)
        place = None if is_key else _place(path)
        if place is None:
            where = f"the name {label}" if is_key else label
            return f"{where[:1].upper()}{where[1:]} cannot use a secret. Secrets go only in {ALLOWED_PLACES}."
        if len(_ANY_SECRET.findall(text)) != sum(1 for m in REFERENCE.finditer(text) if m.group(1)):
            return f"{label[:1].upper()}{label[1:]}: {NAME_RULE}"
        if place == "whole" and not REFERENCE.fullmatch(text):
            return (
                f"{label[:1].upper()}{label[1:]} must be the secret alone, like ${{secret:API_KEY}}, "
                "with no other text around it."
            )
    return None


# ------------------------------------------------------------------------- AI checks


def mentioned_names(*values) -> set[str]:
    """Every PERF_FILL_ name a value mentions, in any form: ${secret:NAME}, ${env:PERF_FILL_NAME},
    a bare PERF_FILL_NAME (bypass header, data columns) or __ENV.PERF_FILL_NAME in a script."""
    names: set[str] = set()
    for value in values:
        if value is None:
            continue
        if hasattr(value, "model_dump_json"):
            text = value.model_dump_json()
        elif isinstance(value, str):
            text = value
        else:
            text = json.dumps(value, default=str)
        names |= {_match_env(m) for m in REFERENCE.finditer(text)}
        names |= set(_BARE_FILL.findall(text))
    return names


def check_not_invented(given: Iterable, produced) -> None:
    """Raise InventedSecret when ``produced`` mentions a secret that nothing in ``given`` did."""
    if mentioned_names(produced) - mentioned_names(*given):
        raise InventedSecret()


__all__ = [
    "ALLOWED_PLACES",
    "FILL_PREFIX",
    "INVENTED_MESSAGE",
    "KEPT_CLIENT_SECRET",
    "NAME_RULE",
    "NON_K6_MESSAGE",
    "PLAIN_CLIENT_SECRET_MESSAGE",
    "REFERENCE",
    "SECRET_NAME",
    "InventedSecret",
    "PlainClientSecret",
    "SecretsNeedK6",
    "check_not_invented",
    "env_name",
    "has_reference",
    "hide_client_secrets",
    "hide_model_client_secret",
    "is_plain_client_secret",
    "is_reference",
    "kept_client_secret",
    "mentioned_names",
    "place_problem",
    "plain_secret_fields",
    "refs_in",
    "request_refs",
    "text_names",
    "whole_reference",
]
