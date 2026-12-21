"""Generated test data and rows needed (F5).

POST /api/data/generate      check a row spec; the columns and three masked sample rows
POST /api/data/generate.csv  the rows as a CSV file, to look at or keep
POST /api/data/rows-needed   whether a plan's data has enough rows for a full run

Nothing here is stored: the spec lives in the plan, and rows are made again at each run.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError

from perfagent.api.docs import doc
from perfagent.contracts.load_model import DataFile, LoadModel
from perfagent.data.generate import env_columns, generate_csv
from perfagent.data.loader import load_data
from perfagent.data.rows_needed import rows_needed
from perfagent.db import DataFileRow, get_session
from perfagent.explorer import mask as explorer_mask

router = APIRouter()
SAMPLE_ROWS = 3


class GenerateBody(BaseModel):
    spec: dict
    filename: str = Field(default="generated.csv", max_length=120)


def _checked(body: GenerateBody) -> DataFile:
    try:
        return DataFile(filename=body.filename, fields=["_"], generator=body.spec)
    except ValidationError as error:
        message = error.errors()[0]["msg"].removeprefix("Value error, ")
        raise HTTPException(422, message) from None


@router.post("/api/data/generate", **doc("POST", "/api/data/generate"))
def preview_generated_rows(body: GenerateBody) -> dict:
    data = _checked(body)
    spec = data.generator
    rows = load_data(data.filename, generate_csv({**spec, "rows": min(spec["rows"], SAMPLE_ROWS)}, "preview")).rows
    from_env = env_columns(spec)
    # Values are masked as uploads are; an env column shows where its value comes from, never the value.
    samples = [{**explorer_mask(row), **{name: f"from {env}" for name, env in from_env.items()}} for row in rows]
    return {
        "filename": data.filename,
        "fields": data.fields,
        "row_count": data.row_count,
        "env_columns": from_env,
        "sample_rows": samples,
    }


@router.post("/api/data/generate.csv", **doc("POST", "/api/data/generate.csv"))
def download_generated_rows(body: GenerateBody) -> Response:
    data = _checked(body)
    return Response(
        generate_csv(data.generator, "download"),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{data.filename}"', "Cache-Control": "no-store"},
    )


class RowsNeededBody(BaseModel):
    load_model: LoadModel
    machines: int = Field(default=1, ge=1, le=20)
    plan_id: str | None = Field(default=None, max_length=64)


@router.post("/api/data/rows-needed", **doc("POST", "/api/data/rows-needed"))
def plan_rows_needed(body: RowsNeededBody) -> dict:
    from perfagent.api.test_data import _latest_full_iterations
    from perfagent.generator.k6_data import referenced_fields

    model = body.load_model
    last, repeats = None, {}
    with get_session() as s:
        if body.plan_id:
            last = _latest_full_iterations(s, [body.plan_id]).get(body.plan_id, {}).get("iterations")
        data = model.data_file
        if data and data.data_file_id and data.row_mode == "unique":
            stored = s.get(DataFileRow, data.data_file_id)
            stats = json.loads(stored.stats_json or "{}") if stored is not None else {}
            used = referenced_fields(model)
            repeats = {name: v["repeats"] for name, v in stats.items() if name in used and v.get("repeats")}
    verdict = rows_needed(model, last_iterations=last, machines=body.machines, repeats=repeats)
    return verdict or {"status": "none", "detail": "This test reads no data file."}
