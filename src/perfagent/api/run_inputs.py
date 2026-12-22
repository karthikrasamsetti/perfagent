"""Freeze script inputs once; reports expose hashes, never headers or data values."""

import hashlib
import json

from fastapi import HTTPException

from perfagent.analyzer.requirements import approved_requirements
from perfagent.api.test_identity import model_identity
from perfagent.contracts.load_model import LoadModel
from perfagent.data.run_data import spec_version
from perfagent.db import DataFileRow
from perfagent.db.models import ScriptSnapshotRow
from perfagent.generator.k6_renderer import scenario_key, steady_request_tolerance


def planned_phases(model: LoadModel) -> list[dict]:
    profile = model.load_profile
    if profile.executor_options:
        options = profile.executor_options
        if options.executor != "ramping-arrival-rate":
            return [
                {"label": options.executor.replace("-", " ").capitalize(), "start_s": 0, "end_s": profile.total_seconds}
            ]
        elapsed = 0
        phases = []
        for stage in options.rate_stages:
            end = elapsed + stage.duration_seconds
            if profile.target_request_rate:
                previous = options.start_rate if not phases else phases[-1]["target_rps"]
                label = (
                    "Ramp up"
                    if stage.target_rate > previous
                    else "Ramp down"
                    if stage.target_rate < previous
                    else "Steady state"
                )
                phases.append({"label": label, "start_s": elapsed, "end_s": end, "target_rps": stage.target_rate})
                elapsed = end
                continue
            phases.append({"label": f"Target {stage.target_rate} iterations/s", "start_s": elapsed, "end_s": end})
            elapsed = end
        return phases
    if profile.arrival_rate:
        return [{"label": "Constant arrival rate", "start_s": 0, "end_s": profile.total_seconds}]
    phases = []
    elapsed, users = 0, profile.start_users
    for stage in profile.stages:
        end = elapsed + stage.duration_seconds
        label = (
            "Ramp up" if stage.target_users > users else "Ramp down" if stage.target_users < users else "Steady state"
        )
        phases.append({"label": label, "start_s": elapsed, "end_s": end})
        elapsed, users = end, stage.target_users
    return phases


def planned_stages(model: LoadModel) -> list[dict]:
    """Planned load per stage, for stage-by-stage capacity findings.

    Each stage ramps linearly from `start_load` to `target_load` in `unit`
    (VUs, req/s or iterations/s) between `start_s` and `end_s`.
    """
    profile = model.load_profile
    options = profile.executor_options
    stages = []
    if options and options.executor == "ramping-arrival-rate":
        unit = "req/s" if profile.target_request_rate else "iterations/s"
        elapsed, load = 0, options.start_rate
        for stage in options.rate_stages:
            stages.append(
                {
                    "index": len(stages) + 1,
                    "start_s": elapsed,
                    "end_s": elapsed + stage.duration_seconds,
                    "unit": unit,
                    "start_load": load,
                    "target_load": stage.target_rate,
                }
            )
            elapsed, load = elapsed + stage.duration_seconds, stage.target_rate
        return stages
    if options:
        return [
            {
                "index": 1,
                "start_s": 0,
                "end_s": profile.total_seconds,
                "unit": "VUs",
                "start_load": profile.peak_users,
                "target_load": profile.peak_users,
            }
        ]
    if profile.arrival_rate:
        rate = profile.target_request_rate or model.planned_iteration_rate
        unit = "req/s" if profile.target_request_rate else "iterations/s"
        return [
            {
                "index": 1,
                "start_s": 0,
                "end_s": profile.total_seconds,
                "unit": unit,
                "start_load": rate,
                "target_load": rate,
            }
        ]
    elapsed, users = 0, profile.start_users
    for stage in profile.stages:
        stages.append(
            {
                "index": len(stages) + 1,
                "start_s": elapsed,
                "end_s": elapsed + stage.duration_seconds,
                "unit": "VUs",
                "start_load": users,
                "target_load": stage.target_users,
            }
        )
        elapsed, users = elapsed + stage.duration_seconds, stage.target_users
    return stages


def script_workload_version(content: str, model_json: str, data_content: str) -> str:
    return hashlib.sha256((content + model_json + data_content).encode()).hexdigest()


def freeze_script(session, script, model: LoadModel, *, generated=False):
    saved = session.get(ScriptSnapshotRow, script.id)
    if saved is not None:
        return saved
    filename, content = "", ""
    spec = model.data_file.generator if model.data_file else None
    if spec is not None:
        filename = model.data_file.filename  # rows are made at each run start; the spec is in the model
    elif model.data_file:
        data = (
            session.get(DataFileRow, model.data_file.data_file_id)
            if model.data_file.data_file_id
            else session.query(DataFileRow)
            .filter(DataFileRow.filename == model.data_file.filename)
            .order_by(DataFileRow.created_at.desc())
            .first()
        )
        if data is None:
            raise HTTPException(400, "The test data file is missing. Attach it before running.")
        filename, content = data.filename, data.content
        model.data_file.data_file_id = data.id
    model_json = model.model_dump_json()
    signature = script_workload_version(script.content, model_json, content)
    metadata = {
        **(
            {
                "approved_requirements": approved_requirements(model),
                "success_criteria": [item.model_dump() for item in model.success_criteria],
            }
            if generated
            else {}
        ),
        **model_identity(model, script.filename),
        "workload_version": signature,
        "data_version": spec_version(spec)
        if spec is not None
        else (hashlib.sha256(content.encode()).hexdigest() if content else None),
        "environment": model.environment,
        "test_intent": model.test_intent,
        "step_names": [step.name for scenario in model.scenarios for step in scenario.steps],
        "duration_seconds": model.load_profile.total_seconds,
        "peak_users": model.load_profile.peak_users,
        # Browser users run beside the API load and k6 counts them in its active users.
        **({"browser_users": model.browser_vus} if model.browser_vus else {}),
        "arrival_rate": model.load_profile.arrival_rate,
        "planned_iteration_rate": model.planned_iteration_rate,
        "requests_per_iteration": model.iteration_time_unit_seconds
        if model.load_profile.target_request_rate and len(model.scenarios) == 1
        else None,
        "target_request_rate": model.load_profile.target_request_rate,
        "steady_request_tolerance": steady_request_tolerance(model) if model.load_profile.request_hold else None,
        "journey_rate_targets": {
            scenario_key(sc, i): sc.target_request_rate
            for i, sc in enumerate(model.scenarios)
            if sc.target_request_rate and model.load_profile.request_hold
        },
        "executor": model.load_profile.executor,
        "planned_iterations": model.load_profile.planned_iterations,
        "generated": generated,
        **({"planned_stages": planned_stages(model)} if generated else {}),
    }
    saved = ScriptSnapshotRow(
        script_id=script.id,
        load_model_json=model_json,
        data_filename=filename,
        data_content=content,
        metadata_json=json.dumps(metadata),
    )
    session.add(saved)
    return saved


def planned_peak_users(metadata: dict) -> int | None:
    """The most users the run plans at once: API users plus browser users, as k6 counts them."""
    peak = metadata.get("peak_users")
    return peak + (metadata.get("browser_users") or 0) if isinstance(peak, int) else peak
