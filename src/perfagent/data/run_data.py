"""The data a run reads (F5): stored rows, or rows made from the plan's spec at run start.

A plan with generated rows keeps only the spec in its frozen snapshot. Each run, check
and export makes the rows here, tagged with the run so a second run uses new values.
"""

from __future__ import annotations

import hashlib
import json

from perfagent.contracts.load_model import LoadModel
from perfagent.data.generate import generate_csv, run_tag


def generator_of(model_or_json) -> dict | None:
    """The plan's row spec, or None when its rows come from a stored file."""
    if not model_or_json:
        return None
    try:
        model = model_or_json if isinstance(model_or_json, LoadModel) else LoadModel.model_validate_json(model_or_json)
    except ValueError:
        return None
    return model.data_file.generator if model.data_file else None


def spec_version(spec: dict) -> str:
    """The data version of generated rows: a hash of the spec, not of the rows."""
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def rows_for_run(model_or_json, data_filename: str, data_content: str, tag: str = "") -> tuple[str, str]:
    """(filename, content) a run uses. Generated rows are made now, tagged `tag`."""
    spec = generator_of(model_or_json)
    if spec is None:
        return data_filename, data_content
    model = model_or_json if isinstance(model_or_json, LoadModel) else LoadModel.model_validate_json(model_or_json)
    return model.data_file.filename, generate_csv(spec, run_tag(tag or "check"))
