"""Unit tests for OpenAICompatibleProvider token tracking, error handling, and factory wiring."""

from __future__ import annotations

import httpx
import pytest

from forgeai.config import ForgeSettings
from forgeai.providers.base import LLMProviderError
from forgeai.providers.factory import create_provider
from forgeai.providers.openai_provider import OpenAICompatibleProvider


def test_factory_selects_openai_not_mock_when_configured() -> None:
    settings = ForgeSettings(
        _env_file=None,
        forgeai_provider="openai_compatible",
        forgeai_model="gpt-4o-mini",
        forgeai_judge_provider="openai_compatible",
        forgeai_judge_model="gpt-4o-mini",
        openai_api_key="sk-test-placeholder-never-printed",
    )
    agent_p = create_provider(settings, role="agent")
    judge_p = create_provider(settings, role="judge")
    assert isinstance(agent_p, OpenAICompatibleProvider)
    assert isinstance(judge_p, OpenAICompatibleProvider)
    assert agent_p.is_mock is False
    assert judge_p.is_mock is False
    assert "sk-test-placeholder" not in repr(agent_p)
    assert "sk-test-placeholder" not in repr(settings)


def test_openai_provider_tracks_token_usage_and_parses_json(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResp:
        status_code = 200
        headers: dict[str, str] = {}

        def json(self):
            return {
                "choices": [{"message": {"content": '{"status": "ok"}'}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 6, "total_tokens": 18},
            }

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            return FakeResp()

    monkeypatch.setattr(httpx, "Client", FakeClient)

    provider = OpenAICompatibleProvider(model_name="gpt-4o-mini", api_key="sk-dummy")
    parsed = provider.generate_json([{"role": "user", "content": "Return JSON"}], max_tokens=20)
    assert parsed == {"status": "ok"}
    summary = provider.get_usage_summary()
    assert summary == {
        "requests": 1,
        "prompt_tokens": 12,
        "completion_tokens": 6,
        "total_tokens": 18,
    }


def test_openai_provider_fails_fast_on_401_without_exposing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"count": 0}

    class Fake401Resp:
        status_code = 401
        headers: dict[str, str] = {}

        def json(self):
            return {"error": {"message": "Incorrect API key provided."}}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            calls["count"] += 1
            return Fake401Resp()

    monkeypatch.setattr(httpx, "Client", FakeClient)

    secret = "sk-super-secret-value-12345"
    provider = OpenAICompatibleProvider(model_name="gpt-4o-mini", api_key=secret, max_retries=2)
    with pytest.raises(LLMProviderError) as exc_info:
        provider.generate([{"role": "user", "content": "hi"}], max_tokens=5)

    assert calls["count"] == 1  # No pointless retries on 401
    assert "401" in str(exc_info.value)
    assert secret not in str(exc_info.value)


def test_openai_provider_fails_fast_on_quota_429(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"count": 0}

    class Fake429QuotaResp:
        status_code = 429
        headers: dict[str, str] = {}

        def json(self):
            return {"error": {"message": "You have no credits remaining."}}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            calls["count"] += 1
            return Fake429QuotaResp()

    monkeypatch.setattr(httpx, "Client", FakeClient)

    provider = OpenAICompatibleProvider(model_name="gpt-4o-mini", api_key="sk-dummy", max_retries=2)
    with pytest.raises(LLMProviderError, match="quota/billing"):
        provider.generate([{"role": "user", "content": "hi"}], max_tokens=5)

    assert calls["count"] == 1
