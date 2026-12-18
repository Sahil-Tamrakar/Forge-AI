"""OpenAI-compatible HTTP LLM provider."""

from __future__ import annotations

import time
import httpx

from forgeai.providers.base import LLMProvider, LLMProviderError, LLMResponse


class OpenAICompatibleProvider(LLMProvider):
    """Connects to any OpenAI-compatible /v1/chat/completions endpoint."""

    provider_name = "openai_compatible"
    is_mock = False

    def __init__(
        self,
        model_name: str,
        base_url: str = "https://api.openai.com/v1",
        api_key: str = "",
        timeout_seconds: int = 90,
        max_retries: int = 2,
    ) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 1800,
        json_mode: bool = False,
    ) -> LLMResponse:
        if not self.api_key:
            raise LLMProviderError(
                "OPENAI_API_KEY is not configured for OpenAI-compatible provider."
            )
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, object] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=float(self.timeout_seconds)) as client:
                    resp = client.post(
                        f"{self.base_url}/chat/completions",
                        headers=headers,
                        json=payload,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    content = data["choices"][0]["message"]["content"]
                    usage_raw = data.get("usage") or {}
                    usage = {
                        "prompt_tokens": int(usage_raw.get("prompt_tokens", 0) or 0),
                        "completion_tokens": int(
                            usage_raw.get("completion_tokens", 0) or 0
                        ),
                    }
                    return LLMResponse(
                        content=content,
                        model=self.model_name,
                        provider=self.provider_name,
                        is_mock=False,
                        usage=usage,
                    )
            except Exception as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(0.8 * (attempt + 1))
        raise LLMProviderError(
            f"OpenAI-compatible request failed for model '{self.model_name}': {last_err}"
        )
