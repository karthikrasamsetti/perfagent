"""AI factory: any supported provider, a model per job, and a fallback per job.

A model is named ``provider:model``. Every provider is a thin adapter over the OpenAI or
Anthropic SDK (or boto3 for Bedrock) through Instructor, so each one returns a validated
Pydantic object and re-asks the model when a reply does not parse.

The job is read from the AI step being traced (``tracing.set_step``), so callers keep
calling ``build_provider()`` and the router picks the model when the call is made.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, TypeVar

from pydantic import BaseModel

from perfagent import tracing
from perfagent.config import Settings
from perfagent.usage import Usage, extract_usage

T = TypeVar("T", bound=BaseModel)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

PROVIDERS: dict[str, str] = {
    "openai": "OpenAI (OPENAI_API_KEY)",
    "anthropic": "Anthropic (ANTHROPIC_API_KEY)",
    "openrouter": "OpenRouter (OPENROUTER_API_KEY)",
    "gemini": "Google Gemini (GEMINI_API_KEY)",
    "azure": "Azure OpenAI; the model is the deployment name (AZURE_OPENAI_API_KEY, AZURE_OPENAI_ENDPOINT)",
    "bedrock": "AWS Bedrock, any model (AWS_REGION and AWS credentials; needs boto3)",
    "bedrock-anthropic": "Claude on AWS Bedrock (AWS_REGION and AWS credentials; needs boto3)",
    "vertex-anthropic": "Claude on Google Vertex AI (VERTEX_PROJECT_ID, VERTEX_REGION; needs google-auth)",
    "ollama": "Ollama on your own server (OLLAMA_BASE_URL)",
    "compatible": "Any server with the OpenAI API, such as vLLM or LM Studio (OPENAI_COMPATIBLE_BASE_URL)",
}

JOBS: dict[str, str] = {
    "planning": "Planning (drafting and refining tests)",
    "describe": "Describe and Conversation",
    "reports": "Reports and questions about runs",
    "review": "Explaining scripts and checks",
}

# Traced AI steps and the job each belongs to. Unknown steps are planning.
STEP_JOBS: dict[str, str] = {
    "plan": "planning",
    "refine": "planning",
    "dynamize": "planning",
    "suggest_checks": "planning",
    "describe_compose": "describe",
    "guided_post_notes": "describe",
    "chat": "describe",
    "narrate": "reports",
    "ask_about_run": "reports",
    "ci_analysis": "reports",
    "explain_script": "review",
    "explain_validation": "review",
    "eval_judge": "review",
    "framework_review": "review",
    "verify_diagnosis": "review",
    "verify_script_fix": "review",
}


class AIConfigError(ValueError):
    """The AI settings name a provider or model that cannot be used."""


def ai_off_message(task: str, instead: str) -> str:
    """What people read when AI is not set up: what cannot happen, and what to do instead.
    The settings detail (which key is missing) stays in the server log, not on screen."""
    return f"AI is not set up, so PerfAgent cannot {task}. {instead}, or add an AI provider in Settings."


def job_for_step(step: str) -> str:
    return STEP_JOBS.get(step, "planning")


def parse_model(text: str) -> tuple[str, str]:
    """Split ``provider:model``; the model part may itself contain colons."""
    provider, _, model = (text or "").strip().partition(":")
    provider = provider.strip().lower()
    model = model.strip()
    if provider not in PROVIDERS:
        known = ", ".join(PROVIDERS)
        raise AIConfigError(f"Unknown AI provider {provider!r} in {text!r}. Use one of: {known}.")
    if not model:
        raise AIConfigError(f"{text!r} names no model. Write it as provider:model, for example openai:gpt-4o.")
    return provider, model


def default_model(settings: Settings) -> str:
    if settings.perfagent_ai_model.strip():
        return settings.perfagent_ai_model.strip()
    choice = settings.llm_provider.strip().lower()
    if choice == "openai":
        return f"openai:{settings.openai_model}"
    if choice == "anthropic":
        return f"anthropic:{settings.anthropic_model}"
    raise AIConfigError(
        f"LLM_PROVIDER is {settings.llm_provider!r}. Use openai or anthropic, or set PERFAGENT_AI_MODEL "
        "to provider:model for other providers."
    )


def models_for(job: str, settings: Settings) -> list[str]:
    """The model for a job, then its fallback (if any and different)."""
    primary = settings.perfagent_ai_models.get(job, "").strip() or default_model(settings)
    fallback = (
        settings.perfagent_ai_fallbacks.get(job, "").strip()
        or settings.perfagent_ai_fallbacks.get("default", "").strip()
    )
    return [primary] if not fallback or fallback == primary else [primary, fallback]


def _secret(value) -> str:
    return value.get_secret_value() if hasattr(value, "get_secret_value") else str(value or "")


def _need(value: str, name: str, provider: str) -> str:
    if not value:
        raise AIConfigError(f"{name} is not set; the {provider} provider needs it (see .env).")
    return value


def _instructor_client(provider: str, settings: Settings):
    """The Instructor client for a provider. SDKs are imported only when used."""
    import instructor

    if provider in {"openai", "openrouter", "gemini", "ollama", "compatible", "azure"}:
        import openai

        if provider == "azure":
            client = openai.AzureOpenAI(
                api_key=_need(_secret(settings.azure_openai_api_key), "AZURE_OPENAI_API_KEY", provider),
                azure_endpoint=_need(settings.azure_openai_endpoint, "AZURE_OPENAI_ENDPOINT", provider),
                api_version=settings.azure_openai_api_version,
            )
            return instructor.from_openai(client)
        mode = instructor.Mode.TOOLS
        if provider == "openai":
            key, url = _need(_secret(settings.openai_api_key), "OPENAI_API_KEY", provider), None
        elif provider == "openrouter":
            key = _need(_secret(settings.openrouter_api_key), "OPENROUTER_API_KEY", provider)
            url = OPENROUTER_BASE_URL
        elif provider == "gemini":
            key, url = _need(_secret(settings.gemini_api_key), "GEMINI_API_KEY", provider), GEMINI_BASE_URL
        else:
            # In-house servers differ in tool support; JSON replies work on all of them.
            mode = instructor.Mode.JSON
            if provider == "ollama":
                key, url = "ollama", _need(settings.ollama_base_url, "OLLAMA_BASE_URL", provider)
            else:
                key = _secret(settings.openai_compatible_api_key) or "none"
                url = _need(settings.openai_compatible_base_url, "OPENAI_COMPATIBLE_BASE_URL", provider)
        return instructor.from_openai(openai.OpenAI(api_key=key, base_url=url), mode=mode)

    if provider == "anthropic":
        import anthropic

        key = _need(_secret(settings.anthropic_api_key), "ANTHROPIC_API_KEY", provider)
        return instructor.from_anthropic(anthropic.Anthropic(api_key=key))
    if provider == "bedrock-anthropic":
        import anthropic

        _require_module("boto3", provider)
        region = _need(settings.aws_region, "AWS_REGION", provider)
        return instructor.from_anthropic(anthropic.AnthropicBedrock(aws_region=region))
    if provider == "vertex-anthropic":
        import anthropic

        _require_module("google.auth", provider)
        return instructor.from_anthropic(
            anthropic.AnthropicVertex(
                project_id=_need(settings.vertex_project_id, "VERTEX_PROJECT_ID", provider),
                region=_need(settings.vertex_region, "VERTEX_REGION", provider),
            )
        )
    if provider == "bedrock":
        boto3 = _require_module("boto3", provider)
        region = _need(settings.aws_region, "AWS_REGION", provider)
        return instructor.from_bedrock(boto3.client("bedrock-runtime", region_name=region))
    raise AIConfigError(f"Unknown AI provider {provider!r}.")


def _require_module(name: str, provider: str):
    import importlib

    try:
        return importlib.import_module(name)
    except ImportError as exc:
        package = "boto3" if name == "boto3" else "google-auth"
        raise AIConfigError(f"The {provider} provider needs the {package} package: uv pip install {package}") from exc


@dataclass
class ModelAdapter:
    """One provider and model; returns validated objects and records token use."""

    provider: str
    model: str
    client: Any
    max_tokens: int = 4096
    # Mark the system prompt for Anthropic's prompt cache (ignored below its minimum size).
    prompt_cache: bool = False

    def __post_init__(self) -> None:
        self.name = self.provider
        self.last_usage = Usage(model=self.model)

    def _system(self, system: str):
        if self.prompt_cache:
            return [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        return system

    def structured(self, *, response_model: type[T], system: str, user: str) -> T:
        result = self.client.chat.completions.create(
            model=self.model,
            max_tokens=self.max_tokens,
            response_model=response_model,
            max_retries=2,  # Instructor re-asks the model when the reply does not parse
            messages=[
                {"role": "system", "content": self._system(system)},
                {"role": "user", "content": user},
            ],
        )
        self.last_usage = extract_usage(result, self.model)
        self.last_usage.provider = self.provider
        return result


LOCAL_PROVIDERS = ("ollama", "compatible")


def is_private_address(url: str) -> bool:
    """True when every address the URL's host resolves to is loopback or private."""
    import ipaddress
    import socket
    from urllib.parse import urlsplit

    host = (urlsplit(url).hostname or "").strip("[]").lower()
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        addresses = {ipaddress.ip_address(host)}
    except ValueError:
        try:
            addresses = {ipaddress.ip_address(info[4][0].split("%")[0]) for info in socket.getaddrinfo(host, None)}
        except (OSError, ValueError):
            return False
    return bool(addresses) and all(a.is_loopback or a.is_private or a.is_link_local for a in addresses)


def local_only_problem(text: str, settings: Settings) -> str | None:
    """Why a model may not be used in local-AI-only mode, or None when it may."""
    if not settings.perfagent_ai_local_only:
        return None
    provider, _ = parse_model(text)
    if provider not in LOCAL_PROVIDERS:
        return (
            f"{text} sends data outside your network, and local AI only is on "
            "(PERFAGENT_AI_LOCAL_ONLY). Use an ollama: or compatible: model on an in-house server."
        )
    url = settings.ollama_base_url if provider == "ollama" else settings.openai_compatible_base_url
    if not is_private_address(url or ""):
        return (
            f"{text} points at {url or 'no address'}, which is not a private or loopback address, "
            "and local AI only is on (PERFAGENT_AI_LOCAL_ONLY)."
        )
    return None


def make_adapter(text: str, settings: Settings) -> ModelAdapter:
    provider, model = parse_model(text)
    return ModelAdapter(
        provider,
        model,
        _instructor_client(provider, settings),
        settings.max_tokens,
        prompt_cache=provider == "anthropic" and settings.perfagent_ai_prompt_caching,
    )


class RoutedProvider:
    """Picks each call's model from its job, and tries the job's fallback on failure."""

    def __init__(self, settings: Settings, make=make_adapter) -> None:
        self._settings = settings
        self._make = make
        self._adapters: dict[str, ModelAdapter] = {}
        self.model = ""
        self.provider = ""
        self.last_usage = Usage()
        # Fail on unusable settings now (unknown provider, missing key or package), not
        # halfway through a request: callers treat that ValueError as "no AI configured".
        for job in JOBS:
            for text in models_for(job, settings):
                self._adapter(text)
        # Shown as the plan's provider, as before ("guarded:openai").
        self.name = parse_model(models_for("planning", settings)[0])[0]

    def cache_identity(self) -> str:
        """The models that would answer the current step, for the AI reply cache key."""
        return ",".join(models_for(job_for_step(tracing.current_step()), self._settings))

    def _adapter(self, text: str) -> ModelAdapter:
        if text not in self._adapters:
            problem = local_only_problem(text, self._settings)
            if problem:
                raise AIConfigError(problem)
            self._adapters[text] = self._make(text, self._settings)
        return self._adapters[text]

    def structured(self, *, response_model: type[T], system: str, user: str) -> T:
        from perfagent.guardrails import safe_error

        candidates = models_for(job_for_step(tracing.current_step()), self._settings)
        for index, text in enumerate(candidates):
            last = index == len(candidates) - 1
            self.provider, self.model = parse_model(text)
            try:
                adapter = self._adapter(text)
                result = adapter.structured(response_model=response_model, system=system, user=user)
            except Exception as exc:
                if last:
                    raise
                tracing.record(
                    step=tracing.current_step(),
                    provider=self.provider,
                    model=self.model,
                    prompt_tokens=0,
                    completion_tokens=0,
                    latency_ms=0,
                    status="error",
                    redactions=0,
                    error=f"{safe_error(exc)}; trying {candidates[index + 1]}",
                )
                continue
            self.last_usage = adapter.last_usage
            return result
        raise AIConfigError("No AI model is configured.")  # pragma: no cover - models_for never returns []
