"""Plain-language explanations, with a suggested fix, for plan validation errors.

Errors arrive as the UI saw them: a message string (``"path must start with '/': got
'orders'"``, a review finding, a 422 ``detail``) or a Pydantic error object
``{"loc": [...], "msg": "...", "type": "...", "input": ...}``. Known messages are
explained by rules; anything unknown is passed to the AI when one is configured.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

METHODS = "GET, POST, PUT, PATCH, DELETE"


@dataclass
class ErrorInput:
    message: str
    loc: list = field(default_factory=list)
    type: str = ""
    input: Any = None


def normalise(error) -> ErrorInput:
    if isinstance(error, dict):
        loc = [part for part in error.get("loc") or [] if part not in ("body", "load_model")]
        return ErrorInput(
            str(error.get("msg") or error.get("message") or error.get("detail") or ""),
            list(loc),
            str(error.get("type") or ""),
            error.get("input"),
        )
    return ErrorInput(str(error))


def location(loc: list, model: dict | None = None) -> str:
    """'Journey “Checkout”, step 2 “Pay”, path' from ['scenarios', 0, 'steps', 1, 'path']."""
    words: list[str] = []
    scenario = None
    i = 0
    while i < len(loc):
        part = loc[i]
        nxt = loc[i + 1] if i + 1 < len(loc) else None
        if part == "scenarios" and isinstance(nxt, int):
            scenario = _get(model, ["scenarios", nxt])
            name = (scenario or {}).get("name") if isinstance(scenario, dict) else None
            words.append(f"Journey {nxt + 1}" + (f" “{name}”" if name else ""))
            i += 2
            continue
        if part == "steps" and isinstance(nxt, int):
            steps = scenario.get("steps") if isinstance(scenario, dict) else None
            step = steps[nxt] if isinstance(steps, list) and nxt < len(steps) else None
            name = step.get("name") if isinstance(step, dict) else None
            words.append(f"step {nxt + 1}" + (f" “{name}”" if name else ""))
            i += 2
            continue
        if part in ("stages", "thresholds", "extract", "assertions", "rate_stages") and isinstance(nxt, int):
            label = {
                "stages": "stage",
                "thresholds": "pass rule",
                "extract": "capture",
                "assertions": "check",
                "rate_stages": "rate stage",
            }[part]
            words.append(f"{label} {nxt + 1}")
            i += 2
            continue
        words.append(str(part).replace("_", " "))
        i += 1
    return ", ".join(words)


def _get(model, loc):
    value = model
    for part in loc:
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif isinstance(value, list) and isinstance(part, int) and part < len(value):
            value = value[part]
        else:
            return None
    return value


@dataclass
class Help:
    explanation: str
    suggested_fix: str | None = None


Rule = tuple[re.Pattern, Callable[[re.Match, ErrorInput, Any], Help]]


def _got(match: re.Match, err: ErrorInput, value) -> str:
    if value is not None and not isinstance(value, (dict, list)):
        return str(value)
    got = re.search(r"got '([^']*)'|got \"([^\"]*)\"|: '([^']*)'$", err.message)
    return next((g for g in got.groups() if g is not None), "") if got else ""


def _identifier(text: str) -> str:
    cleaned = re.sub(r"\W+", "_", text.strip()).strip("_") or "value"
    return cleaned if not cleaned[0].isdigit() else "v_" + cleaned


def _filename(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", text.replace("..", ".")).strip("-.")
    return cleaned or "loadtest.js"


RULES: list[Rule] = [
    (
        re.compile(r"path must start with '/'"),
        lambda m, e, v: Help(
            "Request paths are relative to the test's target, so they must start with “/”.",
            f"Change it to “/{_got(m, e, v).lstrip('/')}”." if _got(m, e, v) else "Add “/” at the start of the path.",
        ),
    ),
    (
        re.compile(r"target_base_url must start with http:// or https://"),
        lambda m, e, v: Help(
            "The target must be a full web address that includes http:// or https://.",
            f"Use “https://{_got(m, e, v)}” (or http:// for a server without TLS)."
            if _got(m, e, v)
            else "Start the target with https:// (or http:// for a server without TLS).",
        ),
    ),
    (
        re.compile(r"max_seconds must be >= min_seconds|Minimum think time is longer than the maximum"),
        lambda m, e, v: Help(
            "The think time range is backwards: the shortest pause is longer than the longest.",
            "Swap the two values, or raise the maximum to at least the minimum.",
        ),
    ),
    (
        re.compile(r"extract var must be a simple identifier: '?([^']*)'?"),
        lambda m, e, v: Help(
            "Captured values are used later as ${name}, so the name can only contain letters, digits and _ "
            "and cannot start with a digit.",
            f"Rename it to “{_identifier(m.group(1))}”.",
        ),
    ),
    (
        re.compile(r"source must be 'json', 'header', 'cookie', or 'regex'"),
        lambda m, e, v: Help(
            "A capture reads from the JSON body, a response header, a cookie or a regular expression.",
            "Choose json, header, cookie or regex as the capture source.",
        ),
    ),
    (
        re.compile(r"kind must be status, json_path, body_contains"),
        lambda m, e, v: Help(
            "That check type does not exist.", "Use status, json_path, body_contains, not_contains or response_time."
        ),
    ),
    (
        re.compile(r"unsupported assertion op '?([^']*)'?"),
        lambda m, e, v: Help(
            f"Checks compare with eq, ne, contains, gt, lt or exists; “{m.group(1)}” is not one of them.",
            "Pick one of eq, ne, contains, gt, lt or exists.",
        ),
    ),
    (
        re.compile(r"unsupported operator '?([^']*)'?"),
        lambda m, e, v: Help(
            f"Pass rules compare with <, <=, > or >=; “{m.group(1)}” is not supported.",
            "Use < or <= for latency and error-rate limits.",
        ),
    ),
    (
        re.compile(r"Use a filename without folders, spaces or '\.\.'"),
        lambda m, e, v: Help(
            "The script file name is used on disk and in Git, so it cannot contain folders, spaces or “..”.",
            f"Use “{_filename(_got(m, e, v))}”." if _got(m, e, v) else "Use letters, digits, dots, dashes or _ only.",
        ),
    ),
    (
        re.compile(r"row_mode must be one of"),
        lambda m, e, v: Help(
            "Rows from a data file are handed out randomly, in order, or each row once.",
            "Choose random, sequential or unique.",
        ),
    ),
    (
        re.compile(r"Set an iteration count only for fixed-iteration workloads"),
        lambda m, e, v: Help(
            "An iteration count only applies to the shared-iterations and per-VU-iterations executors.",
            "Remove the iteration count, or switch to a fixed-iteration executor.",
        ),
    ),
    (
        re.compile(r"Set arrival-rate stages with at least one positive rate"),
        lambda m, e, v: Help(
            "A ramping arrival rate needs stages, and at least one of them must start iterations.",
            "Add a stage with a target rate above 0.",
        ),
    ),
    (
        re.compile(r"Rate stages are only available for ramping arrival rate"),
        lambda m, e, v: Help(
            "Rate stages and a start rate only apply to the ramping-arrival-rate executor.",
            "Remove the rate stages, or switch the executor to ramping arrival rate.",
        ),
    ),
    (
        re.compile(r"This executor uses one duration and one positive VU allocation"),
        lambda m, e, v: Help(
            "Fixed executors (constant VUs, iterations, ramping arrival rate) run with one stage and a user count above 0.",
            "Use a single load stage with at least 1 user and no arrival rate.",
        ),
    ),
    (
        re.compile(r"Shared iterations must be at least the number of virtual users"),
        lambda m, e, v: Help(
            "With shared iterations every user needs at least one iteration to run.",
            "Raise the iteration count to at least the number of users, or lower the users.",
        ),
    ),
    (
        re.compile(r"Arrival-rate stages must add up to the test duration"),
        lambda m, e, v: Help(
            "The arrival-rate stages and the test duration describe the same time span, so they must match.",
            "Make the stage durations add up to the test duration.",
        ),
    ),
    (
        re.compile(r"Stage durations must add up to the total duration"),
        lambda m, e, v: Help(
            "The load stages must cover exactly the test duration.",
            "Adjust the stage durations so they add up to the duration.",
        ),
    ),
    (
        re.compile(r"The largest stage target must equal the requested peak users"),
        lambda m, e, v: Help(
            "The highest stage sets the peak number of users, so it must match the peak you entered.",
            "Set the largest stage target to the peak users, or change the peak.",
        ),
    ),
    (
        re.compile(r"Choose a supported threshold metric"),
        lambda m, e, v: Help(
            "Pass rules can use error_rate or a latency (p50_ms, p90_ms, p95_ms, p99_ms, avg_ms, median_ms, max_ms).",
            "Pick one of those metrics and a finite limit.",
        ),
    ),
    (
        re.compile(r"error rate must be between 0 and 1"),
        lambda m, e, v: Help(
            "Error rate is a fraction: 0.05 means 5%. Latency limits are milliseconds and cannot be negative.",
            "Write 5% as 0.05.",
        ),
    ),
    (
        re.compile(r"\$\{([^}]+)\} in (.+?) has no source, so it would be sent empty"),
        lambda m, e, v: Help(
            f"${{{m.group(1)}}} is used in {m.group(2)}, but nothing in the plan provides it, so the request "
            "would send an empty value.",
            f"Capture “{m.group(1)}” from an earlier response, add a “{m.group(1)}” column to the data file, "
            "or replace it with a fixed or generated value.",
        ),
    ),
    (
        re.compile(r"\$\{([^}]+)\} in (.+?) is captured later, in (.+?)\."),
        lambda m, e, v: Help(
            f"${{{m.group(1)}}} is used in {m.group(2)} before the request that captures it ({m.group(3)}) has run.",
            f"Move the step that captures “{m.group(1)}” before this one, or use a value that exists at this point.",
        ),
    ),
    (
        re.compile(r"Enter a test name before approving"),
        lambda m, e, v: Help(
            "Saved tests in a project need a name so runs and reports can be found later.",
            "Type a test name at the top of Review.",
        ),
    ),
    (
        re.compile(r"already (?:has|uses) (?:a test|the name)|name is already used", re.I),
        lambda m, e, v: Help("Another test in this project already uses that name.", "Choose a different test name."),
    ),
]

TYPE_RULES: dict[str, Callable[[ErrorInput, str, Any], Help]] = {
    "missing": lambda e, where, v: Help(
        f"{where or 'A required field'} is missing.", f"Fill in {where.split(', ')[-1] if where else 'the field'}."
    ),
    "too_short": lambda e, where, v: Help(
        f"{where or 'This list'} is empty, but at least one entry is needed "
        "(a plan needs a journey, a journey needs a step, and the load needs a stage).",
        "Add at least one entry.",
    ),
    "greater_than": lambda e, where, v: Help(
        f"{where or 'This value'} must be greater than {_limit(e.message)}.", f"Use a value above {_limit(e.message)}."
    ),
    "greater_than_equal": lambda e, where, v: Help(
        f"{where or 'This value'} cannot be below {_limit(e.message)}.", f"Use {_limit(e.message)} or more."
    ),
    "less_than_equal": lambda e, where, v: Help(
        f"{where or 'This value'} is above the allowed maximum of {_limit(e.message)}.",
        f"Use {_limit(e.message)} or less.",
    ),
    "enum": lambda e, where, v: Help(
        f"“{v}” is not an allowed choice for {where or 'this field'}." if v is not None else e.message,
        f"Use one of {METHODS}." if where.endswith("method") else _expected(e.message),
    ),
    "int_parsing": lambda e, where, v: Help(
        f"{where or 'This value'} must be a whole number.", "Remove decimals, units or text."
    ),
    "int_from_float": lambda e, where, v: Help(
        f"{where or 'This value'} must be a whole number.", "Round it to a whole number."
    ),
    "float_parsing": lambda e, where, v: Help(
        f"{where or 'This value'} must be a number.", "Remove units or text, for example 500 instead of “500ms”."
    ),
    "dict_type": lambda e, where, v: Help(
        f"{where or 'This value'} must be a JSON object (key and value pairs in {{ }}).",
        'Wrap the body in { } — for example {"name": "value"}.',
    ),
    "string_type": lambda e, where, v: Help(f"{where or 'This value'} must be text.", "Put the value in quotes."),
    "bool_parsing": lambda e, where, v: Help(f"{where or 'This value'} must be true or false.", "Use true or false."),
    "json_invalid": lambda e, where, v: Help(
        "The text is not valid JSON.", "Check for missing quotes around names, trailing commas or unclosed brackets."
    ),
    "string_too_long": lambda e, where, v: Help(
        f"{where or 'This text'} is too long.", f"Shorten it to at most {_limit(e.message)} characters."
    ),
}


def _limit(message: str) -> str:
    numbers = re.findall(r"-?\d+(?:\.\d+)?", message)
    return numbers[-1] if numbers else "the limit"


def _expected(message: str) -> str:
    expected = re.search(r"Input should be (.+)$", message)
    return f"Use {expected.group(1)}." if expected else "Choose one of the allowed values."


def explain_error(error, model: dict | None = None) -> dict:
    err = normalise(error)
    message = re.sub(r"^(Fix this before approving:|Value error,)\s*", "", err.message.strip())
    message = re.sub(r"\s*\(\d+ more problems? in Review\.\)$", "", message)
    err.message = message
    value = err.input if err.input is not None else (_get(model, err.loc) if err.loc else None)
    where = location(err.loc, model) if err.loc else ""
    help_ = None
    for pattern, build in RULES:
        match = pattern.search(message)
        if match:
            help_ = build(match, err, value)
            break
    if help_ is None and err.type in TYPE_RULES:
        help_ = TYPE_RULES[err.type](err, where, value)
    if help_ is None:
        for type_name, needle in (
            ("missing", "Field required"),
            ("too_short", "at least 1 item"),
            ("greater_than", "greater than "),
            ("dict_type", "valid dictionary"),
            ("json_invalid", "JSON"),
            ("int_parsing", "valid integer"),
            ("float_parsing", "valid number"),
            ("enum", "Input should be '"),
        ):
            if needle in message:
                help_ = TYPE_RULES[type_name](err, where, value)
                break
    if help_ is None:
        return {
            "error": err.message or str(error),
            "location": where or None,
            "explanation": UNKNOWN_EXPLANATION,
            "suggested_fix": None,
            "source": "unknown",
        }
    return {
        "error": err.message or str(error),
        "location": where or None,
        "explanation": help_.explanation,
        "suggested_fix": help_.suggested_fix,
        "source": "rules",
    }


UNKNOWN_EXPLANATION = (
    "PerfAgent does not recognise this message yet. Check the field it names; "
    "the message itself says what the value must be."
)


class AiErrorHelp(BaseModel):
    index: int = Field(..., description="The number of the error being explained, as given.")
    explanation: str = Field(..., description="One or two plain sentences: what is wrong.")
    suggested_fix: str = Field(default="", description="One sentence: what to change.")


class AiValidationHelp(BaseModel):
    items: list[AiErrorHelp] = Field(default_factory=list)


VALIDATION_SYSTEM_PROMPT = """\
You help someone fix a performance-test plan that failed validation. For each numbered \
error, explain in one or two plain sentences what is wrong, and suggest one concrete fix. \
Do not invent hosts, credentials or values. Refer to journeys and steps by their names \
when the plan is given. Values like <..._REDACTED> are hidden on purpose; never guess them.
"""


def build_validation_prompt(errors: list[tuple[int, dict]], model: dict | None) -> str:
    import json

    lines = ["Errors:"]
    for index, item in errors:
        where = f" (at {item['location']})" if item.get("location") else ""
        lines.append(f"{index}. {item['error']}{where}")
    if model:
        lines += ["", "Plan (JSON):", json.dumps(model, indent=1, default=str)[:16000]]
    return "\n".join(lines)


__all__ = ["explain_error", "AiValidationHelp", "VALIDATION_SYSTEM_PROMPT", "build_validation_prompt", "location"]
