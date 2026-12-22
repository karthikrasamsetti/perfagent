"""Trace approved requirements to the measurements that prove them.

Three kinds of executable requirement exist in an approved plan:

* ``threshold`` — a numeric pass rule (metric, operator, limit, optional scope);
* ``check``     — a response expectation on one request (k6 check label);
* ``traffic``   — the workload's HTTP request-rate target.

Business statements (``LoadModel.success_criteria``) link to these by a stable
reference so that editing a limit does not silently drop the link. Results are
derived only from saved evidence; anything not measured is reported as
``Insufficient evidence`` rather than treated as a pass.
"""

import hashlib
import json

MET, BREACHED, MISSING = "Met", "Breached", "Insufficient evidence"


def _digest(fields: dict) -> str:
    signature = json.dumps(fields, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(signature.encode()).hexdigest()[:20]


def threshold_ref(rule) -> str:
    get = rule.get if isinstance(rule, dict) else lambda key: getattr(rule, key)
    step, journey = get("step") or "", get("journey") or ""
    tag = (rule.get("tag") if isinstance(rule, dict) else getattr(rule, "tag", "")) or ""
    page = (rule.get("page") if isinstance(rule, dict) else getattr(rule, "page", "")) or ""
    scope, name = (
        ("step", step)
        if step
        else ("journey", journey)
        if journey
        else ("tag", tag)
        if tag
        else ("page", page)
        if page
        else ("test", "")
    )
    return f"threshold:{get('metric')}:{scope}:{name}"


def check_ref(step: str, label: str) -> str:
    return f"check:{step}:{label}"


TRAFFIC_REF = "traffic"


def approved_requirements(model) -> list[dict]:
    """Every executable requirement in the plan, in Review order."""
    rows = []
    for rule in model.thresholds:
        fields = {
            "metric": rule.metric,
            "op": rule.op,
            "target": rule.value,
            "step": rule.step or "",
            "journey": rule.journey or "",
        }
        if getattr(rule, "tag", ""):
            fields["tag"] = rule.tag  # only when set, so earlier rules keep their IDs
        if getattr(rule, "page", ""):
            fields["page"] = rule.page
        if getattr(rule, "browser_journey", ""):
            fields["browser_journey"] = rule.browser_journey
            if getattr(rule, "browser_step", ""):
                fields["browser_step"] = rule.browser_step
        # The ID scheme predates other kinds; keep it so saved runs still match.
        rows.append({**fields, "id": _digest(fields), "kind": "threshold", "ref": threshold_ref(fields)})
    for scenario in model.scenarios:
        for step in scenario.steps:
            for assertion in step.assertions:
                fields = {"kind": "check", "step": step.name, "journey": scenario.name, "check": assertion.label}
                rows.append(
                    {
                        **fields,
                        "id": _digest(fields),
                        "ref": check_ref(step.name, assertion.label),
                        "metric": "check",
                        "op": "",
                        "target": None,
                    }
                )
    rate = model.load_profile.target_request_rate
    if rate:
        fields = {"kind": "traffic", "target": rate}
        rows.append(
            {
                **fields,
                "id": _digest(fields),
                "ref": TRAFFIC_REF,
                "metric": "http_request_rate",
                "op": ">=",
                "step": "",
                "journey": "",
            }
        )
    return rows


def requirement_catalog(model) -> list[dict]:
    """Linkable references with a readable label, de-duplicated, for Review."""
    seen, catalog = set(), []
    for row in approved_requirements(model):
        if row["ref"] in seen:
            continue
        seen.add(row["ref"])
        catalog.append({"ref": row["ref"], "kind": row["kind"], "label": describe(row)})
    return catalog


def _scope_label(row: dict) -> str:
    if row.get("browser_journey"):
        journey = f"Browser journey {row['browser_journey']}"
        return f"{journey} · step {row['browser_step']}" if row.get("browser_step") else journey
    return (
        row.get("step")
        or row.get("journey")
        or (f"Tag {row['tag']}" if row.get("tag") else "")
        or (f"Page {row['page']}" if row.get("page") else "Whole test")
    )


def describe(row: dict) -> str:
    if row["kind"] == "check":
        return f"{row['step']} · {row['check']}"
    if row["kind"] == "traffic":
        return f"Whole test · at least {row['target']:g} HTTP requests/s"
    scope = _scope_label(row)
    return f"{scope} · {row['metric'].replace('_ms', '').replace('_', ' ')} {row['op']} {_display(row['metric'], row['target'])}"


def unresolved_links(model) -> list[tuple[str, str]]:
    refs = {row["ref"] for row in approved_requirements(model)}
    return [(item.text, link) for item in model.success_criteria for link in item.links if link not in refs]


def _display(metric, value):
    if not isinstance(value, (float, int)) or isinstance(value, bool):
        return "Unavailable"
    if metric == "checks_rate" or metric.endswith("error_rate"):
        return f"{value * 100:.4g}%"
    return f"{value:.4g} ms" if metric.endswith("_ms") else f"{value:.4g}"


def _threshold_result(rule, checks, status):
    match = next(
        (
            check
            for check in checks
            if all(check.get(key) == rule[key] for key in ("metric", "op", "target"))
            and all((check.get(key) or "") == (rule.get(key) or "") for key in ("step", "journey", "tag", "page"))
            # Rules saved before browser journeys carried their scope match as before.
            and all(
                (check.get(key) or "") == (rule.get(key) or "")
                for key in ("browser_journey", "browser_step")
                if "browser_journey" in rule
            )
        ),
        {},
    )
    actual = match.get("actual")
    outcome = match.get("passed") if status == "finished" and actual is not None else None
    return {
        "scope": _scope_label(
            rule
            if "browser_journey" in rule
            else {**rule, **{key: match[key] for key in ("browser_journey", "browser_step") if match.get(key)}}
        ),
        "limit": f"{rule['op']} {_display(rule['metric'], rule['target'])}",
        "measured": _display(rule["metric"], actual),
        "result": MET if outcome is True else BREACHED if outcome is False else MISSING,
    }


def _check_counts(rule, snapshot, unique_labels):
    for item in snapshot.get("checks_by_scope") or []:
        if item.get("endpoint") == rule["step"] and item.get("check") == rule["check"]:
            return item.get("passed"), item.get("failed")
    if rule["check"] in unique_labels:
        # Older evidence counted checks by label only; that is exact when the label is unique.
        for item in snapshot.get("checks") or []:
            if item.get("name") == rule["check"]:
                return item.get("passed"), item.get("failed")
    return None, None


def _check_result(rule, snapshot, status, unique_labels):
    passed, failed = _check_counts(rule, snapshot, unique_labels)
    counted = type(passed) is int and type(failed) is int and passed + failed > 0
    if not counted:
        measured, result = "Unavailable", MISSING
    else:
        total = passed + failed
        measured = f"{100 * passed / total:.4g}% passed ({failed:,} of {total:,} failed)"
        result = BREACHED if failed else MET if status == "finished" else MISSING
    return {"scope": rule["step"], "limit": "Every response", "measured": measured, "result": result}


def _traffic_result(rule, delivery, status):
    rate = next((item for item in (delivery or {}).get("rates") or [] if item.get("unit") == "req/s"), None)
    achieved = rate.get("achieved") if rate else None
    if status != "finished" or achieved is None:
        result = MISSING
    else:
        result = MET if achieved >= rule["target"] else BREACHED
        # Journeys in flight at the edges of the hold are allowed for, as in the k6 threshold
        # and the traffic delivery panel, so the report never says both "met" and "not met".
        if result == BREACHED and (delivery or {}).get("target_met") is True:
            result = MET
    allowed = result == MET and isinstance(achieved, (int, float)) and achieved < rule["target"]
    return {
        "scope": "Whole test",
        "limit": f">= {rule['target']:g} req/s"
        + (" (allowing journeys in flight at the hold edges)" if allowed else ""),
        "measured": f"{achieved:.4g} req/s" if isinstance(achieved, (int, float)) else "Unavailable",
        "result": result,
    }


def requirement_results(execution, checks, status, snapshot=None, delivery=None):
    rows = []
    if execution.get("script_edited") or execution.get("mode") == "smoke":
        return rows
    approved = execution.get("approved_requirements") or []
    labels = [rule.get("check") for rule in approved if rule.get("kind") == "check"]
    unique_labels = {label for label in labels if labels.count(label) == 1}
    for rule in approved:
        kind = rule.get("kind", "threshold")
        if kind == "check":
            outcome = _check_result(rule, snapshot or {}, status, unique_labels)
            metric = "Response check"
        elif kind == "traffic":
            outcome = _traffic_result(rule, delivery, status)
            metric = "HTTP request rate"
        else:
            outcome = _threshold_result(rule, checks, status)
            metric = rule["metric"]
        label = (
            rule["check"]
            if kind == "check"
            else metric
            if kind == "traffic"
            else rule["metric"].replace("_ms", "").replace("_", " ")
        )
        rows.append(
            {
                **rule,
                "kind": kind,
                "ref": rule.get("ref") or threshold_ref(rule),
                "description": describe({**rule, "kind": kind}),
                **outcome,
                "requirement": label,
                "metric": metric if kind != "threshold" else rule["metric"],
            }
        )
    return rows


def criteria_summary(results) -> str:
    if not results:
        return ""
    counts = {}
    for row in results:
        counts[row["result"]] = counts.get(row["result"], 0) + 1
    parts = [f"{counts.get('Met', 0)} of {len(results)} met"]
    parts += [f"{counts[key]} {key.lower()}" for key in ("Not met", MISSING, "Not measured") if counts.get(key)]
    return " · ".join(parts)


def criteria_results(execution, requirement_rows):
    """One outcome per business statement, derived from its linked requirements.

    A smoke run only checks that the journey works with one user; it does not judge the
    requirements, so its report lists none rather than marking each "Not measured"."""
    if execution.get("mode") == "smoke":
        return []
    by_ref = {}
    for row in requirement_rows:
        by_ref.setdefault(row["ref"], []).append(row)
    results = []
    for item in execution.get("success_criteria") or []:
        linked = [row for link in item.get("links") or [] for row in by_ref.get(link, [])]
        outcomes = {row["result"] for row in linked}
        if not linked:
            result = "Not measured"
        elif BREACHED in outcomes:
            result = "Not met"
        elif outcomes == {MET}:
            result = "Met"
        else:
            result = MISSING
        results.append(
            {
                "text": item.get("text", ""),
                "result": result,
                "evidence": [
                    {
                        "id": row["id"],
                        "description": row["description"],
                        "measured": row["measured"],
                        "result": row["result"],
                    }
                    for row in linked
                ],
            }
        )
    return results
