"""AI settings: which model does each job, which providers are ready, and a connection test.

GET  /api/ai-settings        jobs with their model and fallback, and every provider's state
POST /api/ai-settings/test   send one tiny request to a configured model

Keys are never returned: a provider shows only whether what it needs is set, and the
address it calls (a base URL or region), which is not secret.
"""

from __future__ import annotations

import concurrent.futures
import contextvars
import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from perfagent import tracing
from perfagent.api.docs import doc
from perfagent.api.organizations import require_role
from perfagent.config import Settings, get_settings
from perfagent.providers.factory import (
    GEMINI_BASE_URL,
    JOBS,
    OPENROUTER_BASE_URL,
    PROVIDERS,
    AIConfigError,
    _instructor_client,
    local_only_problem,
    make_adapter,
    models_for,
    parse_model,
)

router = APIRouter()
TEST_SECONDS = 30
_pool = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="ai-test")

# What goes wrong most often, by the error type the AI library raises.
_HINTS = (
    ("Authentication", "The provider refused the key. Check it in .env."),
    ("PermissionDenied", "The key is not allowed to use this model."),
    ("NotFound", "The provider does not know this model name."),
    ("RateLimit", "The provider is rate limiting this key. Try again shortly."),
    ("APIConnection", "The provider could not be reached from this server."),
    ("Timeout", "The provider did not answer in time."),
    ("NoCredentials", "No AWS credentials were found on this server."),
)


def _address(provider: str, settings: Settings) -> str:
    return {
        "openrouter": OPENROUTER_BASE_URL,
        "gemini": GEMINI_BASE_URL,
        "azure": settings.azure_openai_endpoint,
        "ollama": settings.ollama_base_url,
        "compatible": settings.openai_compatible_base_url,
        "bedrock": settings.aws_region,
        "bedrock-anthropic": settings.aws_region,
        "vertex-anthropic": " ".join(filter(None, [settings.vertex_project_id, settings.vertex_region])),
    }.get(provider, "")


def _provider_state(provider: str, settings: Settings) -> str | None:
    """None when the provider has what it needs, else what is missing."""
    try:
        _instructor_client(provider, settings)
    except AIConfigError as exc:
        return str(exc)
    except Exception as exc:  # noqa: BLE001 - an SDK refusing its settings
        return f"The settings were refused ({type(exc).__name__})."
    return None


def _configured(settings: Settings) -> tuple[list[dict], set[str], str]:
    jobs, models, problem = [], set(), ""
    for job, label in JOBS.items():
        try:
            chosen = models_for(job, settings)
        except AIConfigError as exc:
            problem = str(exc)
            chosen = []
        jobs.append(
            {
                "job": job,
                "label": label,
                "model": chosen[0] if chosen else "",
                "fallback": chosen[1] if len(chosen) > 1 else "",
            }
        )
        models.update(chosen)
    return jobs, models, problem


@router.get("/api/ai-settings", **doc("GET", "/api/ai-settings"))
def ai_settings(request: Request) -> dict:
    require_role(request, "admin")
    settings = get_settings()
    jobs, models, problem = _configured(settings)
    used = set()
    for text in models:
        try:
            used.add(parse_model(text)[0])
        except AIConfigError as exc:
            problem = problem or str(exc)
    providers = []
    for provider, label in PROVIDERS.items():
        missing = _provider_state(provider, settings)
        providers.append(
            {
                "provider": provider,
                "label": label,
                "used": provider in used,
                "ready": missing is None,
                "missing": missing or "",
                "address": _address(provider, settings),
            }
        )
    providers.sort(key=lambda item: (not item["used"], not item["ready"], item["provider"]))
    from perfagent.guardrails import cache as reply_cache

    try:
        stored = reply_cache.stats()
    except Exception:  # noqa: BLE001
        stored = {"entries": 0, "hits": 0}
    cache = {
        "enabled": settings.perfagent_ai_cache_enabled,
        "ttl_seconds": settings.perfagent_ai_cache_ttl_seconds,
        "steps": sorted(reply_cache.CACHEABLE_STEPS),
        "prompt_caching": settings.perfagent_ai_prompt_caching,
        **stored,
    }
    if not problem:
        for text in sorted(models):
            try:
                problem = local_only_problem(text, settings) or ""
            except AIConfigError as exc:
                problem = str(exc)
            if problem:
                break
    guard = {
        "local_only": settings.perfagent_ai_local_only,
        "max_input_chars": settings.perfagent_ai_max_input_chars,
        "max_output_chars": settings.perfagent_ai_max_output_chars,
    }
    return {
        "jobs": jobs,
        "models": sorted(models),
        "providers": providers,
        "problem": problem,
        "cache": cache,
        "guard": guard,
    }


@router.delete("/api/ai-cache", **doc("DELETE", "/api/ai-cache"))
def clear_cache(request: Request) -> dict:
    """Forget this organization's stored AI replies, so the next requests ask the model again."""
    from perfagent.guardrails import cache as reply_cache

    require_role(request, "admin")
    return {"removed": reply_cache.clear()}


class TestIn(BaseModel):
    model: str = Field(min_length=3, max_length=200)


class _Reply(BaseModel):
    reply: str = Field(max_length=200)


def _hint(exc: BaseException) -> str:
    pending = [exc]
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        names = " ".join(kind.__name__ for kind in type(current).__mro__)
        status = getattr(current, "status_code", None)
        response = getattr(current, "response", None)
        if status is None:
            status = getattr(response, "status_code", None)
        payload = response.get("Error") if isinstance(response, dict) else None
        code = payload.get("Code") if isinstance(payload, dict) else None
        if status == 401 or code in ("UnrecognizedClientException", "InvalidClientTokenId", "ExpiredTokenException"):
            return "The provider refused the key. Check it in .env."
        if status == 403:
            return "The key is not allowed to use this model."
        for needle, hint in _HINTS:
            if needle in names:
                return hint
        for related in (current.__cause__, current.__context__, getattr(current, "last_exception", None)):
            if isinstance(related, BaseException):
                pending.append(related)
    return "The request failed."


@router.post("/api/ai-settings/test", **doc("POST", "/api/ai-settings/test"))
def test_model(body: TestIn, request: Request) -> dict:
    """Send one short request to a model this workspace is configured to use."""
    from perfagent.ai_budget import AIBudgetReached
    from perfagent.guardrails import GuardedProvider, safe_error

    require_role(request, "admin")
    settings = get_settings()
    _, models, _ = _configured(settings)
    model = body.model.strip()
    if model not in models:
        raise HTTPException(422, "Only models set for a job or as a fallback can be tested.")
    try:
        problem = local_only_problem(model, settings)
        if problem:
            raise AIConfigError(problem)
        provider = GuardedProvider(make_adapter(model, settings))
    except AIConfigError as exc:
        return {"model": model, "ok": False, "message": str(exc), "latency_ms": 0}

    def call():
        tracing.set_step("connection_test")
        return provider.structured(
            response_model=_Reply, system="This is a connection test. Reply with the single word ok.", user="ok?"
        )

    started = time.perf_counter()
    # The worker thread keeps this request's organization, so the budget and trace apply to it.
    future = _pool.submit(contextvars.copy_context().run, call)
    try:
        future.result(timeout=TEST_SECONDS)
    except concurrent.futures.TimeoutError:
        return {
            "model": model,
            "ok": False,
            "message": f"No answer within {TEST_SECONDS} seconds.",
            "latency_ms": TEST_SECONDS * 1000,
        }
    except AIBudgetReached as exc:
        return {"model": model, "ok": False, "message": str(exc), "latency_ms": 0}
    except Exception as exc:  # noqa: BLE001 - reported to the person testing, without its text
        return {
            "model": model,
            "ok": False,
            "message": f"{_hint(exc)} ({safe_error(exc)})",
            "latency_ms": int((time.perf_counter() - started) * 1000),
        }
    usage = provider.last_usage
    return {
        "model": model,
        "ok": True,
        "message": "Connected.",
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "tokens": usage.total_tokens,
        "cost_usd": round(usage.cost_usd(), 6) if usage.price_known else None,
    }
