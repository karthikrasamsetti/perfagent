"""A script change for a failed Verify or smoke run, when the script is not generated from the plan.

Edited and imported scripts cannot be fixed by changing the plan, so the AI proposes exact text
edits to the script instead: each one names text that must appear exactly once and what to put
in its place. Code applies them, refuses anything that does not match, and says when the result
makes the test less strict (fewer checks or requests, changed thresholds, TLS checks off). The
change is only previewed here; saving it is a normal script edit, made by the tester.
"""

from __future__ import annotations

import json
import re

from pydantic import BaseModel, Field

SCRIPT_LIMIT = 60_000
MAX_EDITS = 8

SYSTEM_PROMPT = """You fix one k6 load-test script after a check run failed.

You get the script, the diagnosis of why it failed and what to change, and the failed requests.
Answer with the smallest exact text edits that make the change:
- "old_text" must be copied exactly from the script (spaces and quotes included) and must appear
  only once in it. Include a few surrounding characters when needed to make it unique.
- "new_text" replaces it. Keep the script's style.
- Never remove a request or a check, never accept an error status, never loosen thresholds and
  never turn off TLS checks to make the run pass.
- Values that look like ‹hidden›, [REDACTED…] or <…> are placeholders for secrets: do not copy
  them into new text and do not edit the text around them.
- "summary" says in one sentence what the edits do.
If the change cannot be made safely as text edits, return no edits and say why in "summary".
"""


class AiScriptEdit(BaseModel):
    old_text: str = Field(min_length=1, max_length=4000)
    new_text: str = Field(max_length=4000)


class AiScriptFix(BaseModel):
    edits: list[AiScriptEdit] = Field(default_factory=list, max_length=MAX_EDITS)
    summary: str = Field(default="", max_length=400)


class ScriptFixError(ValueError):
    """The AI's edits could not be applied; the message is shown to the tester."""


def apply_edits(script: str, edits: list[AiScriptEdit]) -> str:
    """Apply each edit in order. Each ``old_text`` must occur exactly once at that point."""
    result = script
    for number, edit in enumerate(edits, 1):
        count = result.count(edit.old_text)
        if count != 1:
            where = "is not in the script" if count == 0 else f"appears {count} times"
            raise ScriptFixError(f"Change {number} could not be applied: the text it replaces {where}.")
        result = result.replace(edit.old_text, edit.new_text, 1)
    return result


_REQUEST = re.compile(r"\bhttp\.(get|post|put|patch|del|head|options|request|batch|asyncRequest)\s*\(")
_CHECK = re.compile(r"\bcheck\s*\(")
_THRESHOLDS = re.compile(r"thresholds\s*:\s*\{(?:[^{}]|\{[^{}]*\})*\}", re.S)
_INSECURE = re.compile(r"insecureSkipTLSVerify\s*:\s*true")
_EXPECT = re.compile(r"=>\s*[\w.]+\.status\s*===?\s*(\d{3})")


def script_weakening(before: str, after: str) -> list[str]:
    """How an edited script is less strict than before. Empty when it is not."""
    reasons = []
    if len(_REQUEST.findall(after)) < len(_REQUEST.findall(before)):
        reasons.append("It removes a request.")
    if len(_CHECK.findall(after)) < len(_CHECK.findall(before)):
        reasons.append("It removes a check.")
    if _THRESHOLDS.findall(after) != _THRESHOLDS.findall(before):
        reasons.append("It changes the pass thresholds.")
    if len(_INSECURE.findall(after)) > len(_INSECURE.findall(before)):
        reasons.append("It turns off certificate checks.")
    error_status = {s for s in _EXPECT.findall(after) if s[0] in "45"} - set(_EXPECT.findall(before))
    if error_status:
        reasons.append("It accepts an error status (" + ", ".join(sorted(error_status)) + ").")
    return reasons


def build_prompt(script: str, diagnosis: dict, failed_rows: list[dict]) -> str:
    wanted = {key: diagnosis.get(key, "") for key in ("cause", "evidence", "fix_title", "instruction")}
    return (
        "Diagnosis and the change to make:\n"
        + json.dumps(wanted, ensure_ascii=False)
        + "\n\nFailed requests:\n"
        + json.dumps(failed_rows, ensure_ascii=False, indent=1)[:12_000]
        + "\n\nScript:\n"
        + script
    )


def propose_script_fix(script: str, diagnosis: dict, failed_rows: list[dict], provider) -> dict:
    """The AI's edits applied to ``script``: ``{content, summary, edits}``. Raises ScriptFixError."""
    from perfagent import tracing

    if len(script) > SCRIPT_LIMIT:
        raise ScriptFixError("This script is too long for the AI to change. Make the change in the script.")
    tracing.set_step("verify_script_fix")
    try:
        fix = provider.structured(
            response_model=AiScriptFix, system=SYSTEM_PROMPT, user=build_prompt(script, diagnosis, failed_rows)
        )
    finally:
        tracing.set_step("")
    if not fix.edits:
        raise ScriptFixError(fix.summary or "The AI could not make this change as a script edit.")
    content = apply_edits(script, fix.edits)
    from perfagent.contracts.secret_refs import INVENTED_MESSAGE, mentioned_names

    if mentioned_names(content) - mentioned_names(script):
        raise ScriptFixError(INVENTED_MESSAGE)
    if content == script:
        raise ScriptFixError("The AI's edits left the script as it is. Make the change in the script.")
    return {"content": content, "summary": fix.summary, "edits": len(fix.edits)}


__all__ = [
    "MAX_EDITS",
    "SCRIPT_LIMIT",
    "AiScriptEdit",
    "AiScriptFix",
    "ScriptFixError",
    "apply_edits",
    "build_prompt",
    "propose_script_fix",
    "script_weakening",
]
