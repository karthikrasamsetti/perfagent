"""Guardrails — a protective layer around every LLM call.

Wrap any LLMProvider with GuardedProvider. It redacts sensitive data from the
system+user prompts BEFORE they reach the wrapped provider, and scrubs the response
AFTER. Because the whole app calls the LLM through the provider interface, wrapping
once protects every touchpoint (planning and reporting).

    provider = GuardedProvider(build_provider())

GUARDRAIL DEBUG MODE (for verifying redaction before testing real endpoints):
  Set the env var GUARDRAIL_DEBUG=1 to log, for each AI call, how many values of each
  kind were redacted, the prompt size and a short fingerprint of what was sent, plus
  whether the output scrub changed anything. Prompt text is never logged. To inspect
  what redaction does to some text, call perfagent.guardrails.redact() directly.
"""

from __future__ import annotations

import hashlib
import time
from typing import TypeVar

from pydantic import BaseModel

from perfagent import ai_prices, tracing
from perfagent.guardrails.output import scrub_output_model
from perfagent.guardrails.redaction import redact, restore
from perfagent.logging_config import get_logger
from perfagent.usage import Usage, extract_usage

T = TypeVar("T", bound=BaseModel)

_log = get_logger("perfagent.guardrails")


def _debug_on() -> bool:
    try:
        from perfagent.config import get_settings

        return bool(get_settings().guardrail_debug)
    except Exception:  # noqa: BLE001
        return False


class GuardedProvider:
    """Decorates an LLMProvider with input redaction and output scrubbing."""

    def __init__(self, inner, restore_identifiers: bool = True) -> None:
        self._inner = inner
        self._restore = restore_identifiers
        self.name = f"guarded:{getattr(inner, 'name', 'llm')}"
        self.last_redaction_counts: dict[str, int] = {}
        self.last_usage: Usage = Usage()

    def structured(self, *, response_model: type[T], system: str, user: str) -> T:
        # 1. Redact the USER prompt only — that's where user-supplied data (and any
        #    secrets) live. The SYSTEM prompt is our own fixed instructions with no
        #    user data, so redacting it is pointless and would garble the instructions
        #    (e.g. the word "extract" being mistaken for a field). Leave it intact.
        usr_r = redact(user)
        mapping = dict(usr_r.mapping)
        self.last_redaction_counts = dict(usr_r.counts)

        debug = _debug_on()
        if debug:
            # Counts, size and a fingerprint only: even redacted prompts hold user data
            # that does not belong in a log file.
            _log.info(
                "guardrail.debug.sent_to_llm",
                redaction_counts=self.last_redaction_counts,
                user_chars=len(usr_r.text),
                user_sha256=hashlib.sha256(usr_r.text.encode("utf-8")).hexdigest()[:16],
            )

        # The monthly AI budget, when one is set, is checked before anything is sent.
        _check_budget()

        # 2. call the wrapped provider: system prompt as-is, user prompt redacted
        #    (timed + traced for the Traces view)
        _t0 = time.perf_counter()
        _status = "ok"
        try:
            result: T = self._inner.structured(
                response_model=response_model,
                system=system,
                user=usr_r.text,
            )
        except Exception as e:  # noqa: BLE001
            _latency = int((time.perf_counter() - _t0) * 1000)
            tracing.record(
                step=tracing.current_step(),
                provider=getattr(self._inner, "provider", "") or getattr(self._inner, "name", ""),
                model=getattr(self._inner, "model", ""),
                prompt_tokens=0,
                completion_tokens=0,
                latency_ms=_latency,
                status="error",
                redactions=sum(self.last_redaction_counts.values()),
                error=safe_error(e),
            )
            raise
        _latency = int((time.perf_counter() - _t0) * 1000)

        # capture token usage from the wrapped provider (best-effort)
        inner_usage = getattr(self._inner, "last_usage", None)
        if isinstance(inner_usage, Usage) and inner_usage.total_tokens:
            self.last_usage = inner_usage
        else:
            self.last_usage = extract_usage(result, getattr(self._inner, "model", ""))

        provider = self.last_usage.provider or getattr(self._inner, "provider", "")
        model = self.last_usage.model or getattr(self._inner, "model", "")
        tracing.record(
            step=tracing.current_step(),
            provider=provider,
            model=model,
            prompt_tokens=self.last_usage.prompt_tokens,
            completion_tokens=self.last_usage.completion_tokens,
            cost_usd=ai_prices.cost_usd(
                self.last_usage.prompt_tokens, self.last_usage.completion_tokens, model, provider
            ),
            latency_ms=_latency,
            status=_status,
            redactions=sum(self.last_redaction_counts.values()),
        )

        # 3. restore reversible identifiers (hosts, IPs) so text reads naturally.
        #    Done before the scrub, and the scrub removes secrets only, so a
        #    placeholder can only ever map back to what the user actually sent.
        if self._restore and mapping:
            result = _restore_model(result, mapping)

        # 4. scrub the output for any leaked secret-looking content
        result, scrubbed = scrub_output_model(result)
        if debug:
            _log.info("guardrail.debug.output_scrubbed", output_modified=scrubbed)
        return result


def _check_budget() -> None:
    from perfagent.ai_budget import AIBudgetReached, check_budget

    try:
        check_budget()
    except AIBudgetReached:
        raise
    except Exception as exc:  # noqa: BLE001 - a failed lookup must not block AI use
        _log.warning("ai_budget.check_failed", error=type(exc).__name__)


def safe_error(exc: BaseException) -> str:
    """A short description of an AI call failure that is safe to log or store.

    The AI libraries put the failed completions (which can echo the prompt) in their
    error text, so only the error type and the retry count are kept.
    """
    name = type(exc).__name__
    attempts = getattr(exc, "n_attempts", None)
    return f"{name} after {attempts} attempts" if attempts else name


def _merge_counts(a: dict[str, int], b: dict[str, int]) -> dict[str, int]:
    out = dict(a)
    for k, v in b.items():
        out[k] = out.get(k, 0) + v
    return out


def _restore_model(obj: T, mapping: dict[str, str]) -> T:
    data = obj.model_dump()

    def _walk(v):
        if isinstance(v, str):
            return restore(v, mapping)
        if isinstance(v, dict):
            return {k: _walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [_walk(x) for x in v]
        return v

    return obj.__class__.model_validate(_walk(data))


__all__ = ["GuardedProvider", "redact", "restore", "safe_error"]
