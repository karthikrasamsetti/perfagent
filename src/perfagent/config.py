"""Configuration — reads settings and secrets from the environment.

Copy `.env.example` to `.env` and fill in your keys. Nothing else in the code
reads os.environ directly; everything goes through this Settings object.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    admin_api_token: SecretStr = Field(default=SecretStr(""))
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    perfagent_github_app_id: int = 0
    perfagent_github_app_slug: str = ""
    perfagent_github_app_client_id: str = ""
    perfagent_github_app_client_secret: SecretStr = Field(default=SecretStr(""))
    perfagent_github_app_private_key: SecretStr = Field(default=SecretStr(""))
    perfagent_github_app_callback: str = ""
    perfagent_github_token: SecretStr = Field(default=SecretStr(""))
    perfagent_github_workflows: dict[str, dict[str, str]] = Field(default_factory=dict)

    # Which provider to use for planning: "openai" or "anthropic".
    llm_provider: str = Field(default="openai")

    # API keys (leave blank for whichever provider you are not using).
    # SecretStr keeps the keys out of reprs, logs and tracebacks.
    openai_api_key: SecretStr = Field(default=SecretStr(""))
    anthropic_api_key: SecretStr = Field(default=SecretStr(""))

    # Model names — override in .env if you want different models.
    openai_model: str = Field(default="gpt-4o-2024-11-20")
    anthropic_model: str = Field(default="claude-sonnet-4-5-20250929")

    # Max tokens for the planning response.
    max_tokens: int = Field(default=4096)

    # ---- AI factory: any provider, a model per job, a fallback per job -------------
    # A model is written "provider:model", for example "openrouter:anthropic/claude-sonnet-4.5",
    # "gemini:gemini-2.5-flash", "azure:my-deployment", "ollama:llama3.1:8b",
    # "bedrock:amazon.nova-pro-v1:0". Providers: see perfagent.providers.factory.PROVIDERS.
    # Default model for every job; empty = LLM_PROVIDER with OPENAI_MODEL or ANTHROPIC_MODEL.
    perfagent_ai_model: str = ""
    # Per job (planning, describe, reports, review) and its fallback, tried when the first
    # model fails. "default" in PERFAGENT_AI_FALLBACKS applies to every job.
    perfagent_ai_models: dict[str, str] = Field(default_factory=dict)
    perfagent_ai_fallbacks: dict[str, str] = Field(default_factory=dict)
    # Reuse a stored reply for the same redacted request (explanations and report answers
    # only; Describe, suggestions, drafting and the conversation always ask again).
    perfagent_ai_cache_enabled: bool = True
    perfagent_ai_cache_ttl_seconds: int = Field(default=86_400, ge=60, le=30 * 86_400)
    # Mark long system prompts for the provider's prompt cache (Anthropic). OpenAI caches
    # long prompts by itself.
    perfagent_ai_prompt_caching: bool = True
    # Local AI only: refuse every model that is not an in-house server (ollama or
    # compatible) at a private or loopback address, so no data leaves the network.
    perfagent_ai_local_only: bool = False
    # Size caps on each AI call: the prompt sent (system + user, in characters) and the
    # reply received (as JSON). A call over a cap is refused and shown in the run's
    # guardrail report.
    perfagent_ai_max_input_chars: int = Field(default=400_000, ge=1_000)
    perfagent_ai_max_output_chars: int = Field(default=200_000, ge=1_000)

    openrouter_api_key: SecretStr = Field(default=SecretStr(""))
    gemini_api_key: SecretStr = Field(default=SecretStr(""))
    azure_openai_api_key: SecretStr = Field(default=SecretStr(""))
    azure_openai_endpoint: str = ""
    azure_openai_api_version: str = "2024-10-21"
    # In-house servers that speak the OpenAI API. Ollama's default address is below;
    # vLLM, LM Studio and others use "compatible:" with their own address.
    ollama_base_url: str = "http://localhost:11434/v1"
    openai_compatible_base_url: str = ""
    openai_compatible_api_key: SecretStr = Field(default=SecretStr(""))
    # AWS Bedrock reads credentials the usual AWS way (environment, profile or role);
    # it needs boto3 installed. Claude on Vertex needs google-auth.
    aws_region: str = ""
    vertex_project_id: str = ""
    vertex_region: str = ""

    # API requests slower than this (milliseconds) are logged as request.slow.
    perfagent_slow_request_ms: int = Field(default=1000, ge=50)

    # Logging level for the structured logs (DEBUG | INFO | WARNING | ERROR).
    log_level: str = Field(default="INFO")

    # Guardrail debug: when true, logs the REDACTED prompt actually sent to the LLM
    # (and output-scrub results) so you can confirm no sensitive data survives.
    # Logs only the redacted text, never raw secrets. Keep false for normal use.
    guardrail_debug: bool = Field(default=False)

    # Managed access trusts only identity assertions from an authenticated gateway.
    perfagent_access_mode: Literal["local", "managed"] = "local"
    perfagent_gateway_secret: SecretStr = Field(default=SecretStr(""))
    perfagent_workspace_members: set[str] = Field(default_factory=set)
    perfagent_project_grants: dict[str, dict[str, Literal["viewer", "editor"]]] = Field(
        default_factory=dict,
    )

    perfagent_managed_k6_image: str = ""
    perfagent_managed_target_origins: dict[str, list[str]] = Field(default_factory=dict)
    perfagent_managed_max_vus: int = Field(default=20, ge=1, le=1000)
    perfagent_managed_max_seconds: int = Field(default=120, ge=1, le=3600)
    perfagent_managed_max_rps: int = Field(default=25, ge=1, le=1000)
    # F6: the load machines' public addresses (comma-separated), shown for the client to allow-list.
    perfagent_egress_addresses: str = ""

    # Additional exact browser origins for deployments behind a reverse proxy.
    # Same-origin requests work without configuration. This does not enable CORS.
    perfagent_trusted_browser_origins: list[str] = Field(default_factory=list)
    # Extra host names the local app answers to (besides localhost, 127.0.0.1 and ::1),
    # for example a LAN name. Any other Host header is refused in local mode, so a
    # web page cannot reach the workspace by re-pointing its own name at 127.0.0.1.
    perfagent_allowed_hosts: list[str] = Field(default_factory=list)
    # Hosted mode: refuse invitations unless the gateway sends the person's verified
    # email (X-PerfAgent-Email). With the header, an invitation only works for its address.
    # On by default: without it, anyone holding a forwarded or leaked link could accept it.
    # Turn off only behind a gateway that cannot send a verified email.
    perfagent_invitations_require_email: bool = True

    # ---- k6 load engine -------------------------------------------------------
    # k6 is found or downloaded automatically (see runner/k6_binary.py). Set this to
    # use a specific k6 binary instead, e.g. on machines without internet access.
    perfagent_k6_path: str = Field(default="")
    # Chrome or Chromium for page speed checks (k6 browser). Empty = look in the usual places.
    perfagent_browser_path: str = Field(default="")
    # Base folder for PerfAgent's own files, including the downloaded k6.
    # Empty = ~/.perfagent
    perfagent_home: str = Field(default="")
    # F8 secret store: comma-separated base64 32-byte keys. The first encrypts; every key
    # decrypts, so a new key goes first and the old one stays until values are re-saved.
    # Empty in a local workspace = <PERFAGENT_HOME or ~/.perfagent>/secret.key, made on
    # first use. Hosted (managed) workspaces need it set; without it the store is off.
    perfagent_secret_keys: SecretStr = Field(default=SecretStr(""))

    # Per API process. The duration includes k6 script startup and teardown.
    perfagent_max_concurrent_runs: int = Field(default=2, ge=1)
    perfagent_max_run_seconds: int = Field(default=3600, ge=1)

    # Requests per minute for each person (or, in local mode, this workspace), by kind:
    # ai, fetch, upload, run, invitation, publisher, write. Unset kinds keep their
    # defaults (see perfagent.api.rate_limits.DEFAULT_LIMITS); 0 turns a kind off.
    perfagent_rate_limits_enabled: bool = True
    perfagent_rate_limits: dict[str, int] = Field(default_factory=dict)

    # Target-scoped Prometheus or Grafana Prometheus datasource proxy.
    perfagent_prometheus_url: str = Field(default="")
    perfagent_prometheus_token: SecretStr = Field(default=SecretStr(""))
    perfagent_observability_target: str = Field(default="")
    perfagent_prometheus_queries: dict[str, str] = Field(default_factory=dict)

    # ---- Git export / import ---------------------------------------------------
    # The repository URL, branch and access token are entered by the user in the
    # UI for each push or import and are never stored. These are server-side options.
    git_author_name: str = Field(default="PerfAgent")
    git_author_email: str = Field(default="perfagent@localhost")
    # Comma-separated Git hosts users may push to / import from, e.g.
    # "github.com,dev.azure.com". Empty = any host. Recommended when hosted.
    git_allowed_hosts: str = Field(default="")
    # Allow file:// and local paths as repositories (tests / local demos only).
    git_allow_local: bool = Field(default=False)

    # ---- Jenkins ---------------------------------------------------------------
    # Users enter the Jenkins URL, user name and API token in the UI for each action;
    # nothing is stored. Comma-separated Jenkins hosts users may call, e.g.
    # "jenkins.mycorp.com". Empty = any host. Recommended when hosted.
    jenkins_allowed_hosts: str = Field(default="")

    # ---- Screens ------------------------------------------------------------------
    # By default the backend also serves the built screens (one server for hosting).
    # Set PERFAGENT_FRONTEND_URL (e.g. http://localhost:5173) to keep the backend API-only:
    # opening a screen on the backend then redirects to that address instead.
    perfagent_frontend_url: str = Field(default="")

    # ---- Database -----------------------------------------------------------------
    # Where plans, scripts, runs, audit and the rest are stored.
    #   sqlite:///perfagent.db                               a local file (default)
    #   postgresql://user:password@host:5432/perfagent       a shared Postgres database
    # Special characters in the password must be URL-encoded (e.g. "@" -> "%40").
    database_url: str = Field(default="sqlite:///perfagent.db")
    # Connections kept open to Postgres (ignored for SQLite).
    database_pool_size: int = Field(default=5, gt=0)

    # ---- Conversational chat (LangGraph) ---------------------------------------
    # The multi-turn "Conversation" mode on the Describe step. Turn off to hide it
    # and fall back to the single-shot describe box.
    chat_conversation_enabled: bool = Field(default=True)
    # Where conversation state is checkpointed so a chat survives a refresh or a
    # restart. Empty (default) = follow the main database: the same Postgres database
    # when DATABASE_URL is Postgres; with SQLite a file beside it named after it
    # (perfagent.db -> perfagent_chat.db, /data/qa.db -> /data/qa_chat.db). Or set it
    # explicitly: a SQLite file path, a postgresql:// URL, or ":memory:".
    chat_checkpoint_db: str = Field(default="")
    # Upper bound on user turns in one conversation (cost + context control).
    chat_max_turns: int = Field(default=40, gt=0)
    # How many recent messages are replayed to the model each turn. The structured
    # draft carries the rest, so this can stay small.
    chat_history_window: int = Field(default=12, gt=0)
    # Largest single chat message accepted, in characters.
    chat_max_message_chars: int = Field(default=8000, gt=0)


@lru_cache
def get_settings() -> Settings:
    """Cached singleton so we don't re-read the env on every call."""
    return Settings()
