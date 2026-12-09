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


def save_result(eval_set: str, planner: str, result: dict, *, path: Path | None = None) -> dict:
    entry = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "set": eval_set,
        "planner": planner,
        "score": result.get("score"),
        "cases": len(result.get("cases", [])),
        "failed": failed_checks(result),
    }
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


__all__ = ["failed_checks", "history_path", "load_history", "save_result"]
