"""AI assistance for plans and scripts — every result is a proposal the user reviews.

  POST /api/plan-diff                       -> readable changes between two plans (no AI)
  POST /api/plan/{plan_id}/refine           -> AI proposes a changed plan; nothing is saved
  POST /api/scripts/explain                 -> what a k6 script does (static; AI summary optional)
  POST /api/scripts/extract-plan            -> a draft plan from a k6 script (no AI)
  POST /api/scripts/{script_id}/extract-plan -> the same for an uploaded script; nothing is saved
  POST /api/validation/explain              -> plain explanations and fixes for validation errors

A proposal is accepted by saving it through the normal path: the edited plan is sent to
``POST /api/plan/{plan_id}/generate`` (the approval step), exactly like a manual edit.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ValidationError

from perfagent import audit, tracing
from perfagent.api import access
from perfagent.api.docs import doc
from perfagent.contracts.load_model import LoadModel
from perfagent.contracts.secret_refs import InventedSecret, hide_model_client_secret
from perfagent.db import PlanRow, ScriptRow, get_session
from perfagent.guardrails import safe_error
from perfagent.importers.k6_script import (
    MAX_SCRIPT_CHARS,
    K6ParseError,
    explain_script,
    extract_plan_report,
    fidelity_summary,
)
from perfagent.logging_config import get_logger
from perfagent.plan_summary import guardrail_summary, summarize_redactions, usage_summary
from perfagent.planner.diff import change_counts, diff_dicts
from perfagent.planner.refine import RefineRejected, check_instruction, load_change, refine_plan
from perfagent.planner.review import blocking, review_plan
from perfagent.planner.validation_help import (
    VALIDATION_SYSTEM_PROMPT,
    AiValidationHelp,
    build_validation_prompt,
    explain_error,
)
from perfagent.providers import build_provider

router = APIRouter()
_log = get_logger("perfagent.assist")

NO_AI = (
    "AI is not set up for this workspace, so PerfAgent can't change the plan for you. "
    "Edit the plan in Review, or add an AI provider key and try again."
)


def _optional_provider():
    """The guarded provider, or None when no AI is configured or the workspace is managed."""
    if access.managed_execution_blocked():
        return None
    try:
        return build_provider()
    except ValueError:
        return None


def _findings(model: LoadModel) -> tuple[list[dict], int]:
    findings = review_plan(model)
    return [finding.to_dict() for finding in findings], len(blocking(findings))


# ------------------------------------------------------------------------------- plan diff (B2)


class PlanDiffBody(BaseModel):
    before: LoadModel
    after: LoadModel


@router.post("/api/plan-diff", **doc("POST", "/api/plan-diff"))
def plan_diff(body: PlanDiffBody) -> dict:
    """Readable, deterministic list of what changed between two plans."""
    changes = diff_dicts(body.before, body.after)
    return {"changes": changes, "counts": change_counts(changes)}


# ------------------------------------------------------------------------------- refine (B3)


class RefineBody(BaseModel):
    instruction: str = Field(..., max_length=2000)
    load_model: LoadModel | None = None


def _is_upload_placeholder(row: PlanRow, model: LoadModel) -> bool:
    return (row.goal or "").startswith("Uploaded script") and model.scenarios[0].name == "uploaded"


@router.post("/api/plan/{plan_id}/refine", **doc("POST", "/api/plan/{plan_id}/refine"))
def refine(plan_id: str, body: RefineBody) -> dict:
    """Ask the AI to change the plan. Returns a proposal and its changes; saves nothing."""
    with get_session() as s:
        row = s.get(PlanRow, plan_id)
        if row is None:
            raise HTTPException(404, "Plan not found.")
        # The saved plan goes out with the kept marker, never a plain client secret (B-4).
        base = body.load_model or hide_model_client_secret(LoadModel.model_validate_json(row.load_model_json))
        if _is_upload_placeholder(row, base):
            raise HTTPException(
                400,
                "This test is an uploaded script without a plan. Turn the script into a "
                "plan first, then ask the AI to change it.",
            )
    instruction = body.instruction.strip()
    if not instruction:
        raise HTTPException(400, "Describe the change you want, for example “add a check that the order id exists”.")
    return propose_change(plan_id, base, instruction)


def propose_change(plan_id: str, base: LoadModel, instruction: str, provider=None) -> dict:
    """A plan change made from a plain instruction: by code for a plain load change, else by the
    AI. Returns the proposal and its changes; saves nothing. Raises HTTPException on refusal."""
    try:
        check_instruction(instruction, base)
        quick = load_change(base, instruction)
    except RefineRejected as exc:
        raise HTTPException(400, str(exc)) from exc
    if quick is not None:
        # A plain load change is made by code: no AI call, nothing to guess.
        proposed, explanation = quick
        changes = diff_dicts(base, proposed)
        findings, errors = _findings(proposed)
        audit.record(
            "plan.refine_proposed",
            entity="plan",
            entity_id=plan_id,
            target=base.target_base_url,
            summary=f"Load change proposed ({len(changes)} change(s)), no AI used",
        )
        return {
            "plan_id": plan_id,
            "instruction": instruction,
            "proposed": proposed.model_dump(mode="json"),
            "changes": changes,
            "counts": change_counts(changes),
            "unchanged": not changes,
            "findings": findings,
            "errors": errors,
            "explanation": explanation,
            "notes": [],
            "provider": "",
            "guardrail": summarize_redactions({}),
            "usage": {},
        }
    provider = provider or _optional_provider()
    if provider is None:
        raise HTTPException(503, NO_AI)

    tracing.set_step("refine")
    try:
        proposed, explanation, notes = refine_plan(base, instruction, provider)
        proposed = LoadModel.model_validate(proposed.model_dump())
    except RefineRejected as exc:
        raise HTTPException(400, str(exc)) from exc
    except InventedSecret as exc:
        raise HTTPException(422, str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(502, "The AI's proposal was not a valid plan. Try rephrasing the instruction.") from exc
    except Exception as exc:  # noqa: BLE001 - provider/network failures become a plain message
        _log.warning("refine.failed", plan_id=plan_id, error=safe_error(exc))
        raise HTTPException(502, "The AI could not propose a change right now. Try again in a moment.") from exc

    changes = diff_dicts(base, proposed)
    findings, errors = _findings(proposed)
    usage = usage_summary(provider)
    audit.record(
        "plan.refine_proposed",
        entity="plan",
        entity_id=plan_id,
        target=base.target_base_url,
        summary=f"AI proposed {len(changes)} change(s)",
        tokens=usage.get("total_tokens", 0),
        cost_usd=usage.get("cost_usd", 0.0),
    )
    return {
        "plan_id": plan_id,
        "instruction": instruction,
        "proposed": proposed.model_dump(mode="json"),
        "changes": changes,
        "counts": change_counts(changes),
        "unchanged": not changes,
        "findings": findings,
        "errors": errors,
        "explanation": explanation or ("No changes were needed." if not changes else ""),
        "notes": notes,
        "provider": getattr(provider, "name", ""),
        "guardrail": guardrail_summary(provider),
        "usage": usage,
    }


# ------------------------------------------------------------------------- improvements (batch 7)


class ImprovementsBody(BaseModel):
    load_model: LoadModel | None = None


def _plan_for_review(plan_id: str, body: ImprovementsBody) -> LoadModel:
    with get_session() as s:
        row = s.get(PlanRow, plan_id)
        if row is None:
            raise HTTPException(404, "Plan not found.")
        # The saved plan goes out with the kept marker, never a plain client secret (B-4).
        base = body.load_model or hide_model_client_secret(LoadModel.model_validate_json(row.load_model_json))
        if _is_upload_placeholder(row, base):
            raise HTTPException(
                400, "This test is an uploaded script without a plan. Turn the script into a plan first."
            )
    return base


@router.post("/api/plans/{plan_id}/improvements", **doc("POST", "/api/plans/{plan_id}/improvements"))
def plan_improvements(plan_id: str, body: ImprovementsBody) -> dict:
    """Improvements found by fixed rules, each with the plan it would produce. Saves nothing."""
    from perfagent.planner.improve import rule_suggestions

    base = _plan_for_review(plan_id, body)
    return {"plan_id": plan_id, "suggestions": rule_suggestions(base)}


@router.post("/api/plans/{plan_id}/improvements/ai", **doc("POST", "/api/plans/{plan_id}/improvements/ai"))
def plan_improvements_ai(plan_id: str, body: ImprovementsBody) -> dict:
    """Further improvements suggested by the AI, as instructions to preview. Saves nothing."""
    from perfagent.planner.improve import ai_suggestions, rule_suggestions

    base = _plan_for_review(plan_id, body)
    provider = _optional_provider()
    if provider is None:
        raise HTTPException(503, NO_AI)
    rules = rule_suggestions(base)
    try:
        suggestions = ai_suggestions(base, provider, rules)
    except InventedSecret as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - provider/network failures become a plain message
        _log.warning("improvements.failed", plan_id=plan_id, error=safe_error(exc))
        raise HTTPException(502, "The AI could not review the plan right now. Try again in a moment.") from exc
    finally:
        tracing.set_step("")
    usage = usage_summary(provider)
    audit.record(
        "plan.improvements_suggested",
        entity="plan",
        entity_id=plan_id,
        target=base.target_base_url,
        summary=f"AI suggested {len(suggestions)} improvement(s)",
        tokens=usage.get("total_tokens", 0),
        cost_usd=usage.get("cost_usd", 0.0),
    )
    return {
        "plan_id": plan_id,
        "suggestions": suggestions,
        "guardrail": guardrail_summary(provider),
        "usage": usage,
    }


# ------------------------------------------------------------------------------- scripts (D2)


class ExplainScriptBody(BaseModel):
    script: str = Field(..., max_length=MAX_SCRIPT_CHARS)
    kind: str = "k6"


class ScriptNarrative(BaseModel):
    summary: str = Field(..., description="Three to five plain sentences for someone new to k6.")
    risks: list[str] = Field(default_factory=list, description="Up to four things to check before running it.")


SCRIPT_SYSTEM_PROMPT = """\
You explain an existing k6 load-test script to someone who has never written k6. \
You are given facts PerfAgent already extracted from the script, and the script itself. \
In three to five plain sentences, say what the test does: which requests it sends, in \
what order, how many users and for how long, and what makes it pass or fail. Then list \
up to four things to check before running it (for example hard-coded credentials, no \
checks on responses, no pauses, a host that may be production). Use the extracted facts \
for every number. Do not invent hosts or values; <..._REDACTED> values are hidden on purpose.
"""


def _require_k6(kind: str) -> None:
    if (kind or "k6").lower() != "k6":
        raise HTTPException(400, "Only k6 scripts can be read for now.")


@router.post("/api/scripts/explain", **doc("POST", "/api/scripts/explain"))
def explain(body: ExplainScriptBody) -> dict:
    """What a k6 script does, read statically; an AI summary is added when AI is set up."""
    _require_k6(body.kind)
    if not body.script.strip():
        raise HTTPException(400, "Paste a k6 script first.")
    try:
        result = explain_script(body.script)
    except K6ParseError as exc:
        raise HTTPException(400, str(exc)) from exc
    result.update(ai_summary=None, ai_notes=[], provider="rules", guardrail=None, usage={})
    provider = _optional_provider()
    if provider is None:
        return result
    facts = json.dumps(
        {key: result[key] for key in ("summary", "target", "requests", "load", "thresholds", "notes")}, indent=1
    )
    tracing.set_step("explain_script")
    try:
        narrative: ScriptNarrative = provider.structured(
            response_model=ScriptNarrative,
            system=SCRIPT_SYSTEM_PROMPT,
            user="Extracted facts:\n" + facts[:8000] + "\n\nScript:\n" + body.script[:12000],
        )
    except Exception as exc:  # noqa: BLE001 - the static explanation still stands
        _log.warning("explain_script.ai_failed", error=safe_error(exc))
        result["notes"].append(
            "The AI summary is unavailable right now; the explanation above comes from the script itself."
        )
        return result
    result.update(
        ai_summary=narrative.summary.strip() or None,
        ai_notes=narrative.risks[:4],
        provider=getattr(provider, "name", ""),
        guardrail=guardrail_summary(provider),
        usage=usage_summary(provider),
    )
    return result


class ExtractPlanBody(BaseModel):
    script: str = Field(..., max_length=MAX_SCRIPT_CHARS)
    target_base_url: str = ""
    test_name: str = Field(default="", max_length=120)
    kind: str = "k6"


def _extract(script: str, *, target: str = "", fallback_target: str = "", test_name: str = "") -> dict:
    if target and not target.startswith(("http://", "https://")):
        raise HTTPException(400, "The target must start with http:// or https://.")
    try:
        model, warnings, fidelity = extract_plan_report(
            script, target_base_url=target, test_name=test_name, fallback_target=fallback_target
        )
    except K6ParseError as exc:
        raise HTTPException(422, str(exc)) from exc
    findings, errors = _findings(model)
    return {
        "load_model": model.model_dump(mode="json"),
        "findings": findings,
        "errors": errors,
        "warnings": warnings,
        "fidelity": fidelity,
        "fidelity_summary": fidelity_summary(fidelity),
    }


@router.post("/api/scripts/extract-plan", **doc("POST", "/api/scripts/extract-plan"))
def extract(body: ExtractPlanBody) -> dict:
    """A draft plan from a pasted k6 script. Deterministic; nothing is saved."""
    _require_k6(body.kind)
    if not body.script.strip():
        raise HTTPException(400, "Paste a k6 script first.")
    return _extract(body.script, target=body.target_base_url.strip(), test_name=body.test_name)


@router.post("/api/scripts/{script_id}/extract-plan", **doc("POST", "/api/scripts/{script_id}/extract-plan"))
def extract_saved(script_id: str) -> dict:
    """Turn an uploaded k6 script's test into an editable plan proposal; nothing is saved."""
    with get_session() as s:
        script = s.get(ScriptRow, script_id)
        if script is None:
            raise HTTPException(404, "Script not found.")
        if script.tool != "k6":
            raise HTTPException(400, "Only k6 scripts can be turned into a plan for now.")
        plan = s.get(PlanRow, script.plan_id)
        if plan is None:
            raise HTTPException(404, "The script's test is missing.")
        stored = LoadModel.model_validate_json(plan.load_model_json)
        content, plan_id, fallback = script.content, plan.id, plan.target_base_url
    result = _extract(content, fallback_target=fallback, test_name=stored.test_name)
    result["load_model"]["script_filename"] = ""
    return {
        "plan_id": plan_id,
        "script_id": script_id,
        **result,
        "changes": diff_dicts(stored, LoadModel.model_validate(result["load_model"])),
        "accept": {
            "method": "POST",
            "path": f"/api/plan/{plan_id}/generate",
            "note": "Approve the reviewed plan to save it and generate a PerfAgent k6 script for this "
            "test. The uploaded script is kept as an earlier version.",
        },
    }


# ------------------------------------------------------------------------------- validation (D2)


class ValidationExplainBody(BaseModel):
    errors: list[str | dict] = Field(..., min_length=1, max_length=50)
    load_model: dict | None = None


@router.post("/api/validation/explain", **doc("POST", "/api/validation/explain"))
def explain_validation(body: ValidationExplainBody) -> dict:
    """Plain explanations and a suggested fix for each validation error."""
    items = [explain_error(error, body.load_model) for error in body.errors]
    unknown = [(index + 1, item) for index, item in enumerate(items) if item["source"] == "unknown"]
    if not unknown:
        return {"items": items, "ai_used": False}
    provider = _optional_provider()
    if provider is None:
        return {"items": items, "ai_used": False}
    tracing.set_step("explain_validation")
    try:
        result: AiValidationHelp = provider.structured(
            response_model=AiValidationHelp,
            system=VALIDATION_SYSTEM_PROMPT,
            user=build_validation_prompt(unknown, body.load_model),
        )
    except Exception as exc:  # noqa: BLE001 - rule-based items still stand
        _log.warning("explain_validation.ai_failed", error=safe_error(exc))
        return {"items": items, "ai_used": False}
    wanted = {index for index, _ in unknown}
    used = False
    for help_ in result.items:
        if help_.index in wanted and help_.explanation.strip():
            item = items[help_.index - 1]
            item.update(
                explanation=help_.explanation.strip(), suggested_fix=help_.suggested_fix.strip() or None, source="ai"
            )
            used = True
    return {
        "items": items,
        "ai_used": used,
        "guardrail": guardrail_summary(provider),
        "usage": usage_summary(provider),
    }


# ------------------------------------------------------------------ Verify diagnosis


class DiagnoseBody(BaseModel):
    # One journey exactly as /api/preflight returned it (with the masked replies).
    journey: dict


_TOO_LARGE = "This journey result is too large to diagnose."


def _script_change(script: str, diagnosis: dict, journey: dict, provider) -> tuple[dict | None, list[str], str]:
    """For an edited or imported script: the AI's exact script edits, previewed, never saved."""
    from perfagent.planner.script_fix import ScriptFixError, propose_script_fix, script_weakening
    from perfagent.planner.verify_diagnosis import failed_rows

    try:
        change = propose_script_fix(script, diagnosis, failed_rows(journey), provider)
    except ScriptFixError as exc:
        return None, [], str(exc)
    except Exception as exc:  # noqa: BLE001 - provider/network failures become a plain message
        _log.warning("verify_script_fix.failed", error=safe_error(exc))
        return None, [], "The AI could not write the script change right now. Make the change in the script."
    return change, script_weakening(script, change["content"]), ""


def _diagnose(script_id: str, journey: dict, *, source: str) -> dict:
    """Why a journey failed and the change that fixes it: a plan change for generated scripts,
    exact script edits for edited or imported ones. Saves nothing."""
    from perfagent.db.models import ScriptSnapshotRow
    from perfagent.planner.verify_diagnosis import blocked_message, diagnose, sourced_instruction, unsourced, weakening

    if len(json.dumps(journey, default=str)) > 200_000:
        raise HTTPException(413, _TOO_LARGE)
    if blocked := blocked_message(journey):
        raise HTTPException(409, blocked)
    with get_session() as s:
        saved = s.get(ScriptSnapshotRow, script_id)
        script = s.get(ScriptRow, script_id)
        if saved is None or script is None:
            raise HTTPException(404, "This script was not found. Verify the current version again.")
        model = LoadModel.model_validate_json(saved.load_model_json)
        metadata = json.loads(saved.metadata_json or "{}")
        plan_id, content, tool = script.plan_id, script.content, script.tool
    from_plan = (
        bool(metadata.get("generated", True))
        and not metadata.get("script_edited")
        and (model.scenarios[0].name != "uploaded")
    )
    provider = _optional_provider()
    if provider is None:
        raise HTTPException(503, "AI is not set up for this workspace. The fixed-rule hints above still apply.")
    try:
        result = diagnose(model, journey, provider)
    except Exception as exc:  # noqa: BLE001 - provider/network failures become a plain message
        _log.warning("verify_diagnosis.failed", script_id=script_id, error=safe_error(exc))
        raise HTTPException(502, "The AI could not diagnose this failure right now. Try again in a moment.") from exc

    proposal, script_proposal, weakens, note = None, None, [], ""
    if result.kind == "test" and result.instruction:
        if not from_plan:
            if tool != "k6":
                note = "PerfAgent changes only k6 scripts. Make the change in the script."
            else:
                script_proposal, weakens, note = _script_change(content, result.model_dump(), journey, provider)
        else:
            try:
                proposal = propose_change(plan_id, model, result.instruction, provider)
                # A fix that uses a value nothing provides (${product_id} with no earlier step
                # saving it) would be blocked in Review: ask once for the step that gets it.
                missing = unsourced(proposal["findings"], _findings(model)[0]) if proposal["errors"] else []
                if missing:
                    instruction = sourced_instruction(model, journey, result, missing, provider)
                    retry = propose_change(plan_id, model, instruction, provider)
                    if retry["errors"] < proposal["errors"]:
                        proposal, result.instruction = retry, instruction
            except HTTPException as exc:
                note = f"PerfAgent could not turn this into a plan change: {exc.detail}"
            if proposal is not None:
                weakens = weakening(model, LoadModel.model_validate(proposal["proposed"]))
                if proposal["unchanged"]:
                    note, proposal = "The AI's change left the plan as it is. Make the change in Review.", None
    usage = usage_summary(provider)
    changed = " with a plan change" if proposal else " with a script change" if script_proposal else ""
    audit.record(
        "script.verify_diagnosed",
        entity="script",
        entity_id=script_id,
        target=model.target_base_url,
        summary=f"{source} failure diagnosed as {result.kind}{changed}",
        tokens=usage.get("total_tokens", 0),
        cost_usd=usage.get("cost_usd", 0.0),
    )
    return {
        "script_id": script_id,
        "plan_id": plan_id,
        "diagnosis": result.model_dump(),
        "from_plan": from_plan,
        "proposal": proposal,
        "script_proposal": script_proposal,
        "weakens": weakens,
        "note": note,
        "guardrail": guardrail_summary(provider),
        "usage": usage,
    }


@router.post("/api/scripts/{script_id}/diagnose", **doc("POST", "/api/scripts/{script_id}/diagnose"))
def diagnose_verify_failure(script_id: str, body: DiagnoseBody) -> dict:
    """Why a Verify journey failed, and the change that fixes it when the test itself is wrong:
    a plan change for generated scripts, script edits for edited or imported ones. Saves nothing:
    a plan change is applied by approving it, a script change by saving it as a new version."""
    return _diagnose(script_id, body.journey, source="Verify")


class DiagnoseRunBody(BaseModel):
    result_id: str = Field(min_length=1, max_length=64)


@router.post("/api/scripts/{script_id}/diagnose-run", **doc("POST", "/api/scripts/{script_id}/diagnose-run"))
def diagnose_smoke_failure(script_id: str, body: DiagnoseRunBody) -> dict:
    """Why a smoke run of this test did not pass, from its saved report (counts, status codes and
    failed pass rules; runs keep no replies), with the same fixes as a Verify failure."""
    from perfagent.api.app import get_saved_report
    from perfagent.planner.verify_diagnosis import journey_from_run

    report = get_saved_report(body.result_id)
    with get_session() as s:
        script = s.get(ScriptRow, script_id)
        if script is None:
            raise HTTPException(404, "This script was not found. Verify the current version again.")
        plan_id = script.plan_id
    if report.get("plan_id") != plan_id:
        raise HTTPException(409, "This run is from a different test. Open its test and ask again.")
    journey = journey_from_run(report)
    if journey["ok"]:
        raise HTTPException(409, "This run passed. There is nothing to diagnose.")
    result = _diagnose(script_id, journey, source="Smoke run")
    return {**result, "result_id": body.result_id}
