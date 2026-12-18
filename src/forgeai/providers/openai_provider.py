"""OpenAI-compatible HTTP LLM provider with token usage tracking and API error handling."""

from __future__ import annotations

import time
import httpx

from forgeai.providers.base import LLMProvider, LLMProviderError, LLMResponse

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _extract_api_error_message(resp: httpx.Response) -> str:
    try:
        err_obj = resp.json().get("error")
        if isinstance(err_obj, dict) and err_obj.get("message"):
            return str(err_obj["message"])
    except Exception:
        pass
    return f"HTTP {resp.status_code}"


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
        self.api_key = api_key.strip()
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._ensure_usage_state()

    def __repr__(self) -> str:
        return (
            f"OpenAICompatibleProvider(model_name={self.model_name!r}, "
            f"base_url={self.base_url!r}, api_key_configured={bool(self.api_key)})"
        )

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 700,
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

        last_err_msg = ""
        _format_fallback_used = False
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=float(self.timeout_seconds)) as client:
                    resp = client.post(
                        f"{self.base_url}/chat/completions",
                        headers=headers,
                        json=payload,
                    )
                    if resp.status_code >= 400:
                        api_msg = _extract_api_error_message(resp)
                        # Some providers/models reject response_format=json_object; fall back to
                        # prompt-only JSON and let extract_json_payload parse the output.
                        if (
                            json_mode
                            and "response_format" in payload
                            and not _format_fallback_used
                            and ("validate json" in api_msg.lower() or "json_validate" in api_msg.lower())
                        ):
                            _format_fallback_used = True
                            del payload["response_format"]
                            last_err_msg = f"HTTP {resp.status_code}: {api_msg} (retrying without response_format)"
                            continue
                        if resp.status_code in {401, 403}:
                            raise LLMProviderError(
                                f"OpenAI authentication/permission failed (HTTP {resp.status_code}): {api_msg}. "
                                "Verify OPENAI_API_KEY in .env."
                            )
                        if resp.status_code == 429 and any(
                            kw in api_msg.lower()
                            for kw in ("insufficient_quota", "no credits", "exceeded your current quota", "billing")
                        ):
                            raise LLMProviderError(
                                f"OpenAI quota/billing error (HTTP 429): {api_msg}"
                            )
                        if resp.status_code not in _RETRYABLE_STATUS_CODES:
                            raise LLMProviderError(
                                f"OpenAI API rejected request for model '{self.model_name}' "
                                f"(HTTP {resp.status_code}): {api_msg}"
                            )
                        last_err_msg = f"HTTP {resp.status_code}: {api_msg}"
                        if attempt < self.max_retries:
                            retry_after = resp.headers.get("Retry-After")
                            try:
                                delay = float(retry_after) if retry_after else 1.0 * (attempt + 1)
                            except (TypeError, ValueError):
                                delay = 1.0 * (attempt + 1)
                            # Respect Retry-After but allow a modest floor for free tiers.
                            delay = max(delay, 10.0)
                            time.sleep(min(delay, 30.0))
                            continue
                        raise LLMProviderError(
                            f"OpenAI API transient failure after {self.max_retries + 1} attempts "
                            f"for model '{self.model_name}': {last_err_msg}"
                        )

                    data = resp.json()
                    choices = data.get("choices") or []
                    if not choices or "message" not in choices[0]:
                        raise LLMProviderError(
                            f"Unexpected OpenAI API response structure for model '{self.model_name}'."
                        )
                    msg = choices[0].get("message") or {}
                    content = msg.get("content") or ""
                    # Some reasoning models (e.g. gpt-oss) return the final answer in
                    # `content` only after reasoning completes; if it is empty, fall back
                    # to the `reasoning` field rather than returning an empty answer.
                    if not content.strip() and isinstance(msg.get("reasoning"), str):
                        content = msg["reasoning"]
                    usage_raw = data.get("usage") or {}
                    prompt_toks = int(usage_raw.get("prompt_tokens", 0) or 0)
                    completion_toks = int(usage_raw.get("completion_tokens", 0) or 0)
                    total_toks = int(
                        usage_raw.get("total_tokens", prompt_toks + completion_toks)
                        or (prompt_toks + completion_toks)
                    )
                    usage = {
                        "prompt_tokens": prompt_toks,
                        "completion_tokens": completion_toks,
                        "total_tokens": total_toks,
                    }
                    self.record_usage(usage)
                    return LLMResponse(
                        content=content,
                        model=self.model_name,
                        provider=self.provider_name,
                        is_mock=False,
                        usage=usage,
                    )
            except LLMProviderError:
                raise
            except httpx.TimeoutException:
                last_err_msg = f"Request timed out after {self.timeout_seconds}s"
            except httpx.TransportError as exc:
                last_err_msg = f"Network/transport error ({type(exc).__name__})"
            except Exception as exc:
                last_err_msg = f"Unexpected error ({type(exc).__name__}): {exc}"

            if attempt < self.max_retries:
                time.sleep(1.0 * (attempt + 1))

        raise LLMProviderError(
            f"OpenAI-compatible request failed for model '{self.model_name}': {last_err_msg}"
        )
