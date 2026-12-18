"""Small real OpenAI connection test verifying .env loading, non-mock provider selection, and token usage."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from forgeai.config import get_settings
from forgeai.providers.factory import create_provider


def main() -> None:
    settings = get_settings()
    agent_provider = create_provider(settings, role="agent")
    judge_provider = create_provider(settings, role="judge")

    assert not agent_provider.is_mock, "Mock provider must not be used when OpenAI is configured!"
    assert not judge_provider.is_mock, "Mock provider must not be used for judge!"

    print(f"Loaded .env -> provider={settings.forgeai_provider}, model={settings.forgeai_model}")
    print(f"Judge config -> provider={settings.effective_judge_provider}, model={settings.effective_judge_model}")
    print(f"Retrieval vector store -> {settings.forgeai_vector_store}")
    print(f"API key loaded -> {bool(settings.openai_api_key)} (hidden)")
    print(f"Agent provider class -> {type(agent_provider).__name__} (is_mock={agent_provider.is_mock})")
    print(f"Judge provider class -> {type(judge_provider).__name__} (is_mock={judge_provider.is_mock})")

    json_result = agent_provider.generate_json(
        messages=[
            {"role": "system", "content": "Return valid JSON only."},
            {"role": "user", "content": 'Return {"status": "connected", "service": "openai"}'},
        ],
        temperature=0.0,
        max_tokens=40,
    )
    judge_resp = judge_provider.generate(
        messages=[{"role": "user", "content": "Reply with exactly: OK"}],
        temperature=0.0,
        max_tokens=10,
    )

    print(f"Agent JSON test response -> {json_result}")
    print(f"Agent token usage -> {agent_provider.get_usage_summary()}")
    print(f"Judge text test response -> {judge_resp.content.strip()!r}")
    print(f"Judge token usage -> {judge_provider.get_usage_summary()}")


if __name__ == "__main__":
    main()
