"""Provider factory: builds the AI provider from Settings.

Every call goes through GuardedProvider (redaction before the model, scrubbing after) and
then the router in ``factory``, which picks the model for the job being done and tries the
job's fallback model when the first one fails.
"""

from __future__ import annotations

from perfagent.config import Settings, get_settings
from perfagent.guardrails import GuardedProvider
from perfagent.providers.base import LLMProvider
from perfagent.providers.factory import AIConfigError, RoutedProvider


def build_provider(settings: Settings | None = None) -> LLMProvider:
    """The configured AI, wrapped with guardrails. Raises ValueError when none is usable."""
    return GuardedProvider(RoutedProvider(settings or get_settings()))


__all__ = ["AIConfigError", "LLMProvider", "build_provider"]
