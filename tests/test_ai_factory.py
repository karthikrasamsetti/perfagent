"""AI factory: providers, a model per job, and fallbacks (security plan, batch 3a)."""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from perfagent import tracing
from perfagent.config import Settings
from perfagent.guardrails import GuardedProvider
from perfagent.providers import build_provider, factory
from perfagent.providers.factory import (
    AIConfigError,
    RoutedProvider,
    _instructor_client,
    default_model,
    job_for_step,
    models_for,
    parse_model,
)
from perfagent.usage import Usage, extract_usage


def settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


class Reply(BaseModel):
    text: str


class FakeAdapter:
    def __init__(self, name: str, calls: list, fail: bool = False) -> None:
        self.name = name
        self.calls = calls
        self.fail = fail
        self.last_usage = Usage(prompt_tokens=3, completion_tokens=4, model=name)

    def structured(self, *, response_model, system, user):
        self.calls.append(self.name)
        if self.fail:
            raise RuntimeError("upstream said: secret prompt text")
        return response_model(text=self.name)


@pytest.fixture
def step():
    yield tracing.set_step
    tracing.set_step("")


@pytest.fixture
def traces(monkeypatch):
    found: list[dict] = []
    monkeypatch.setattr(tracing, "record", lambda **row: found.append(row))
    return found


# ---- naming models -----------------------------------------------------------------


def test_model_names_keep_colons_after_the_provider():
    assert parse_model("ollama:llama3.1:8b") == ("ollama", "llama3.1:8b")
    assert parse_model(" Bedrock:amazon.nova-pro-v1:0 ") == ("bedrock", "amazon.nova-pro-v1:0")
    assert parse_model("openrouter:anthropic/claude-sonnet-4.5") == ("openrouter", "anthropic/claude-sonnet-4.5")


@pytest.mark.parametrize("text", ["mystery:model", "gpt-4o", "openai:", ""])
def test_unusable_model_names_are_refused(text):
    with pytest.raises(AIConfigError):
        parse_model(text)


def test_default_model_keeps_the_old_settings_working():
    assert default_model(settings(llm_provider="openai", openai_model="gpt-4o")) == "openai:gpt-4o"
    assert default_model(settings(llm_provider="Anthropic", anthropic_model="claude-x")) == "anthropic:claude-x"
    assert default_model(settings(perfagent_ai_model="gemini:gemini-2.5-flash")) == "gemini:gemini-2.5-flash"
    with pytest.raises(AIConfigError, match="PERFAGENT_AI_MODEL"):
        default_model(settings(llm_provider="gemini"))


def test_each_job_has_its_model_and_fallback():
    s = settings(
        perfagent_ai_model="openai:gpt-4o",
        perfagent_ai_models={"reports": "gemini:gemini-2.5-flash"},
        perfagent_ai_fallbacks={"default": "openrouter:x/y", "review": "openai:gpt-4o"},
    )
    assert models_for("planning", s) == ["openai:gpt-4o", "openrouter:x/y"]
    assert models_for("reports", s) == ["gemini:gemini-2.5-flash", "openrouter:x/y"]
    # A fallback equal to the model itself is not tried twice.
    assert models_for("review", s) == ["openai:gpt-4o"]


def test_traced_steps_map_to_jobs():
    assert job_for_step("plan") == "planning"
    assert job_for_step("chat") == "describe"
    assert job_for_step("narrate") == "reports"
    assert job_for_step("explain_script") == "review"
    assert job_for_step("") == "planning" and job_for_step("new_step") == "planning"


# ---- routing and fallback ------------------------------------------------------------


def _router(calls, failing=(), **values):
    return RoutedProvider(settings(**values), make=lambda text, _s: FakeAdapter(text, calls, text in failing))


def test_calls_go_to_the_model_for_their_job(step):
    calls: list[str] = []
    router = _router(
        calls, perfagent_ai_model="openai:a", perfagent_ai_models={"reports": "gemini:b"}, gemini_api_key="k"
    )
    step("narrate")
    assert router.structured(response_model=Reply, system="s", user="u").text == "gemini:b"
    step("plan")
    assert router.structured(response_model=Reply, system="s", user="u").text == "openai:a"
    assert calls == ["gemini:b", "openai:a"]
    assert router.last_usage.total_tokens == 7 and router.model == "a"


def test_a_failed_model_falls_back_and_the_failure_is_traced_without_its_text(step, traces):
    calls: list[str] = []
    router = _router(
        calls, failing={"openai:a"}, perfagent_ai_model="openai:a", perfagent_ai_fallbacks={"default": "ollama:c"}
    )
    step("plan")
    assert router.structured(response_model=Reply, system="s", user="u").text == "ollama:c"
    assert calls == ["openai:a", "ollama:c"]
    assert traces[0]["status"] == "error" and traces[0]["model"] == "a"
    assert traces[0]["error"].startswith("RuntimeError") and "ollama:c" in traces[0]["error"]
    assert "secret" not in traces[0]["error"]


def test_when_every_model_fails_the_last_error_is_raised(step, traces):
    calls: list[str] = []
    router = _router(
        calls,
        failing={"openai:a", "ollama:c"},
        perfagent_ai_model="openai:a",
        perfagent_ai_fallbacks={"planning": "ollama:c"},
    )
    with pytest.raises(RuntimeError):
        router.structured(response_model=Reply, system="s", user="u")
    assert calls == ["openai:a", "ollama:c"]


def test_every_configured_model_is_built_up_front():
    built: list[str] = []

    def make(text, _s):
        built.append(text)
        return FakeAdapter(text, [])

    RoutedProvider(
        settings(
            perfagent_ai_model="openai:a",
            perfagent_ai_models={"describe": "ollama:d"},
            perfagent_ai_fallbacks={"default": "gemini:f"},
        ),
        make=make,
    )
    assert sorted(built) == ["gemini:f", "ollama:d", "openai:a"]


# ---- providers -------------------------------------------------------------------------


def test_missing_keys_fail_when_the_provider_is_built():
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        build_provider(settings(llm_provider="openai"))
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        build_provider(settings(perfagent_ai_model="gemini:gemini-2.5-flash"))
    with pytest.raises(ValueError, match="OPENAI_COMPATIBLE_BASE_URL"):
        build_provider(settings(perfagent_ai_model="compatible:my-model"))
    # A broken fallback is reported too, instead of surfacing mid-request.
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        build_provider(settings(openai_api_key="k", perfagent_ai_fallbacks={"default": "openrouter:x/y"}))


def test_missing_packages_are_named(monkeypatch):
    def no_module(name):
        raise ImportError(name)

    monkeypatch.setattr("importlib.import_module", no_module)
    with pytest.raises(AIConfigError, match="uv pip install boto3"):
        _instructor_client("bedrock", settings(aws_region="us-east-1"))
    with pytest.raises(AIConfigError, match="uv pip install google-auth"):
        _instructor_client("vertex-anthropic", settings(vertex_project_id="p", vertex_region="r"))


def test_openai_style_providers_point_at_their_servers():
    import instructor

    router = _instructor_client("openrouter", settings(openrouter_api_key="k"))
    assert str(router.client.base_url).startswith(factory.OPENROUTER_BASE_URL) and router.mode == instructor.Mode.TOOLS
    gemini = _instructor_client("gemini", settings(gemini_api_key="k"))
    assert str(gemini.client.base_url) == factory.GEMINI_BASE_URL
    ollama = _instructor_client("ollama", settings())
    assert str(ollama.client.base_url).startswith("http://localhost:11434/v1") and ollama.mode == instructor.Mode.JSON
    vllm = _instructor_client("compatible", settings(openai_compatible_base_url="http://gpu.lan:8000/v1"))
    assert str(vllm.client.base_url).startswith("http://gpu.lan:8000/v1") and vllm.mode == instructor.Mode.JSON
    azure = _instructor_client(
        "azure", settings(azure_openai_api_key="k", azure_openai_endpoint="https://x.openai.azure.com")
    )
    assert type(azure.client).__name__ == "AzureOpenAI"
    assert type(_instructor_client("anthropic", settings(anthropic_api_key="k")).client).__name__ == "Anthropic"


def test_build_provider_keeps_guardrails_and_reports_the_provider():
    provider = build_provider(settings(llm_provider="openai", openai_api_key="k"))
    assert isinstance(provider, GuardedProvider)
    assert provider.name == "guarded:openai"


def test_bedrock_token_counts_are_read():
    reply = {"usage": {"inputTokens": 12, "outputTokens": 5}}
    assert extract_usage(reply, "nova").total_tokens == 17
