"""How many data rows a full run needs, and whether the file has them (F5).

Rows are used in two ways (see generator/k6_data.py):
- per iteration: random rows always pass; sequential rows start again at the top;
  unique rows are dealt out across journeys in turn (journey i takes rows i, n+i, ...),
  so n journeys need n times the busiest journey's iterations;
- per user (once-per-user steps such as a sign-in): one row per user, numbered across
  machines, so every user and every browser user needs a row of its own.

Fixed-iteration tests are exact. Arrival-rate tests are planned (+2%: k6 may start a few
more). Closed tests (users that loop) depend on how fast the site answers, so they are
estimated from the latest full run (+10%), or unknown before the first one. Each extra
machine adds 2% for rounding. An exact shortage blocks the run; an estimate only warns.
"""

from __future__ import annotations

import math

from perfagent.contracts.load_model import LoadModel

ARRIVAL_MARGIN = 0.02
ESTIMATE_MARGIN = 0.10
MACHINE_MARGIN = 0.02
THIN_MARGIN = 0.10


def _ramp_area(start: float, stages: list[tuple[int, float]]) -> float:
    """Iterations of a ramping rate: the area under straight lines between stage targets."""
    area, rate = 0.0, start
    for seconds, target in stages:
        area += (rate + target) / 2 * seconds
        rate = target
    return area


def journey_iterations(model: LoadModel) -> tuple[list[float] | None, str]:
    """Planned iterations of each journey and how they are known: exact, planned or unknown."""
    profile, weights = model.load_profile, model.normalised_weights()
    options = profile.executor_options
    if profile.planned_iterations is not None:
        # Users and iterations are split by weight; rounding can give a journey one more.
        return [profile.planned_iterations * w + 1 for w in weights], "exact"
    request_rate = profile.target_request_rate
    seconds = profile.total_seconds
    if profile.executor == "constant-arrival-rate":
        if all(sc.target_request_rate for sc in model.scenarios):
            per_journey = [sc.target_request_rate / sc.iteration_requests for sc in model.scenarios]
        else:
            per_journey = [(model.planned_iteration_rate or 0) * w for w in weights]
        return [rate * seconds for rate in per_journey], "planned"
    if profile.executor == "ramping-arrival-rate" and options:
        stages = [(stage.duration_seconds, stage.target_rate) for stage in options.rate_stages]
        if request_rate and all(sc.target_request_rate for sc in model.scenarios):
            per_journey = [
                _ramp_area(0, [(s, sc.target_request_rate if t else 0) for s, t in stages]) / sc.iteration_requests
                for sc in model.scenarios
            ]
        else:
            units = [sc.iteration_requests if request_rate else 1 for sc in model.scenarios]
            per_journey = [
                _ramp_area(options.start_rate * w, [(s, t * w) for s, t in stages]) / unit
                for w, unit in zip(weights, units, strict=True)
            ]
        return per_journey, "planned"
    return None, "unknown"


def _referenced(model: LoadModel) -> bool:
    from perfagent.generator.k6_data import uses_data

    return uses_data(model)


def rows_needed(
    model: LoadModel,
    *,
    last_iterations: int | None = None,
    machines: int = 1,
    repeats: dict[str, int] | None = None,
) -> dict | None:
    """The "Enough rows" verdict for a full run, or None when the test reads no data.

    status: "ok", "warn" (may run short, rows shared, or values repeat) or "short"
    (the run would stop early or reuse rows it must not).
    """
    if not model.data_file or not _referenced(model):
        return None
    data = model.data_file
    available, mode = data.row_count, data.row_mode
    n = max(1, len(model.scenarios))
    machine_factor = 1 + MACHINE_MARGIN * max(0, machines - 1)
    notes: list[str] = []
    status = "ok"

    def worse(new: str) -> None:
        nonlocal status
        order = {"ok": 0, "warn": 1, "short": 2}
        status = new if order[new] > order[status] else status

    users = model.load_profile.peak_users + model.browser_vus
    per_user = any(sc.user_steps for sc in model.scenarios)
    if per_user:
        users_needed = math.ceil(users * machine_factor)
        if users_needed > available:
            if mode == "unique":
                worse("short")
                notes.append(f"Each of {users:,} users signs in with its own row, but the file has {available:,}.")
            else:
                worse("warn")
                notes.append(f"{users:,} users share {available:,} rows for their once-per-user steps.")

    iterations, basis = journey_iterations(model)
    needed: int | None = None
    exact = basis == "exact"
    if iterations is not None:
        margin = 1 if exact else 1 + ARRIVAL_MARGIN
        needed = math.ceil(n * max(iterations) * margin * machine_factor)
    elif last_iterations:
        weights = model.normalised_weights()
        needed = math.ceil(n * last_iterations * max(weights) * (1 + ESTIMATE_MARGIN) * machine_factor)
        basis = "estimate"

    if mode == "unique":
        if needed is None:
            notes.append("Rows needed are known after the first full run. The test stops if rows run out.")
        elif needed > available:
            if basis == "estimate":
                worse("warn")
                notes.append(
                    f"The last full run would need about {needed:,} rows; the file has {available:,}. "
                    "The test stops if rows run out."
                )
            else:
                worse("short")
                notes.append(f"The test needs {needed:,} rows, each used once; the file has {available:,}.")
        elif available - needed < needed * THIN_MARGIN:
            worse("warn")
            notes.append(f"Needs {needed:,} of {available:,} rows: less than 10% to spare.")
        for column, count in sorted((repeats or {}).items()):
            worse("warn")
            notes.append(
                f"Column {column} repeats {count:,} time{'s' if count != 1 else ''}, so some rows are not unique."
            )
    elif mode == "sequential" and needed is not None and needed > available:
        worse("warn")
        notes.append(f"About {needed:,} iterations read {available:,} rows, so rows start again from the top.")

    if not notes:
        if mode == "random":
            notes.append(f"{available:,} rows, picked at random; repeats are fine.")
        elif needed is not None:
            notes.append(f"Needs {'about ' if not exact else ''}{needed:,} of {available:,} rows.")
        else:
            notes.append(f"{available:,} rows.")
    return {
        "status": status,
        "needed": needed,
        "available": available,
        "users": users if per_user else None,
        "basis": basis,
        "row_mode": mode,
        "detail": " ".join(notes),
    }
