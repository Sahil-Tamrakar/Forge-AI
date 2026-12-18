"""Ollama local open-weight LLM provider."""

from __future__ import annotations

import time
import httpx

from forgeai.providers.base import LLMProvider, LLMProviderError, LLMResponse


class OllamaProvider(LLMProvider):
    """Connects to a local or remote Ollama server via REST API."""

    provider_name = "ollama"
    is_mock = False

    def __init__(
        self,
        model_name: str,
        base_url: str = "http://localhost:11434",
        timeout_seconds: int = 90,
        max_retries: int = 2,
    ) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def health_check(self) -> tuple[bool, list[str]]:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                models = [m.get("name", "") for m in resp.json().get("models", [])]
                return True, models
        except Exception:
            return False, []

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 700,
        json_mode: bool = False,
    ) -> LLMResponse:
        # Qwen3 models reason by default; disable thinking so the final answer is
        # emitted in `content` within the token budget. `/no_think` is the
        # documented Qwen3 switch and is ignored by other models.
        prepared_messages = [dict(m) for m in messages]
        if "qwen3" in self.model_name.lower() and prepared_messages:
            for msg in reversed(prepared_messages):
                if msg.get("role") == "user":
                    content = str(msg.get("content", ""))
                    if "/no_think" not in content:
                        msg["content"] = content + " /no_think"
                    break

        payload: dict[str, object] = {
            "model": self.model_name,
            "messages": prepared_messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        if json_mode:
            payload["format"] = "json"

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=float(self.timeout_seconds)) as client:
                    resp = client.post(f"{self.base_url}/api/chat", json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    msg = data.get("message", {}) or {}
                    content = msg.get("content", "") or ""
                    if not content.strip() and isinstance(msg.get("thinking"), str):
                        content = msg["thinking"]
                    # Qwen3 may emit its reasoning before a closing </think> tag.
                    if "</think>" in content:
                        content = content.split("</think>", 1)[1].lstrip()
                    usage = {
                        "prompt_tokens": int(data.get("prompt_eval_count", 0) or 0),
                        "completion_tokens": int(data.get("eval_count", 0) or 0),
                    }
                    usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
                    self.record_usage(usage)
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
            f"Ollama request failed for model '{self.model_name}' at {self.base_url}: {last_err}"
        )
