"""Shared pytest fixtures for ForgeAI unit, integration, and e2e tests."""

from __future__ import annotations

from pathlib import Path
import pandas as pd
import pytest

from forgeai.config import ForgeSettings
from forgeai.providers.mock_provider import DeterministicMockProvider


@pytest.fixture
def mock_provider() -> DeterministicMockProvider:
    return DeterministicMockProvider()


@pytest.fixture
def sample_docs_dir(tmp_path: Path) -> Path:
    docs = tmp_path / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "safety_manual.md").write_text(
        "# Vessel Safety Manual\n"
        "All crew members must wear certified lifejackets during deck mooring operations.\n"
        "Fire drills are conducted every Sunday at 10:00 UTC across all decks.\n"
        "Emergency muster station Alpha is located on the starboard bridge wing.\n",
        encoding="utf-8",
    )
    (docs / "equipment_specs.txt").write_text(
        "# Pump & Valve Specifications\n"
        "Model PX-200 bilge pump delivers 45 cubic meters per hour at 3.2 bar pressure.\n"
        "Replacement seal kit SK-99 costs 140 USD and requires inspection every 500 operating hours.\n",
        encoding="utf-8",
    )
    pd.DataFrame(
        [
            {"part_id": "PX-200", "name": "Bilge Pump", "stock": 5, "unit_price_usd": 1200},
            {"part_id": "SK-99", "name": "Seal Kit", "stock": 20, "unit_price_usd": 140},
        ]
    ).to_csv(docs / "parts.csv", index=False)
    return docs


@pytest.fixture
def test_settings(tmp_path: Path) -> ForgeSettings:
    ws = tmp_path / "workspace"
    return ForgeSettings(
        forgeai_provider="mock",
        forgeai_model="deterministic-mock-v1",
        forgeai_judge_provider="mock",
        forgeai_judge_model="deterministic-mock-v1",
        forgeai_embedding_backend="tfidf",
        forgeai_vector_store="numpy",
        forgeai_workspace_dir=ws,
        forgeai_db_path=ws / "forgeai.db",
    )
