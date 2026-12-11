"""Saved AI evaluation runs, so the AI quality screen can show scores over time.

``python -m perfagent.evaluation.run --save`` appends one line per run to
``<PERFAGENT_HOME or ~/.perfagent>/evaluations.jsonl``: when, which set, rules or AI, the
score and the checks that failed. Nothing here calls an AI provider.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

MAX_LINES = 500
MAX_FAILED = 40


def history_path() -> Path:
    from perfagent.config import get_settings

    home = (get_settings().perfagent_home or "").strip()
    return (Path(home).expanduser() if home else Path.home() / ".perfagent") / "evaluations.jsonl"


def failed_checks(result: dict) -> list[dict]:
    failed = []
    for case in result.get("cases", []):
        if case.get("error"):
            failed.append({"case": case["id"], "check": "error", "detail": str(case["error"])[:200]})
        for check in case.get("checks", []):
            if not check.get("passed"):
                failed.append(
                    {"case": case["id"], "check": check["name"], "detail": str(check.get("detail", ""))[:200]}
                )
    return failed[:MAX_FAILED]


def save_result(eval_set: str, planner: str, result: dict, *, path: Path | None = None, model: str = "") -> dict:
    entry = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "set": eval_set,
        "planner": planner,
        "model": model,
        "score": result.get("score"),
        "cases": len(result.get("cases", [])),
        "failed": failed_checks(result),
    }
    if result.get("usage"):
        entry["usage"] = result["usage"]
    judge = result.get("judge") or {}
    if judge.get("score") is not None:
        entry["judge_score"] = judge["score"]
    target = path or history_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")
    return entry


def load_history(*, path: Path | None = None, limit: int = MAX_LINES) -> list[dict]:
    target = path or history_path()
    if not target.exists():
        return []
    entries = []
    for line in target.read_text(encoding="utf-8").splitlines()[-limit:]:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("set") and isinstance(entry.get("score"), int | float):
            entries.append(entry)
    return entries


DROP_THRESHOLD = 0.05


def score_drops(history: list[dict], threshold: float = DROP_THRESHOLD) -> list[dict]:
    """Where the latest run of a set (same planner and model) scored lower than the run before."""
    latest: dict[tuple, list[dict]] = {}
    for entry in history:
        key = (entry["set"], entry.get("planner", ""), entry.get("model", ""))
        latest.setdefault(key, []).append(entry)
    drops = []
    for (eval_set, planner, model), runs in latest.items():
        if len(runs) < 2:
            continue
        before, now = runs[-2], runs[-1]
        for field_name, label in (("score", "score"), ("judge_score", "judge score")):
            old, new = before.get(field_name), now.get(field_name)
            if isinstance(old, int | float) and isinstance(new, int | float) and old - new >= threshold:
                drops.append(
                    {
                        "set": eval_set,
                        "planner": planner,
                        "model": model,
                        "measure": label,
                        "before": old,
                        "now": new,
                        "at": now["at"],
                        "previous_at": before["at"],
                    }
                )
    return drops


def latest_by_model(history: list[dict]) -> list[dict]:
    """The latest AI run of each set per model, for the model comparison table."""
    rows: dict[tuple, dict] = {}
    for entry in history:
        if entry.get("planner") == "ai":
            rows[(entry["set"], entry.get("model") or "configured")] = entry
    return [
        {
            "set": eval_set,
            "model": model,
            "at": entry["at"],
            "score": entry["score"],
            "judge_score": entry.get("judge_score"),
            "usage": entry.get("usage"),
        }
        for (eval_set, model), entry in sorted(rows.items())
    ]


__all__ = ["failed_checks", "history_path", "latest_by_model", "load_history", "save_result", "score_drops"]
