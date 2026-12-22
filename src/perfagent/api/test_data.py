"""Test data manager (SCR-2): a project's data files, the tests that use them, rows left, refresh.

GET  /api/projects/{project_id}/data-files                   every data file a test of the project uses
POST /api/projects/{project_id}/data-files/{data_file_id}    replace a file's rows with a new upload

Rows left: with "each row once" (unique) a run uses one row per journey iteration and every
run starts again from the first row, so the rows a full run needs are the iterations of the
test's latest full run. A file with fewer rows than that stops the next run early.

Refresh keeps the file's name and id, so the plans that use it need no change. A test's
verified script keeps the rows it was made with (scripts are frozen), so the list says which
tests need their script generated again to use the new rows. Values never go to AI.
"""

from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from perfagent import audit, fastjson
from perfagent.api.docs import doc
from perfagent.data.loader import load_data
from perfagent.data.stats import MAX_DATA_BYTES, row_limit_problem, stats_json
from perfagent.db import DataFileRow, PlanRow, RunResultRow, ScriptRow, get_session
from perfagent.db.models import ProjectRow, ScriptSnapshotRow

router = APIRouter()
MAX_PLANS = 2000
MAX_RUNS = 2000
DATA_EXTENSIONS = {".csv", ".tsv", ".txt", ".json", ".jsonl", ".ndjson"}


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _resolve(session, data_file: dict) -> DataFileRow | None:
    """The stored file a plan uses: by id, or (older plans) the newest file with its name."""
    if data_file.get("data_file_id"):
        return session.get(DataFileRow, data_file["data_file_id"])
    if not data_file.get("filename"):
        return None
    return (
        session.query(DataFileRow)
        .filter(DataFileRow.filename == data_file["filename"])
        .order_by(DataFileRow.created_at.desc())
        .first()
    )


def _plans_using(session, project_id: str | None = None) -> list[tuple[PlanRow, dict, DataFileRow]]:
    query = session.query(PlanRow).filter(PlanRow.project_id.is_not(None))
    if project_id:
        query = query.filter(PlanRow.project_id == project_id)
    found = []
    for plan in query.order_by(PlanRow.created_at.desc()).limit(MAX_PLANS):
        try:
            model = json.loads(plan.load_model_json or "{}")
        except ValueError:
            continue
        data_file = model.get("data_file") or {}
        if not data_file:
            continue
        row = _resolve(session, data_file)
        if row is not None:
            found.append((plan, model, row))
    return found


def _latest_full_iterations(session, plan_ids: list[str]) -> dict[str, dict]:
    latest: dict[str, dict] = {}
    if not plan_ids:
        return latest
    rows = (
        session.query(RunResultRow)
        .filter(RunResultRow.plan_id.in_(plan_ids))
        .order_by(RunResultRow.created_at.desc(), RunResultRow.id.desc())
        .limit(MAX_RUNS)
    )
    for row in rows:
        if row.plan_id in latest:
            continue
        try:
            report = fastjson.loads(row.report_json or "{}")
        except ValueError:
            continue
        execution = report.get("execution") or {}
        if report.get("status", "finished") != "finished" or execution.get("mode", "full") != "full":
            continue
        iterations = (report.get("snapshot") or {}).get("iterations")
        latest[row.plan_id] = {
            "run_id": row.id,
            "at": row.created_at.isoformat(),
            "iterations": iterations if isinstance(iterations, int) else None,
        }
    return latest


def _script_rows_current(session, plan_id: str, content: str) -> bool | None:
    """Whether the plan's newest script was made with these rows (None: no script yet)."""
    script = (
        session.query(ScriptRow)
        .filter(ScriptRow.plan_id == plan_id)
        .order_by(ScriptRow.created_at.desc(), ScriptRow.id.desc())
        .first()
    )
    snapshot = session.get(ScriptSnapshotRow, script.id) if script else None
    if snapshot is None:
        return None
    return _digest(snapshot.data_content or "") == _digest(content)


def project_data_files(session, project_id: str) -> list[dict]:
    used = _plans_using(session, project_id)
    latest = _latest_full_iterations(session, [plan.id for plan, _, _ in used])
    files: dict[str, dict] = {}
    for plan, model, row in used:
        entry = files.setdefault(
            row.id,
            {
                "data_file_id": row.id,
                "filename": row.filename,
                "source_format": row.source_format,
                "fields": row.columns,
                "row_count": row.row_count,
                "uploaded_at": row.created_at.isoformat(),
                "tests": [],
                "rows_needed": None,
            },
        )
        row_mode = (model.get("data_file") or {}).get("row_mode") or "random"
        run = latest.get(plan.id)
        needed = run["iterations"] if run and row_mode == "unique" else None
        entry["tests"].append(
            {
                "plan_id": plan.id,
                "test_name": model.get("test_name") or plan.goal or "Test " + plan.id[:8],
                "row_mode": row_mode,
                "latest_run": run,
                "rows_needed": needed,
                "script_current": _script_rows_current(session, plan.id, row.content),
            }
        )
        if needed is not None:
            entry["rows_needed"] = max(entry["rows_needed"] or 0, needed)
    for entry in files.values():
        needed = entry["rows_needed"]
        entry["rows_left"] = entry["row_count"] - needed if needed is not None else None
    return sorted(files.values(), key=lambda item: item["filename"].lower())


@router.get("/api/projects/{project_id}/data-files", **doc("GET", "/api/projects/{project_id}/data-files"))
def list_data_files(project_id: str) -> dict:
    with get_session() as s:
        if s.get(ProjectRow, project_id) is None:
            raise HTTPException(404, "Project not found")
        return {"files": project_data_files(s, project_id)}


@router.post(
    "/api/projects/{project_id}/data-files/{data_file_id}",
    **doc("POST", "/api/projects/{project_id}/data-files/{data_file_id}"),
)
async def refresh_data_file(project_id: str, data_file_id: str, file: UploadFile) -> dict:
    from perfagent.api.app import _read_text_upload

    _, content = await _read_text_upload(file, "data.csv", DATA_EXTENSIONS, limit=MAX_DATA_BYTES)
    # Parsing a large file takes a few hundred ms: a worker thread does it, so other
    # requests are not held up meanwhile.
    return await run_in_threadpool(_replace_data_file, project_id, data_file_id, content)


def _replace_data_file(project_id: str, data_file_id: str, content: str) -> dict:
    with get_session() as s:
        if s.get(ProjectRow, project_id) is None:
            raise HTTPException(404, "Project not found")
        users = [(plan, row) for plan, _, row in _plans_using(s) if row.id == data_file_id]
        if not any(plan.project_id == project_id for plan, _ in users):
            raise HTTPException(404, "No test in this project uses that data file.")
        if any(plan.project_id != project_id for plan, _ in users):
            raise HTTPException(
                409, "Tests in another project use this data file too. Upload a new file in each test instead."
            )
        row = users[0][1]
        try:
            # Read with the stored name, so the format the scripts expect stays the same.
            dataset = load_data(row.filename, content)
        except (ValueError, RecursionError) as exc:
            raise HTTPException(400, f"invalid data file: {str(exc)[:200]}") from exc
        missing = [field for field in row.columns if field not in dataset.fields]
        if missing:
            raise HTTPException(
                400, "The new file is missing these columns, which the tests use: " + ", ".join(missing) + "."
            )
        if not dataset.row_count:
            raise HTTPException(400, "The new file has no rows.")
        if too_many := row_limit_problem(dataset.row_count):
            raise HTTPException(413, too_many)
        before = row.row_count
        row.content = content
        row.columns_csv = ",".join(dataset.fields)
        row.row_count = dataset.row_count
        row.stats_json = stats_json(dataset.fields, dataset.rows)
        s.commit()
        filename = row.filename
        files = project_data_files(s, project_id)
    audit.record(
        "data_file.refreshed",
        entity="data_file",
        entity_id=data_file_id,
        summary=f"Replaced the rows of {filename}: {before} rows before, {dataset.row_count} now",
    )
    return {
        "file": next((item for item in files if item["data_file_id"] == data_file_id), None),
        "warnings": dataset.warnings,
    }


__all__ = ["project_data_files", "router"]
