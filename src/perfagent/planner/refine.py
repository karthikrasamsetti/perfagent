"""Ask the AI to change a plan — a reviewable proposal, never a saved edit.

Flow:
  1. Refuse instructions that point the test at a host the plan does not already use.
  2. Send the current plan and the instruction to the guarded provider.
  3. Apply deterministic controls to what comes back: the target host, the data file
     and any value the AI only saw redacted are restored from the current plan, and
     changed pass rules are made meaningful.
  4. The caller diffs and reviews the proposal; nothing is stored until the user saves.
"""

from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from perfagent.contracts.load_model import LoadModel
from perfagent.contracts.secret_refs import check_not_invented
from perfagent.planner.planner import _sanitize_thresholds
from perfagent.providers.base import LLMProvider

REFINE_SYSTEM_PROMPT = """\
You edit an existing performance-test plan (a LoadModel) according to one instruction \
from the user. Return the COMPLETE updated LoadModel and a short plain-language \
explanation of what you changed and why.

Rules you must follow:
- Change only what the instruction asks for. Keep every other journey, step, body, \
check, capture, header and pass rule exactly as it is.
- Never change target_base_url to a different host. Never invent hosts.
- Only use request paths that already exist in the plan unless the instruction names \
a new path explicitly. Paths start with '/'.
- Values shown as <..._REDACTED> or <HOST_n> are placeholders for real values. Keep \
them exactly as they are; do not replace them with made-up values.
- Captured values are referenced later as ${name}. A capture must come before any \
step that uses it.
- Error rate is a fraction between 0 and 1 (for example error_rate < 0.05). Latency \
limits are positive milliseconds (for example p95_ms <= 500).
- If the instruction cannot be done safely, return the plan unchanged and say why \
in the explanation.
"""


class RefinedPlan(BaseModel):
    load_model: LoadModel
    explanation: str = Field(default="", description="Two or three plain sentences: what changed and why.")


class RefineRejected(ValueError):
    """The instruction asks for something the plan may not do."""


_URL = re.compile(r"\b(?:https?|wss?)://([^\s/\"'<>?#]+)", re.IGNORECASE)
_HOST_WORDS = re.compile(
    r"\b(target|host|hostname|base ?url|domain|server|endpoint url|point(?:ing)? (?:it )?(?:at|to)|switch to|"
    r"environment url)\b",
    re.IGNORECASE,
)
_BARE_HOST = re.compile(r"\b((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,24}))(?::\d{1,5})?\b", re.IGNORECASE)
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?\b")
_REDACTED = re.compile(r"<[A-Z][A-Z0-9_]*_REDACTED>|<FIELD_REDACTED>")


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def _strip_port(host: str) -> str:
    host = host.lower().strip("[]")
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def check_instruction(instruction: str, model: LoadModel) -> None:
    """Refuse instructions that would aim the test at a host not already in the plan."""
    allowed = {_host(model.target_base_url)}
    mentioned = {_strip_port(match.group(1).split("@")[-1]) for match in _URL.finditer(instruction)}
    if _HOST_WORDS.search(instruction):
        without_urls = _URL.sub(" ", instruction)
        for match in _BARE_HOST.finditer(without_urls):
            candidate = match.group(1).lower()
            # "data.id" or "order.total" are field paths, not hosts: only a known-looking
            # top-level domain (api.shop.test, perf.example.com) counts as a host.
            if candidate.rsplit(".", 1)[-1] in _COMMON_TLDS:
                mentioned.add(candidate)
        mentioned |= {_strip_port(match.group(0)) for match in _IPV4.finditer(without_urls)}
    if "localhost" in instruction.lower() and _HOST_WORDS.search(instruction):
        mentioned.add("localhost")
    foreign = sorted(host for host in mentioned if host and host not in allowed)
    if foreign:
        raise RefineRejected(
            f"This plan tests {model.target_base_url}. The AI can't point it at "
            f"{', '.join(foreign)}. Change the target yourself in Review if you mean to test a "
            "different system, then ask again."
        )


_COMMON_TLDS = {
    "com",
    "net",
    "org",
    "io",
    "dev",
    "app",
    "test",
    "local",
    "internal",
    "cloud",
    "ai",
    "co",
    "us",
    "uk",
    "de",
    "in",
    "eu",
    "info",
    "biz",
    "corp",
    "lan",
    "example",
    "invalid",
    "site",
}


def build_refine_prompt(model: LoadModel, instruction: str) -> str:
    plan = model.model_dump(mode="json")
    for journey in plan["scenarios"]:
        for step in journey["steps"]:
            step.pop("raw_body", None)
            step.pop("files", None)
    return (
        "Current plan (JSON):\n"
        + json.dumps(plan, indent=2)[:24000]
        + "\n\nInstruction from the user:\n"
        + instruction.strip()[:2000]
        + "\n\nRaw text and file attachments are omitted. Leave their requests unchanged."
        + "\nReturn the full updated plan and a short explanation."
    )


def _contains_redaction(value) -> bool:
    if isinstance(value, str):
        return bool(_REDACTED.search(value))
    if isinstance(value, dict):
        return any(_contains_redaction(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_redaction(item) for item in value)
    return False


def _by_step(model, value) -> dict:
    """A value per step, by method, address and name, then by method and address.
    Requests can share an address (GraphQL), so the name tells them apart first."""
    out: dict = {}
    for scenario in model.scenarios:
        for step in scenario.steps:
            out.setdefault((step.method, step.path, step.name), value(step))
            out.setdefault((step.method, step.path), value(step))
    return out


def _lookup(table: dict, step):
    key = (step.method, step.path, step.name)
    return table[key] if key in table else table.get((step.method, step.path))


def apply_refine_controls(base: LoadModel, proposed: LoadModel, instruction: str = "") -> tuple[LoadModel, list[str]]:
    """Code decides: keep what the AI may not change, and say what was corrected."""
    notes: list[str] = []
    model = proposed.model_copy(deep=True)
    asked = instruction.lower()

    # Names and per-request headers change only when the tester asked about them; the AI
    # otherwise tends to "tidy" them (and can mangle characters such as emoji).
    if not re.search(r"\b(re)?name|call (it|the)|title", asked):
        model.test_name = base.test_name
        if len(model.scenarios) == len(base.scenarios):
            for mine, theirs in zip(model.scenarios, base.scenarios, strict=False):
                mine.name = theirs.name
    if "header" not in asked:
        before = _by_step(base, lambda step: step.headers)
        for scenario in model.scenarios:
            for step in scenario.steps:
                if (found := _lookup(before, step)) is not None:
                    step.headers = dict(found)

    if not re.search(r"\bthink|\bpause|\bwait|\bdelay|\bsleep", asked):
        # Think time is changed on purpose only: the AI otherwise "adds realistic pauses".
        paused = _by_step(base, lambda step: step.think_time)
        for scenario in model.scenarios:
            for step in scenario.steps:
                if (step.method, step.path, step.name) in paused or (step.method, step.path) in paused:
                    step.think_time = _lookup(paused, step)

    if _host(model.target_base_url) != _host(base.target_base_url):
        notes.append(f"The AI tried to change the target to {model.target_base_url}; kept {base.target_base_url}.")
        model.target_base_url = base.target_base_url
        model.insecure_tls = base.insecure_tls
    if model.insecure_tls and not base.insecure_tls:
        notes.append("The AI tried to turn off TLS verification; it stays on. Change it yourself in Review if needed.")
        model.insecure_tls = False

    if model.data_file != base.data_file:
        if (
            base.data_file
            and model.data_file
            and model.data_file.filename == base.data_file.filename
            and model.data_file.row_mode != base.data_file.row_mode
        ):
            model.data_file = base.data_file.model_copy(update={"row_mode": model.data_file.row_mode})
        else:
            if base.data_file or model.data_file:
                notes.append("Data files are attached by you, not the AI; the plan keeps its current data file.")
            model.data_file = base.data_file

    headers = dict(model.headers or {})
    for key, value in list(headers.items()):
        if _contains_redaction(value):
            if key in base.headers:
                headers[key] = base.headers[key]
            else:
                notes.append(f"Header '{key}' had a hidden value the AI could not see; it was left out.")
                headers.pop(key)
    model.headers = headers

    base_bodies = {}
    for scenario in base.scenarios:
        for step in scenario.steps:
            base_bodies.setdefault((step.method, step.path, step.name), step)
            base_bodies.setdefault((step.method, step.path), step)
    restored = 0
    for scenario in model.scenarios:
        for step in scenario.steps:
            original = base_bodies.get((step.method, step.path, step.name)) or base_bodies.get((step.method, step.path))
            if original and original.body_format in ("raw", "multipart"):
                step.body_format = original.body_format
                step.raw_body = original.raw_body
                step.content_type = original.content_type
                step.files = [part.model_copy() for part in original.files]
                step.body = original.body
                step.graphql_query = original.graphql_query
            elif step.body is not None and _contains_redaction(step.body):
                if original and original.body is not None:
                    step.body = original.body
                    restored += 1
                else:
                    notes.append(f"Step '{step.name}' has hidden values in its body; check it before saving.")
    if restored:
        notes.append(f"Restored the original body of {restored} step(s) — the AI only saw hidden values.")

    if model.thresholds != base.thresholds:
        before = [t.model_copy() for t in model.thresholds]
        _sanitize_thresholds(model)
        if model.thresholds != before:
            notes.append("Pass rules were adjusted so they are meaningful (supported metrics, sensible limits).")

    if not model.test_name.strip():
        model.test_name = base.test_name
    if not model.script_filename:
        model.script_filename = base.script_filename
    if not model.environment and base.environment:
        model.environment = base.environment
    return model, notes


_RATE = re.compile(
    r"(\d[\d,]*)\s*(?:(?:http\s+)?(?:requests?|reqs?|calls?|hits?)\s*(?:per|/|a|an|each)\s*(?:second|sec|s)\b|rps\b|req/s\b)",
    re.IGNORECASE,
)
_USERS = re.compile(
    r"(\d[\d,]*)\s*(?:concurrent\s+|virtual\s+|simultaneous\s+)?(?:users?|vus?|people)\b", re.IGNORECASE
)
_LENGTH = re.compile(r"(\d+(?:\.\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)\b", re.IGNORECASE)
# Words that may surround a plain load change. Anything else ("add a check", "remove step 3")
# goes to the AI, so this path never drops part of what the tester asked for.
_LOAD_FILLER = set(
    "please run it at for with of a an the to and change set make lower raise reduce increase decrease drop "
    "load test traffic rate duration length time instead only just go use keep hold steady constant total "
    "about around approximately should be is runs running last lasting over during make it can we let try "
    "shorter longer smaller bigger quick quickly short".split()
)


def _number(text: str) -> int:
    return int(text.replace(",", ""))


def _length_line(seconds: int) -> str:
    return f"{seconds // 60} min" if seconds >= 120 and seconds % 60 == 0 else f"{seconds} s"


def load_change(base: LoadModel, instruction: str) -> tuple[LoadModel, str] | None:
    """A plain load change ("5 requests per second for 30 seconds") is made by code, not the AI.

    Returns None when the instruction asks for anything else, or for a shape this path does not
    build, so the AI handles it as before.
    """
    text = instruction.strip().rstrip(".!")
    rate_match = _RATE.search(text)
    rest = _RATE.sub(" ", text) if rate_match else text
    users_match = _USERS.search(rest)
    rest = _USERS.sub(" ", rest) if users_match else rest
    length_match = _LENGTH.search(rest)
    rest = _LENGTH.sub(" ", rest) if length_match else rest
    if not (rate_match or users_match or length_match):
        return None
    if any(word not in _LOAD_FILLER for word in re.findall(r"[a-z]+", rest.lower())):
        return None

    profile = base.load_profile
    options = profile.executor_options
    seconds = profile.total_seconds
    if length_match:
        value, unit = float(length_match.group(1)), length_match.group(2).lower()
        seconds = round(value * (3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1))
    if seconds < 1:
        return None

    from perfagent.contracts.load_model import ExecutorOptions, LoadProfile, RateStage, Stage

    model = base.model_copy(deep=True)
    if profile.target_request_rate:
        if users_match and not rate_match:
            return None  # users on a requests-per-second test is a different kind of test
        rate = _number(rate_match.group(1)) if rate_match else profile.target_request_rate
        if rate < 1:
            return None
        if seconds < 5:
            raise RefineRejected(
                "A requests-per-second test needs at least 5 seconds so the rate can ramp up and hold."
            )
        vus = max(profile.pre_allocated_vus, min(rate, 1_000_000))
        ramped = bool(options and options.executor == "ramping-arrival-rate")
        new = LoadProfile(
            stages=[Stage(duration_seconds=seconds, target_users=vus)],
            arrival_rate=None if ramped else rate,
            target_request_rate=rate,
            pre_allocated_vus=vus,
            graceful_stop_seconds=profile.graceful_stop_seconds,
        )
        if ramped:
            ramp = max(1, seconds // 5)
            new.executor_options = ExecutorOptions(
                executor="ramping-arrival-rate",
                start_rate=0,
                rate_stages=[
                    RateStage(duration_seconds=ramp, target_rate=rate),
                    RateStage(duration_seconds=seconds - 2 * ramp, target_rate=rate),
                    RateStage(duration_seconds=ramp, target_rate=0),
                ],
            )
        model.load_profile = LoadProfile.model_validate(new.model_dump())
        for item in model.success_criteria:
            item.text = re.sub(rf"\b{profile.target_request_rate} req/s\b", f"{rate} req/s", item.text)
        what = f"{rate} requests per second for {_length_line(seconds)}"
        shape = ", ramping up, holding and ramping down as before" if ramped else ""
    elif not options and not profile.arrival_rate and not rate_match:
        # A virtual-user test: keep its ramp shape, scaled to the new peak and length.
        old_peak = max(1, profile.peak_users)
        peak = _number(users_match.group(1)) if users_match else profile.peak_users
        if peak < 1:
            return None
        old_total = max(1, profile.total_seconds)
        stages = []
        for stage in profile.stages:
            users = round(stage.target_users * peak / old_peak)
            stages.append(
                Stage(duration_seconds=max(1, round(stage.duration_seconds * seconds / old_total)), target_users=users)
            )
        stages[-1].duration_seconds = max(
            1, stages[-1].duration_seconds + seconds - sum(s.duration_seconds for s in stages)
        )
        model.load_profile = LoadProfile.model_validate(
            profile.model_copy(update={"stages": stages, "start_users": min(profile.start_users, peak)}).model_dump()
        )
        what = f"up to {peak} virtual user{'s' if peak != 1 else ''} for {_length_line(seconds)}"
        shape = ", keeping the same ramp shape" if len(stages) > 1 else ""
    else:
        return None
    return model, f"Changed the load to {what}{shape}. Nothing else in the plan changed."


def refine_plan(base: LoadModel, instruction: str, provider: LLMProvider) -> tuple[LoadModel, str, list[str]]:
    """Return (proposed plan, explanation, notes). Raises RefineRejected for unsafe instructions."""
    if not instruction.strip():
        raise RefineRejected("Describe the change you want, for example “add a check that the order id exists”.")
    check_instruction(instruction, base)
    result: RefinedPlan = provider.structured(
        response_model=RefinedPlan, system=REFINE_SYSTEM_PROMPT, user=build_refine_prompt(base, instruction)
    )
    proposed, notes = apply_refine_controls(base, result.load_model, instruction)
    # Raises InventedSecret: a reference the plan and the instruction did not have is refused.
    check_not_invented([base, instruction], proposed)
    return proposed, result.explanation.strip(), notes


__all__ = [
    "RefinedPlan",
    "RefineRejected",
    "check_instruction",
    "apply_refine_controls",
    "refine_plan",
    "REFINE_SYSTEM_PROMPT",
]
