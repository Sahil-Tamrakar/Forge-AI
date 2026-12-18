"""Abstract LLM provider interface and JSON parsing helpers."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class LLMResponse:
    content: str
    model: str
    provider: str
    is_mock: bool = False
    usage: dict[str, int] | None = None


class LLMProviderError(RuntimeError):
    """Raised when an LLM provider fails after retries."""


def extract_json_payload(text: str) -> Any:
    """Extract JSON object or array from an LLM response string."""
    cleaned = text.strip()
    # Strip markdown code fences if present
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Fallback: find first { ... } or [ ... ]
    obj_start = cleaned.find("{")
    arr_start = cleaned.find("[")
    candidates: list[tuple[int, str, str]] = []
    if obj_start != -1:
        candidates.append((obj_start, "{", "}"))
    if arr_start != -1:
        candidates.append((arr_start, "[", "]"))
    candidates.sort(key=lambda item: item[0])

    for start_idx, _, close_ch in candidates:
        end_idx = cleaned.rfind(close_ch)
        if end_idx > start_idx:
            snippet = cleaned[start_idx : end_idx + 1]
            try:
                return json.loads(snippet)
            except json.JSONDecodeError:
                continue

    raise LLMProviderError(f"Failed to parse JSON from LLM output: {text[:300]!r}")


class LLMProvider(ABC):
    """Base interface for all ForgeAI language model providers."""

    provider_name: str
    model_name: str
    is_mock: bool = False

    def _ensure_usage_state(self) -> dict[str, int]:
        if not hasattr(self, "_usage_totals"):
            self._usage_totals = {
                "requests": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            }
        return self._usage_totals

    def record_usage(self, usage: dict[str, int] | None) -> None:
        totals = self._ensure_usage_state()
        totals["requests"] += 1
        if not usage:
            return
        pt = int(usage.get("prompt_tokens", 0) or 0)
        ct = int(usage.get("completion_tokens", 0) or 0)
        tt = int(usage.get("total_tokens", pt + ct) or (pt + ct))
        totals["prompt_tokens"] += pt
        totals["completion_tokens"] += ct
        totals["total_tokens"] += tt

    def get_usage_summary(self) -> dict[str, int]:
        return dict(self._ensure_usage_state())

    def reset_usage(self) -> None:
        self._usage_totals = {
            "requests": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }

    @abstractmethod
    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 700,
        json_mode: bool = False,
    ) -> LLMResponse:
        """Generate a completion for chat messages."""

    def generate_json(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 900,
    ) -> Any:
        """Generate and parse structured JSON, retrying once with repair prompt on parse error."""
        response = self.generate(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=True,
        )
        try:
            return extract_json_payload(response.content)
        except LLMProviderError:
            repair_messages = list(messages) + [
                {"role": "assistant", "content": response.content},
                {
                    "role": "user",
                    "content": "Your previous output was not valid JSON. Return ONLY valid JSON matching the requested schema, with no markdown or commentary.",
                },
            ]
            retry_resp = self.generate(
                messages=repair_messages,
                temperature=0.0,
                max_tokens=max_tokens,
                json_mode=True,
            )
            return extract_json_payload(retry_resp.content)
