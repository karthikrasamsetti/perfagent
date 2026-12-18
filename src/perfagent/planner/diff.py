"""A readable, deterministic list of the changes between two plans.

Used for "Changes from the AI draft" and for AI change proposals (refine), so the
user can see exactly what would change before accepting anything.

Each change is a dict:

    {"path": "scenarios[0].steps[2].assertions",
     "kind": "added" | "removed" | "changed",
     "before": <JSON value or None>, "after": <JSON value or None>,
     "label": "Journey 'Checkout' step 3 'Create order': check added (data.id exists)"}

Journeys are matched by name (a renamed journey is matched by position); steps are
aligned by method and path, so inserting a step shows one "added" item instead of
every later step "changed".
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from enum import Enum
from typing import Any

from perfagent.contracts.load_model import Assertion, LoadModel, Scenario, Step


@dataclass(frozen=True)
class PlanChange:
    path: str
    kind: str
    before: Any
    after: Any
    label: str

    def to_dict(self) -> dict:
        return asdict(self)


def _json(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, list):
        return [_json(item) for item in value]
    if isinstance(value, dict):
        return {key: _json(item) for key, item in value.items()}
    if isinstance(value, Enum):
        return value.value
    return value


def _short(value, limit: int = 60) -> str:
    text = value if isinstance(value, str) else repr(value) if not isinstance(value, (dict, list)) else str(value)
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _check_text(check: Assertion) -> str:
    if check.kind == "status":
        return f"status {check.op} {check.value}"
    if check.kind == "json_path":
        return f"{check.path} exists" if check.op == "exists" else f"{check.path} {check.op} {check.value}"
    if check.kind == "body_contains":
        return f"body contains '{_short(check.value, 40)}'"
    if check.kind == "not_contains":
        return f"body does not contain '{_short(check.value, 40)}'"
    if check.kind == "response_time":
        return f"response time {check.op} {check.value} ms"
    return f"{check.kind} {check.op} {check.value}"


def _threshold_text(threshold) -> str:
    value = f"{threshold.value:g}"
    return f"{threshold.metric} {threshold.op} {value}"


_FIELD_LABELS = {
    "request_timeout_seconds": "Request timeout",
    "test_name": "Test name",
    "script_filename": "Script file name",
    "target_base_url": "Target",
    "environment": "Environment",
    "insecure_tls": "Skip TLS verification",
}

_PROFILE_LABELS = {
    "type": "test type",
    "stages": "stages",
    "arrival_rate": "arrival rate",
    "target_request_rate": "requests per second",
    "pre_allocated_vus": "pre-allocated users",
    "graceful_stop_seconds": "graceful stop",
    "start_users": "starting users",
    "executor_options": "executor settings",
}


class _Diff:
    def __init__(self) -> None:
        self.items: list[PlanChange] = []

    def add(self, path, kind, before, after, label):
        self.items.append(PlanChange(path, kind, _json(before), _json(after), label))


def _diff_top(d: _Diff, before: LoadModel, after: LoadModel) -> None:
    for field, label in _FIELD_LABELS.items():
        old, new = getattr(before, field), getattr(after, field)
        if old != new:
            d.add(field, "changed", old, new, f"{label} changed from '{_short(old)}' to '{_short(new)}'")


def _diff_headers(d: _Diff, before: LoadModel, after: LoadModel) -> None:
    old, new = before.headers or {}, after.headers or {}
    for key in old:
        if key not in new:
            d.add(f"headers.{key}", "removed", old[key], None, f"Header '{key}' removed")
        elif old[key] != new[key]:
            d.add(f"headers.{key}", "changed", old[key], new[key], f"Header '{key}' changed")
    for key in new:
        if key not in old:
            d.add(f"headers.{key}", "added", None, new[key], f"Header '{key}' added")


def _diff_data(d: _Diff, before: LoadModel, after: LoadModel) -> None:
    old, new = before.data_file, after.data_file
    if old == new:
        return
    if old is None:
        d.add("data_file", "added", None, new, f"Data file '{new.filename}' added")
    elif new is None:
        d.add("data_file", "removed", old, None, f"Data file '{old.filename}' removed")
    elif (old.filename, old.data_file_id) != (new.filename, new.data_file_id):
        d.add("data_file", "changed", old, new, f"Data file changed from '{old.filename}' to '{new.filename}'")
    elif old.row_mode != new.row_mode:
        d.add(
            "data_file.row_mode",
            "changed",
            old.row_mode,
            new.row_mode,
            f"Data file rows changed from {old.row_mode} to {new.row_mode}",
        )
    else:
        d.add("data_file", "changed", old, new, f"Data file '{new.filename}' changed")


def _stages_text(profile) -> str:
    return f"peak {profile.peak_users} users over {profile.total_seconds}s"


def _seconds(n: int) -> str:
    return f"{n // 60} min" if n >= 120 and n % 60 == 0 else f"{n} s"


def _shape_text(options) -> str:
    """Executor settings in words, not a dict."""
    if options is None:
        return "default"
    if options.executor == "ramping-arrival-rate" and options.rate_stages:
        parts, rate = [], options.start_rate
        for stage in options.rate_stages:
            length = _seconds(stage.duration_seconds)
            if stage.target_rate == rate:
                parts.append(f"hold {rate}/s for {length}")
            elif stage.target_rate == 0:
                parts.append(f"ramp down over {length}")
            else:
                parts.append(f"ramp to {stage.target_rate}/s over {length}")
            rate = stage.target_rate
        return ", ".join(parts)
    if options.iterations is not None:
        return f"{options.executor}, {options.iterations} iterations"
    return options.executor


def _diff_profile(d: _Diff, before: LoadModel, after: LoadModel) -> None:
    old, new = before.load_profile, after.load_profile
    if old == new:
        return
    for field, label in _PROFILE_LABELS.items():
        a, b = getattr(old, field), getattr(new, field)
        if a == b:
            continue
        if field == "stages" and (old.target_request_rate or new.target_request_rate):
            # Stages only hold the length and VU allocation on a requests-per-second test.
            if old.total_seconds == new.total_seconds:
                continue
            text = f"Load: length changed from {_seconds(old.total_seconds)} to {_seconds(new.total_seconds)}"
        elif field == "executor_options":
            text = f"Load: shape changed from {_shape_text(a)} to {_shape_text(b)}"
        elif field == "stages":
            text = (
                f"Load: stages changed ({_stages_text(old)} → {_stages_text(new)})"
                if (old.peak_users, old.total_seconds) != (new.peak_users, new.total_seconds)
                else "Load: stage shape changed"
            )
        elif field == "type":
            text = f"Load: test type changed from {_json(a)} to {_json(b)}"
        elif a is None:
            text = f"Load: {label} set to {_short(_json(b))}"
        elif b is None:
            text = f"Load: {label} removed"
        else:
            text = f"Load: {label} changed from {_short(_json(a))} to {_short(_json(b))}"
        d.add(f"load_profile.{field}", "changed", a, b, text)


def _diff_thresholds(d: _Diff, before: LoadModel, after: LoadModel) -> None:
    def scope(rule):
        return rule.metric + (
            f" (step {rule.step})"
            if rule.step
            else f" (journey {rule.journey})"
            if rule.journey
            else f" (tag {rule.tag})"
            if rule.tag
            else f" (page {rule.page})"
            if rule.page
            else ""
        )

    old = {scope(t): t for t in before.thresholds}
    new = {scope(t): t for t in after.thresholds}
    for metric, threshold in old.items():
        if metric not in new:
            d.add(
                f"thresholds.{metric}", "removed", threshold, None, f"Pass rule '{_threshold_text(threshold)}' removed"
            )
        elif new[metric] != threshold:
            d.add(
                f"thresholds.{metric}",
                "changed",
                threshold,
                new[metric],
                f"Pass rule {metric} changed from '{threshold.op} {threshold.value:g}' "
                f"to '{new[metric].op} {new[metric].value:g}'",
            )
    for metric, threshold in new.items():
        if metric not in old:
            d.add(f"thresholds.{metric}", "added", None, threshold, f"Pass rule '{_threshold_text(threshold)}' added")


def _match_journeys(before: list[Scenario], after: list[Scenario]) -> list[tuple[int | None, int | None]]:
    """Pairs of (before index, after index); a None side means added or removed."""
    pairs: list[tuple[int | None, int | None]] = []
    used_after: set[int] = set()
    by_name: dict[str, list[int]] = {}
    for index, scenario in enumerate(after):
        by_name.setdefault(scenario.name.strip().casefold(), []).append(index)
    unmatched_before = []
    for index, scenario in enumerate(before):
        candidates = [i for i in by_name.get(scenario.name.strip().casefold(), []) if i not in used_after]
        if candidates:
            used_after.add(candidates[0])
            pairs.append((index, candidates[0]))
        else:
            unmatched_before.append(index)
    unmatched_after = [i for i in range(len(after)) if i not in used_after]
    # A journey renamed in place: pair the leftovers by position.
    for old_index, new_index in zip(unmatched_before, unmatched_after, strict=False):
        pairs.append((old_index, new_index))
    for old_index in unmatched_before[len(unmatched_after) :]:
        pairs.append((old_index, None))
    for new_index in unmatched_after[len(unmatched_before) :]:
        pairs.append((None, new_index))
    return sorted(pairs, key=lambda p: (p[1] if p[1] is not None else p[0], p[1] is None))


def _step_key(step: Step) -> tuple[str, str]:
    return step.method.value, step.path


def _step_label(journey: str, index: int, step: Step) -> str:
    return f"Journey '{journey}' step {index + 1} '{step.name}'"


def _diff_step(d: _Diff, journey: str, path: str, index: int, old: Step, new: Step, old_index: int) -> None:
    where = _step_label(journey, index, new)
    if old_index != index:
        d.add(
            f"{path}",
            "changed",
            old_index + 1,
            index + 1,
            f"{where}: moved from position {old_index + 1} to {index + 1}",
        )
    if old.name != new.name:
        d.add(f"{path}.name", "changed", old.name, new.name, f"{where}: renamed from '{old.name}'")
    if _step_key(old) != _step_key(new):
        d.add(
            f"{path}.endpoint",
            "changed",
            f"{old.method.value} {old.path}",
            f"{new.method.value} {new.path}",
            f"{where}: request changed from {old.method.value} {old.path} to {new.method.value} {new.path}",
        )
    for field in ("headers", "query_params", "think_time", "run_once", "body_format"):
        before, after = getattr(old, field), getattr(new, field)
        if before != after:
            d.add(f"{path}.{field}", "changed", before, after, f"{where}: {field.replace('_', ' ')} changed")
    if old.body != new.body:
        kind = "added" if old.body is None else "removed" if new.body is None else "changed"
        d.add(f"{path}.body", kind, old.body, new.body, f"{where}: body {kind}")
    if old.graphql_query != new.graphql_query:
        kind = "added" if not old.graphql_query else "removed" if not new.graphql_query else "changed"
        d.add(
            f"{path}.graphql_query",
            kind,
            old.graphql_query or None,
            new.graphql_query or None,
            f"{where}: GraphQL query {kind}",
        )
    old_caps = {e.var: e for e in old.extract}
    new_caps = {e.var: e for e in new.extract}
    for var, capture in old_caps.items():
        if var not in new_caps:
            d.add(f"{path}.extract.{var}", "removed", capture, None, f"{where}: capture '{var}' removed")
        elif new_caps[var] != capture:
            d.add(
                f"{path}.extract.{var}",
                "changed",
                capture,
                new_caps[var],
                f"{where}: capture '{var}' now reads {new_caps[var].source} '{new_caps[var].path}'",
            )
    for var, capture in new_caps.items():
        if var not in old_caps:
            d.add(
                f"{path}.extract.{var}",
                "added",
                None,
                capture,
                f"{where}: capture '{var}' added (from {capture.source} '{capture.path}')",
            )
    remaining = list(new.assertions)
    removed = []
    for check in old.assertions:
        if check in remaining:
            remaining.remove(check)
        else:
            removed.append(check)
    for check in removed:
        d.add(f"{path}.assertions", "removed", check, None, f"{where}: check removed ({_check_text(check)})")
    for check in remaining:
        d.add(f"{path}.assertions", "added", None, check, f"{where}: check added ({_check_text(check)})")


def _diff_steps(d: _Diff, journey: str, base: str, old_steps: list[Step], new_steps: list[Step]) -> None:
    old_keys = [_step_key(s) for s in old_steps]
    new_keys = [_step_key(s) for s in new_steps]
    pairs: list[tuple[int, int]] = []
    deleted: list[int] = []
    inserted: list[int] = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(a=old_keys, b=new_keys, autojunk=False).get_opcodes():
        if tag == "equal":
            pairs += list(zip(range(i1, i2), range(j1, j2), strict=False))
        elif tag == "replace" and i2 - i1 == j2 - j1:
            pairs += list(zip(range(i1, i2), range(j1, j2), strict=False))  # edited in place
        else:
            deleted += list(range(i1, i2))
            inserted += list(range(j1, j2))
    # A step that moved shows as one "moved" change, not a removal plus an addition.
    for old_index in list(deleted):
        match = next((j for j in inserted if new_keys[j] == old_keys[old_index]), None)
        if match is not None:
            deleted.remove(old_index)
            inserted.remove(match)
            pairs.append((old_index, match))
    for old_index, new_index in sorted(pairs, key=lambda p: p[1]):
        moved = old_keys[old_index] == new_keys[new_index] and _was_moved(old_keys, new_keys, old_index)
        moved_from = old_index if moved else new_index
        _diff_step(
            d, journey, f"{base}.steps[{new_index}]", new_index, old_steps[old_index], new_steps[new_index], moved_from
        )
    for old_index in deleted:
        step = old_steps[old_index]
        d.add(
            f"{base}.steps[{old_index}]",
            "removed",
            step,
            None,
            f"{_step_label(journey, old_index, step)} removed ({step.method.value} {step.path})",
        )
    for new_index in inserted:
        step = new_steps[new_index]
        d.add(
            f"{base}.steps[{new_index}]",
            "added",
            None,
            step,
            f"{_step_label(journey, new_index, step)} added ({step.method.value} {step.path})",
        )


def _was_moved(old_keys, new_keys, old_index) -> bool:
    """A step moved when the steps before it are not simply one shorter or longer.

    Inserting a step shifts every later step by one; that is not a move. We call it a
    move only when the step's position among the steps the two plans share changed.
    """
    shared = [k for k in old_keys if k in new_keys]
    shared_new = [k for k in new_keys if k in old_keys]
    key = old_keys[old_index]
    if shared.count(key) != 1 or shared_new.count(key) != 1:
        return False
    return shared.index(key) != shared_new.index(key)


def _diff_journeys(d: _Diff, before: LoadModel, after: LoadModel) -> None:
    for old_index, new_index in _match_journeys(before.scenarios, after.scenarios):
        if new_index is None:
            scenario = before.scenarios[old_index]
            d.add(
                f"scenarios[{old_index}]",
                "removed",
                scenario,
                None,
                f"Journey '{scenario.name}' removed ({len(scenario.steps)} step(s))",
            )
            continue
        if old_index is None:
            scenario = after.scenarios[new_index]
            d.add(
                f"scenarios[{new_index}]",
                "added",
                None,
                scenario,
                f"Journey '{scenario.name}' added ({len(scenario.steps)} step(s))",
            )
            continue
        old, new = before.scenarios[old_index], after.scenarios[new_index]
        base = f"scenarios[{new_index}]"
        if old.name != new.name:
            d.add(f"{base}.name", "changed", old.name, new.name, f"Journey '{old.name}' renamed to '{new.name}'")
        if old.weight != new.weight:
            d.add(
                f"{base}.weight",
                "changed",
                old.weight,
                new.weight,
                f"Journey '{new.name}': traffic weight changed from {old.weight:g} to {new.weight:g}",
            )
        if old.think_time != new.think_time:
            d.add(
                f"{base}.think_time",
                "changed",
                old.think_time,
                new.think_time,
                f"Journey '{new.name}': think time changed from "
                f"{old.think_time.min_seconds:g}–{old.think_time.max_seconds:g}s to "
                f"{new.think_time.min_seconds:g}–{new.think_time.max_seconds:g}s",
            )
        _diff_steps(d, new.name, base, old.steps, new.steps)


def _diff_browser(d: _Diff, before: LoadModel, after: LoadModel) -> None:
    old = {page.name: page for page in before.browser.pages} if before.browser else {}
    new = {page.name: page for page in after.browser.pages} if after.browser else {}
    for name in old.keys() - new.keys():
        d.add(f"browser.pages.{name}", "removed", old[name].model_dump(), None, f"Removed page {name!r}")
    for name in new.keys() - old.keys():
        d.add(f"browser.pages.{name}", "added", None, new[name].model_dump(), f"Added page {name!r}")
    for name in old.keys() & new.keys():
        if old[name] != new[name]:
            d.add(
                f"browser.pages.{name}",
                "changed",
                old[name].model_dump(),
                new[name].model_dump(),
                f"Changed page {name!r}",
            )
    old_journeys = {journey.name: journey for journey in before.browser.journeys} if before.browser else {}
    new_journeys = {journey.name: journey for journey in after.browser.journeys} if after.browser else {}
    for name in sorted(old_journeys.keys() - new_journeys.keys()):
        d.add(f"browser.journeys.{name}", "removed", old_journeys[name].model_dump(), None, f"Removed journey {name!r}")
    for name in sorted(new_journeys.keys() - old_journeys.keys()):
        d.add(
            f"browser.journeys.{name}",
            "added",
            None,
            new_journeys[name].model_dump(),
            f"Added browser journey {name!r} ({len(new_journeys[name].steps)} steps)",
        )
    for name in sorted(old_journeys.keys() & new_journeys.keys()):
        if old_journeys[name] != new_journeys[name]:
            d.add(
                f"browser.journeys.{name}",
                "changed",
                old_journeys[name].model_dump(),
                new_journeys[name].model_dump(),
                f"Changed browser journey {name!r}",
            )
    if before.browser and after.browser and before.browser.vus_per_page != after.browser.vus_per_page:
        d.add(
            "browser.vus_per_page",
            "changed",
            before.browser.vus_per_page,
            after.browser.vus_per_page,
            f"Browser users per page {before.browser.vus_per_page} → {after.browser.vus_per_page}",
        )


def diff_models(before: LoadModel, after: LoadModel) -> list[PlanChange]:
    """Every difference between two plans, in a stable, readable order."""
    d = _Diff()
    _diff_top(d, before, after)
    _diff_profile(d, before, after)
    _diff_thresholds(d, before, after)
    _diff_browser(d, before, after)
    _diff_headers(d, before, after)
    _diff_data(d, before, after)
    _diff_journeys(d, before, after)
    return d.items


def diff_dicts(before: LoadModel, after: LoadModel) -> list[dict]:
    return [change.to_dict() for change in diff_models(before, after)]


def change_counts(changes: list[dict]) -> dict:
    counts = {"added": 0, "removed": 0, "changed": 0}
    for change in changes:
        counts[change["kind"]] += 1
    return counts


__all__ = ["PlanChange", "diff_models", "diff_dicts", "change_counts"]
