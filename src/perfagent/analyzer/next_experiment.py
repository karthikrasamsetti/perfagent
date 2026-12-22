"""What to test next: one follow-up experiment proposed from a report's own evidence.

Fixed rules decide the proposal (AI proposes, code decides, people approve): the person
reviews the follow-up as a new draft test and approves it like any other plan. Only the
load steps change, in the unit the run used.

  breaking point found     finer steps between the last load that held and the first that broke
  broke at the first stage lower steps to find a load that holds
  every stage held         push past the highest tested load (1.5x and 2x) to find the headroom
  throttling observed      hold just below, at and just above where throttling began
  run did not finish       repeat the same test to completion
  one request always fails fix that request first: more or less load will not change it
"""

from __future__ import annotations

import math

from perfagent.contracts.load_model import LoadModel, LoadProfileType, RateStage, Stage

HOLD_SECONDS = 30
RAMP_SECONDS = 10


def _num(value) -> float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _fmt(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.1f}"


def _steady(capacity: dict) -> list[dict]:
    stages = [
        s
        for s in capacity.get("stages") or []
        if _num(s.get("target_load")) is not None
        and not (_num(s.get("start_load")) is not None and s["target_load"] < s["start_load"])
    ]
    holds = [s for s in stages if s.get("kind") == "hold"]
    return holds if holds else stages


def _between(low: float, high: float, count: int = 3) -> list[int]:
    loads = sorted({max(1, round(low + (high - low) * k / (count + 1))) for k in range(1, count + 1)})
    return [load for load in loads if low < load < high] or [max(1, round((low + high) / 2))]


# Statuses that can come from load (timeouts, throttling, conflicts) rather than a broken request.
_LOAD_STATUSES = {"408", "409", "425", "429"}


def _functional_failure(snapshot: dict | None) -> dict | None:
    """A request that answered with the same client error every time, which load does not explain."""
    for endpoint in (snapshot or {}).get("per_endpoint") or []:
        total = endpoint.get("requests")
        if type(total) is not int or total <= 0:
            continue
        for status, count in (endpoint.get("status_codes") or {}).items():
            code = str(status)
            if count == total and len(code) == 3 and code.startswith("4") and code not in _LOAD_STATUSES:
                return {"endpoint": endpoint.get("name") or "One request", "status": code}
    return None


def propose(evidence: dict | None, status: str | None, snapshot: dict | None = None) -> dict | None:
    """The single follow-up experiment this report suggests, or None when there is none."""
    evidence = evidence or {}
    capacity = evidence.get("capacity") or {}
    broken = _functional_failure(snapshot)
    if broken:
        return {
            "kind": "fix_request",
            "title": f"Fix {broken['endpoint']} before testing more load",
            "why": f"Every {broken['endpoint']} request returned HTTP {broken['status']}, so the failure does not "
            "depend on load. Check its sign-in, request and test data with Verify test, then run again.",
            "unit": None,
            "loads": [],
        }
    if status and status != "finished":
        return {
            "kind": "repeat",
            "title": "Run the same test to completion",
            "why": "The run did not finish, so the result is partial. Repeat it before drawing conclusions.",
            "unit": None,
            "loads": [],
        }
    stages = _steady(capacity)
    if not stages:
        return None
    unit = stages[0].get("unit") or ""
    by_index = {s.get("index"): s for s in capacity.get("stages") or []}
    throttle = evidence.get("throttling") or {}
    if capacity.get("intent") == "rate_limit" and throttle.get("count") and throttle.get("stage") in by_index:
        at = by_index[throttle["stage"]]["target_load"]
        earlier = [s["target_load"] for s in stages if s["target_load"] < at]
        below = max(earlier) if earlier else max(1, at / 2)
        loads = sorted({max(1, round(below)), *_between(below, at, 1), max(1, round(at))})
        return {
            "kind": "confirm_limit",
            "title": f"Confirm where throttling starts near {_fmt(at)} {unit}",
            "why": f"Throttling began at stage {throttle['stage']}. Holding just below, at and around that load shows "
            "whether the limit is where the gateway is configured.",
            "unit": unit,
            "loads": loads,
        }
    breach = capacity.get("first_breach")
    highest = capacity.get("highest_passing_stage")
    if breach and breach.get("index") in by_index:
        broke = by_index[breach["index"]]["target_load"]
        if highest and _num(highest.get("target_load")) is not None and highest["target_load"] < broke:
            held = highest["target_load"]
            return {
                "kind": "narrow_limit",
                "title": f"Find the exact limit between {_fmt(held)} and {_fmt(broke)} {unit}",
                "why": f"Requirements held at {_fmt(held)} {unit} and broke at {_fmt(broke)} {unit}. "
                "Finer steps in between show where the limit really is.",
                "unit": unit,
                "loads": _between(held, broke),
            }
        # Only loads below the one that broke; at one user or less there is nothing lower to try.
        lower = sorted(load for load in {max(1, round(broke * f)) for f in (0.25, 0.5, 0.75)} if load < broke)
        if not lower:
            return None
        return {
            "kind": "find_floor",
            "title": f"Find a load that holds below {_fmt(broke)} {unit}",
            "why": "Requirements broke at the first stage, so no tested load held. Lower steps show what the system can carry.",
            "unit": unit,
            "loads": lower,
        }
    if capacity.get("conclusive") and all(s.get("within_rules") is not False for s in stages):
        top = max(s["target_load"] for s in stages)
        return {
            "kind": "find_headroom",
            "title": f"Find the headroom above {_fmt(top)} {unit}",
            "why": f"Every stage up to {_fmt(top)} {unit} met your requirements. Stepping to 1.5x and 2x shows how much "
            "room is left before they break.",
            "unit": unit,
            "loads": [round(top * 1.5), round(top * 2)],
        }
    return None


def apply_to_model(model: LoadModel, proposal: dict) -> LoadModel | None:
    """The same test with the proposal's load steps, or None when the workload shape cannot take them.

    Each load becomes a short ramp and a hold, in virtual users or request-rate stages,
    matching how the original test was driven.
    """
    loads = [int(load) for load in proposal.get("loads") or [] if load and load > 0]
    if not loads:
        return None
    updated = model.model_copy(deep=True)
    profile = updated.load_profile
    options = profile.executor_options
    if options is not None and options.executor == "ramping-arrival-rate":
        stages = []
        for load in loads:
            stages += [
                RateStage(duration_seconds=RAMP_SECONDS, target_rate=load),
                RateStage(duration_seconds=HOLD_SECONDS, target_rate=load),
            ]
        options.rate_stages = stages
        options.start_rate = 0
        profile.pre_allocated_vus = max(profile.pre_allocated_vus, max(loads) * 2)
    elif options is None and profile.arrival_rate is None and profile.target_request_rate is None:
        stages = []
        for load in loads:
            stages += [
                Stage(duration_seconds=RAMP_SECONDS, target_users=load),
                Stage(duration_seconds=HOLD_SECONDS, target_users=load),
            ]
        profile.type = LoadProfileType.RAMP
        profile.stages = stages
        profile.start_users = 0
    else:
        return None
    updated.test_intent = (
        "breaking_point" if proposal["kind"] in {"narrow_limit", "find_floor", "find_headroom"} else updated.test_intent
    )
    return updated
