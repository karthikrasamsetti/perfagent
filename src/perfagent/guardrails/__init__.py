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

from pydantic import BaseModel, ValidationError

from perfagent import tracing
from perfagent.guardrails import cache as reply_cache
from perfagent.guardrails.injection import (
    DATA_NOTICE,
    find_injections,
    hosts_in,
    quote_injections,
    remove_unverified_links,
)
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


class AIGuardrailError(RuntimeError):
    """An AI call refused by a guardrail: too large, or a reply that broke the host rule."""


def _limits() -> tuple[int, int]:
    try:
        from perfagent.config import get_settings

        settings = get_settings()
        return int(settings.perfagent_ai_max_input_chars), int(settings.perfagent_ai_max_output_chars)
    except Exception:  # noqa: BLE001
        return 400_000, 200_000


class GuardedProvider:
    """Decorates an LLMProvider with input redaction and output scrubbing."""

    def __init__(self, inner, restore_identifiers: bool = True) -> None:
        self._inner = inner
        self._restore = restore_identifiers
        self.name = f"guarded:{getattr(inner, 'name', 'llm')}"
        self.last_redaction_counts: dict[str, int] = {}
        self.last_usage: Usage = Usage()
        # What the guardrails did on the last call, and on every call through this
        # provider (one request): injections flagged, hosts removed, calls refused.
        self.last_guard: dict = {}
        self.flagged: list[dict] = []
        self.blocked_hosts: list[str] = []

    def guard_report(self) -> dict:
        return {"flagged": list(self.flagged), "blocked_hosts": sorted(set(self.blocked_hosts))}

    def structured(self, *, response_model: type[T], system: str, user: str) -> T:
        # 1. Redact the USER prompt only — that's where user-supplied data (and any
        #    secrets) live. The SYSTEM prompt is our own fixed instructions with no
        #    user data, so redacting it is pointless and would garble the instructions
        #    (e.g. the word "extract" being mistaken for a field). Leave it intact.
        usr_r = redact(user)
        mapping = dict(usr_r.mapping)
        self.last_redaction_counts = dict(usr_r.counts)

        # 2. Text in the data that tries to instruct the AI is quoted and reported, and
        #    every call is told that the data's instructions are data. The snippets are
        #    taken from the redacted text, so they hold no secret.
        findings = find_injections(usr_r.text)
        sent_user = quote_injections(usr_r.text, findings) if findings else usr_r.text
        sent_system = system + DATA_NOTICE
        step = tracing.current_step()
        guard = {
            "hidden": dict(self.last_redaction_counts),
            "flagged": [{"kind": item["kind"], "snippet": item["snippet"]} for item in findings],
            "blocked_hosts": [],
            "refused": "",
        }
        self.last_guard = guard
        self.flagged.extend({**item, "step": step} for item in guard["flagged"])
        redactions = sum(self.last_redaction_counts.values())

        debug = _debug_on()
        if debug:
            # Counts, size and a fingerprint only: even redacted prompts hold user data
            # that does not belong in a log file.
            _log.info(
                "guardrail.debug.sent_to_llm",
                redaction_counts=self.last_redaction_counts,
                injections=len(findings),
                user_chars=len(sent_user),
                user_sha256=hashlib.sha256(sent_user.encode("utf-8")).hexdigest()[:16],
            )

        # 3. The size cap on what is sent.
        max_input, max_output = _limits()
        size = len(sent_system) + len(sent_user)
        if size > max_input:
            guard["refused"] = "input_too_large"
            self._refuse(step, redactions, guard)
            raise AIGuardrailError(
                f"This request to the AI is {size:,} characters; the limit is {max_input:,} "
                "(PERFAGENT_AI_MAX_INPUT_CHARS). Use a smaller file or fewer pages."
            )
        allowed = hosts_in(user) | hosts_in(system)

        # 4. a stored reply for the same redacted request, when this step may reuse one.
        #    It costs nothing, so it is served even when the AI budget is used up.
        _t0 = time.perf_counter()
        key = self._cache_key(step, response_model, sent_system, sent_user)
        hit = reply_cache.lookup(key, response_model) if key else None
        if hit is not None:
            result, row = hit
            self.last_usage = Usage(model=row.model, provider=row.provider)
            finished = self._finish(result, mapping, debug, allowed, guard, step, redactions)
            tracing.record(
                step=step,
                provider=row.provider,
                model=row.model,
                prompt_tokens=0,
                completion_tokens=0,
                cost_usd=0.0,
                saved_usd=row.cost_usd,
                latency_ms=int((time.perf_counter() - _t0) * 1000),
                status="cached",
                redactions=redactions,
                guard=guard,
            )
            return finished

        # The monthly AI budget, when one is set, is checked before anything is sent.
        _check_budget()

        # 5. call the wrapped provider: system prompt plus the data notice, user prompt
        #    redacted and quoted (timed + traced for the Traces view)
        _t0 = time.perf_counter()
        try:
            result: T = self._inner.structured(
                response_model=response_model,
                system=sent_system,
                user=sent_user,
            )
        except Exception as e:  # noqa: BLE001
            _latency = int((time.perf_counter() - _t0) * 1000)
            tracing.record(
                step=step,
                provider=getattr(self._inner, "provider", "") or getattr(self._inner, "name", ""),
                model=getattr(self._inner, "model", ""),
                prompt_tokens=0,
                completion_tokens=0,
                latency_ms=_latency,
                status="error",
                redactions=redactions,
                error=safe_error(e),
                guard=guard,
            )
            raise
        _latency = int((time.perf_counter() - _t0) * 1000)

        # capture token usage from the wrapped provider (best-effort)
        inner_usage = getattr(self._inner, "last_usage", None)
        if isinstance(inner_usage, Usage) and inner_usage.total_tokens:
            self.last_usage = inner_usage
        else:
            self.last_usage = extract_usage(result, getattr(self._inner, "model", ""))

        if not self.last_usage.provider:
            self.last_usage.provider = getattr(self._inner, "provider", "")
        if not self.last_usage.model:
            self.last_usage.model = getattr(self._inner, "model", "")
        usage = self.last_usage
        cost = usage.priced()
        trace = dict(
            step=step,
            provider=usage.provider,
            model=usage.model,
            prompt_tokens=usage.prompt_tokens + usage.cache_write_tokens + usage.cache_read_tokens,
            completion_tokens=usage.completion_tokens,
            cost_usd=cost,
            latency_ms=_latency,
            redactions=redactions,
        )

        # 6. The size cap on what came back. The call was paid for, so it is traced.
        reply_size = len(result.model_dump_json())
        if reply_size > max_output:
            guard["refused"] = "output_too_large"
            tracing.record(**trace, status="blocked", guard=guard)
            raise AIGuardrailError(
                f"The AI's reply was {reply_size:,} characters; the limit is {max_output:,} "
                "(PERFAGENT_AI_MAX_OUTPUT_CHARS), so it was not used."
            )
        finished = self._finish(result, mapping, debug, allowed, guard, step, redactions, trace=trace)
        tracing.record(**trace, status="ok", guard=guard)
        if key:
            reply_cache.store(key, result, step=step, provider=usage.provider, model=usage.model, cost_usd=cost)
        return finished

    def _refuse(self, step: str, redactions: int, guard: dict) -> None:
        tracing.record(
            step=step,
            provider=getattr(self._inner, "provider", "") or getattr(self._inner, "name", ""),
            model=getattr(self._inner, "model", ""),
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=0,
            status="blocked",
            redactions=redactions,
            guard=guard,
        )

    def _cache_key(self, step: str, response_model, system: str, user: str) -> str | None:
        try:
            if not reply_cache.enabled_for(step):
                return None
            from perfagent.tenancy import current_org_id

            identity = getattr(self._inner, "cache_identity", None)
            models = (
                identity()
                if callable(identity)
                else f"{getattr(self._inner, 'name', '')}:{getattr(self._inner, 'model', '')}"
            )
            return reply_cache.cache_key(
                org_id=current_org_id(), models=models, response_model=response_model, system=system, user=user
            )
        except Exception as exc:  # noqa: BLE001 - no cache rather than no answer
            _log.warning("ai_cache.key_failed", error=type(exc).__name__)
            return None

    def _finish(
        self,
        result: T,
        mapping: dict,
        debug: bool,
        allowed: set[str],
        guard: dict,
        step: str,
        redactions: int,
        trace: dict | None = None,
    ) -> T:
        # restore reversible identifiers (hosts, IPs) so text reads naturally.
        # Done before the scrub, and the scrub removes secrets only, so a
        # placeholder can only ever map back to what the user actually sent.
        if self._restore and mapping:
            result = _restore_model(result, mapping)

        # the host rule: a link to a host the user never sent is removed. Where a field
        # must be a real address (a token URL, say), the reply no longer validates and is
        # refused rather than used.
        try:
            result, removed = _remove_unverified_hosts(result, allowed)
        except _HostRuleBroken as exc:
            hosts = sorted(set(exc.hosts))
            guard["blocked_hosts"] = hosts
            guard["refused"] = "unverified_host"
            self.blocked_hosts.extend(hosts)
            if trace is not None:
                tracing.record(**trace, status="blocked", guard=guard)
            else:
                self._refuse(step, redactions, guard)
            raise AIGuardrailError(
                "The AI's reply pointed at a host you have not given it ("
                + ", ".join(hosts)
                + "), so it was not used. Try again, or name that host yourself if it is yours."
            ) from None
        if removed:
            guard["blocked_hosts"] = sorted(set(removed))
            self.blocked_hosts.extend(removed)

        # scrub the output for any leaked secret-looking content
        result, scrubbed = scrub_output_model(result)
        if debug:
            _log.info("guardrail.debug.output_scrubbed", output_modified=scrubbed, hosts_removed=len(removed))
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


def _remove_unverified_hosts(obj: T, allowed: set[str]) -> tuple[T, list[str]]:
    removed: list[str] = []

    def _walk(v):
        if isinstance(v, str):
            text, hosts = remove_unverified_links(v, allowed)
            removed.extend(hosts)
            return text
        if isinstance(v, dict):
            return {k: _walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [_walk(x) for x in v]
        return v

    data = _walk(obj.model_dump())
    if not removed:
        return obj, []
    try:
        return obj.__class__.model_validate(data), removed
    except ValidationError:
        raise _HostRuleBroken(removed) from None


class _HostRuleBroken(Exception):
    def __init__(self, hosts: list[str]) -> None:
        super().__init__("unverified host")
        self.hosts = hosts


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


__all__ = ["AIGuardrailError", "GuardedProvider", "redact", "restore", "safe_error"]
