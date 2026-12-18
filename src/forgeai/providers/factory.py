"""Provider factory for ForgeAI."""

from __future__ import annotations

from forgeai.config import ForgeSettings
from forgeai.providers.base import LLMProvider, LLMProviderError
from forgeai.providers.mock_provider import DeterministicMockProvider
from forgeai.providers.ollama_provider import OllamaProvider
from forgeai.providers.openai_provider import OpenAICompatibleProvider


def create_provider(
    settings: ForgeSettings,
    role: str = "agent",
) -> LLMProvider:
    """Instantiate configured LLM provider for 'agent' or 'judge'."""
    if role == "judge":
        provider_name = settings.effective_judge_provider.lower()
        model_name = settings.effective_judge_model
    else:
        provider_name = settings.forgeai_provider.lower()
        model_name = settings.forgeai_model

    if provider_name == "mock":
        return DeterministicMockProvider(model_name=model_name or "deterministic-mock-v1")
    if provider_name == "ollama":
        return OllamaProvider(
            model_name=model_name,
            base_url=settings.ollama_base_url,
            timeout_seconds=settings.forgeai_llm_timeout_seconds,
            max_retries=settings.forgeai_llm_max_retries,
        )
    if provider_name in {"openai", "openai_compatible"}:
        return OpenAICompatibleProvider(
            model_name=model_name,
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            timeout_seconds=settings.forgeai_llm_timeout_seconds,
            max_retries=settings.forgeai_llm_max_retries,
        )
    raise LLMProviderError(f"Unsupported provider '{provider_name}'. Expected ollama | openai_compatible | mock.")
