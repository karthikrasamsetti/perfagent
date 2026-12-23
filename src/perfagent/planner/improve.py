"""Improvements suggested after a plan is generated (batch 7).

Fixed rules run first and cost nothing. Each suggestion carries the plan with only that
change made and the list of changes, so the tester sees exactly what would change and
accepts or rejects it. Nothing is saved here.

A suggestion is only offered when its plan is valid and adds no finding that blocks
approval. Rules:

  share_sign_in   a sign-in step at the start of a journey runs on every iteration:
                  run it once per virtual user instead
  add_checks      a step saves a JSON field but never checks it: check that it exists
  fresh_values    a create request sends fixed emails, names or user names: send a
                  fresh value each time, so the site sees distinct records
  save_value      a journey creates something and later uses a fixed id in a path:
                  save the id from the create reply and use it
  think_time      a journey's pauses are missing or unrealistic: 1 to 3 seconds

The optional AI pass (``ai_suggestions``) proposes up to five further improvements as
plain instructions; each is previewed through the usual refine flow before it changes
anything.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from pydantic import BaseModel, Field, ValidationError

from perfagent.contracts.load_model import Assertion, Extract, LoadModel, ThinkTime
from perfagent.planner.diff import diff_dicts
from perfagent.planner.review import blocking, review_plan

_SIGN_IN = re.compile(r"(?:^|/)(?:login|log-in|signin|sign-in|sign_in|auth|oauth|token|session|sessions)(?:/|$)", re.I)
_WRITE = {"POST", "PUT", "PATCH"}
_PLACEHOLDER = re.compile(r"\$\{[^}]+\}")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_FRESH_KEYS = {
    "email": "${randomEmail}",
    "username": "user_${randomString(8)}",
    "user_name": "user_${randomString(8)}",
    "login": "user_${randomString(8)}",
    "name": "${randomFullName}",
    "full_name": "${randomFullName}",
    "fullname": "${randomFullName}",
    "first_name": "${randomFirstName}",
    "firstname": "${randomFirstName}",
    "last_name": "${randomLastName}",
    "lastname": "${randomLastName}",
    "company": "${randomCompanyName}",
}
_LITERAL_ID = re.compile(r"^(?:\d+|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$", re.I)
THINK_MIN, THINK_MAX = 0.5, 30.0
MAX_SUGGESTIONS = 20


def _rate_based(model: LoadModel) -> bool:
    profile = model.load_profile
    return bool(profile.arrival_rate) or bool(
        profile.executor_options and profile.executor_options.executor == "ramping-arrival-rate"
    )


def _singular(word: str) -> str:
    word = re.sub(r"[^A-Za-z0-9_]", "_", word).strip("_").lower() or "item"
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


# ---- the rules: each returns (kind, title, why, edit) where edit changes a copy --------------

Edit = Callable[[LoadModel], None]


def _share_sign_in(model: LoadModel):
    for si, scenario in enumerate(model.scenarios):
        first = scenario.steps[0]
        if (
            len(scenario.steps) > 1
            and first.method.value == "POST"
            and _SIGN_IN.search(first.path)
            and first.extract
            and not (first.run_once or first.once_per_user)
        ):

            def edit(m: LoadModel, si=si) -> None:
                m.scenarios[si].steps[0].once_per_user = True

            yield (
                "share_sign_in",
                f"Sign in once per user in “{scenario.name}”",
                f"“{first.name}” signs in again on every iteration. Real users sign in once and keep "
                "their session; signing in each time adds load the site would not see.",
                edit,
            )


def _add_checks(model: LoadModel):
    for si, scenario in enumerate(model.scenarios):
        for sti, step in enumerate(scenario.steps):
            if step.assertions:
                continue
            fields = [ex.path for ex in step.extract if ex.source == "json" and ex.pick == "value" and ex.path]
            if not fields:
                continue

            def edit(m: LoadModel, si=si, sti=sti, fields=fields) -> None:
                m.scenarios[si].steps[sti].assertions.extend(
                    Assertion(kind="json_path", op="exists", path=field) for field in fields
                )

            yield (
                "add_checks",
                f"Check the reply of “{step.name}”",
                f"“{step.name}” saves {', '.join(fields)} but never checks it, so a reply without it "
                "would pass and later steps would fail for an unclear reason.",
                edit,
            )


def _fresh_values(model: LoadModel):
    for si, scenario in enumerate(model.scenarios):
        for sti, step in enumerate(scenario.steps):
            if step.method.value not in _WRITE or _SIGN_IN.search(step.path) or not isinstance(step.body, dict):
                continue
            fixed = {
                key: value
                for key, value in step.body.items()
                if isinstance(value, str)
                and value.strip()
                and not _PLACEHOLDER.search(value)
                and (key.lower() in _FRESH_KEYS or _EMAIL.match(value))
            }
            if not fixed:
                continue

            def edit(m: LoadModel, si=si, sti=sti, fixed=fixed) -> None:
                body = dict(m.scenarios[si].steps[sti].body or {})
                for key, value in fixed.items():
                    body[key] = _FRESH_KEYS.get(key.lower(), "${randomEmail}" if _EMAIL.match(value) else value)
                m.scenarios[si].steps[sti].body = body

            yield (
                "fresh_values",
                f"Send fresh values in “{step.name}”",
                f"“{step.name}” sends the same {', '.join(sorted(fixed))} on every request, so every "
                "virtual user creates the same record. Fresh values make each request a new one.",
                edit,
            )


def _save_value(model: LoadModel):
    for si, scenario in enumerate(model.scenarios):
        for ci, create in enumerate(scenario.steps):
            if create.method.value != "POST":
                continue
            base = create.path.rstrip("/")
            if not base or _PLACEHOLDER.search(base) or _SIGN_IN.search(base):
                continue
            for ui in range(ci + 1, len(scenario.steps)):
                later = scenario.steps[ui]
                if not later.path.startswith(base + "/"):
                    continue
                segment = later.path[len(base) + 1 :].split("/", 1)[0]
                if not _LITERAL_ID.match(segment):
                    continue
                var = _singular(base.rsplit("/", 1)[-1]) + "_id"
                if any(ex.var == var for step in scenario.steps for ex in step.extract):
                    continue
                literal = segment

                def edit(m: LoadModel, si=si, ci=ci, base=base, literal=literal, var=var) -> None:
                    steps = m.scenarios[si].steps
                    steps[ci].extract.append(Extract(var=var, source="json", path="id", inferred=True))
                    for step in steps[ci + 1 :]:
                        prefix = f"{base}/{literal}"
                        if step.path == prefix or step.path.startswith(prefix + "/"):
                            step.path = f"{base}/${{{var}}}" + step.path[len(prefix) :]

                yield (
                    "save_value",
                    f"Use the id created by “{create.name}”",
                    f"“{later.name}” always asks for {base}/{literal}, not the item this journey just "
                    f"created. Save id from the reply of “{create.name}” as {var} and use it. Check that "
                    "the reply's field is really called id.",
                    edit,
                )
                break


def _think_time(model: LoadModel):
    if _rate_based(model):
        return
    for si, scenario in enumerate(model.scenarios):
        tt = scenario.think_time
        if THINK_MIN <= tt.min_seconds <= tt.max_seconds <= THINK_MAX:
            continue

        def edit(m: LoadModel, si=si) -> None:
            m.scenarios[si].think_time = ThinkTime(min_seconds=1.0, max_seconds=3.0)

        now = "no pause" if tt.max_seconds <= 0 else f"pauses of {tt.min_seconds:g}–{tt.max_seconds:g} s"
        yield (
            "think_time",
            f"Pause 1–3 seconds between requests in “{scenario.name}”",
            f"“{scenario.name}” has {now}. People take a moment between pages; without a realistic pause "
            "each virtual user sends far more requests than a person would.",
            edit,
        )


RULES = (_share_sign_in, _add_checks, _fresh_values, _save_value, _think_time)


def rule_suggestions(model: LoadModel) -> list[dict]:
    """Every fixed-rule improvement whose changed plan is valid and blocks nothing new."""
    blocking_before = {(f.code, f.scenario, f.step) for f in blocking(review_plan(model))}
    suggestions: list[dict] = []
    for rule in RULES:
        for kind, title, why, edit in rule(model):
            proposed = model.model_copy(deep=True)
            try:
                edit(proposed)
                proposed = LoadModel.model_validate(proposed.model_dump())
            except (ValidationError, ValueError):
                continue
            new_blocking = [
                f for f in blocking(review_plan(proposed)) if (f.code, f.scenario, f.step) not in blocking_before
            ]
            if new_blocking or proposed.model_dump(mode="json") == model.model_dump(mode="json"):
                continue
            changes = diff_dicts(model, proposed) or [
                {"path": kind, "kind": "changed", "before": None, "after": None, "label": title}
            ]
            suggestions.append(
                {
                    "id": f"{kind}-{len(suggestions) + 1}",
                    "source": "rules",
                    "kind": kind,
                    "title": title,
                    "why": why,
                    "changes": changes,
                    "proposed": proposed.model_dump(mode="json"),
                }
            )
            if len(suggestions) >= MAX_SUGGESTIONS:
                return suggestions
    return suggestions


# ---- the optional AI pass ---------------------------------------------------------------------

AI_SYSTEM_PROMPT = (
    "You review a load test plan for a performance tester after it was generated. Suggest at most "
    "five improvements to how the test is built (its framework): reuse, checks, test data, saved "
    "values, pacing, pass rules, realism of the journeys. Do not repeat the improvements already "
    "listed. Do not add requests to endpoints the plan does not use, and do not add web addresses. "
    "Each suggestion has a short title, one or two sentences on why, and an instruction a tester "
    "could give to change the plan, written as a request (for example: 'Add a check that "
    "order_id exists after Checkout'). Suggest nothing if the plan is already sound."
)


class AISuggestion(BaseModel):
    title: str = Field(max_length=120)
    why: str = Field(max_length=400)
    instruction: str = Field(max_length=500)


class AISuggestions(BaseModel):
    suggestions: list[AISuggestion] = Field(default_factory=list, max_length=5)


def ai_suggestions(model: LoadModel, provider, already: list[dict]) -> list[dict]:
    """Ask the AI for framework improvements; each is an instruction to preview, not a change."""
    from perfagent import tracing

    listed = "\n".join(f"- {item['title']}" for item in already) or "- none"
    user = (
        "Improvements already suggested by fixed rules:\n"
        + listed
        + "\n\nPlan:\n"
        + model.model_dump_json(exclude_none=True)[:60_000]
    )
    tracing.set_step("framework_review")
    result = provider.structured(response_model=AISuggestions, system=AI_SYSTEM_PROMPT, user=user)
    from perfagent.contracts.secret_refs import check_not_invented

    # Raises InventedSecret: an instruction naming a secret the plan does not use is refused.
    check_not_invented([model], [item.model_dump() for item in result.suggestions[:5]])
    return [
        {
            "id": f"ai-{index + 1}",
            "source": "ai",
            "kind": "ai",
            "title": item.title.strip(),
            "why": item.why.strip(),
            "instruction": item.instruction.strip(),
        }
        for index, item in enumerate(result.suggestions[:5])
        if item.instruction.strip()
    ]


__all__ = ["AI_SYSTEM_PROMPT", "RULES", "ai_suggestions", "rule_suggestions"]
