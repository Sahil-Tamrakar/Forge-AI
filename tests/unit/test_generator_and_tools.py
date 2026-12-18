"""Unit tests for Agent Generator (Req 3) and Tool Registry (Part 6)."""

from __future__ import annotations

from pathlib import Path
import pytest

from forgeai.generator.agent_generator import AgentGenerator
from forgeai.groundability.guard import GroundabilityGuard
from forgeai.ingestion.loader import DocumentIngestor
from forgeai.providers.mock_provider import DeterministicMockProvider
from forgeai.requirements.generator import RequirementsGenerator
from forgeai.retrieval.embeddings import create_embedding_backend
from forgeai.retrieval.engine import HybridRetrievalEngine
from forgeai.schemas import IntakeSession
from forgeai.tools.implementations import ToolExecutionError, calculator, csv_lookup, current_date
from forgeai.tools.registry import TOOL_REGISTRY, ToolDispatcher


def test_tool_registry_has_exact_four_tools() -> None:
    assert set(TOOL_REGISTRY.keys()) == {
        "csv_lookup",
        "calculator",
        "public_http_api",
        "current_date",
    }


def test_calculator_safe_ast_blocks_arbitrary_code() -> None:
    assert calculator("12 * 45 + 10% of 100")["result"] == 550
    with pytest.raises(ToolExecutionError):
        calculator("__import__('os').system('echo hacked')")


def test_csv_lookup_blocks_path_traversal(sample_docs_dir: Path) -> None:
    res = csv_lookup(sample_docs_dir, query="PX-200")
    assert res["total_matches"] >= 1
    with pytest.raises(ToolExecutionError):
        csv_lookup(sample_docs_dir, filename="../../etc/passwd")


def test_current_date_returns_valid_date() -> None:
    out = current_date("UTC")
    assert len(out["date"]) == 10
    assert out["timezone"] == "UTC"


def test_agent_generator_tailors_tools_and_retrieval_per_brief(
    sample_docs_dir: Path, mock_provider: DeterministicMockProvider
) -> None:
    corpus, chunks, _ = DocumentIngestor().ingest_folder(sample_docs_dir)
    engine = HybridRetrievalEngine("gen_test", embedding_backend=create_embedding_backend("tfidf"), use_chroma=False)
    engine.index_chunks(chunks)
    guard = GroundabilityGuard()
    req_gen = RequirementsGenerator(mock_provider)
    agent_gen = AgentGenerator()

    # Brief 1: Safety policy only (no CSV/calc/weather/date tools needed)
    brief1 = "Answer safety manual questions about fire drills and lifejackets only."
    g1 = guard.evaluate_topics("p1", brief1, ["fire drills", "lifejackets"], engine)
    r1 = req_gen.generate("p1", brief1, corpus, IntakeSession(brief=brief1), g1)
    a1 = agent_gen.generate("p1", r1, corpus, g1)

    assert "public_http_api" not in a1.selected_tools
    assert "calculator" not in a1.selected_tools
    assert "csv_lookup" not in a1.selected_tools

    # Brief 2: Parts procurement + total cost calculations
    brief2 = "Help staff lookup spare parts in the CSV catalogue and calculate purchase totals."
    g2 = guard.evaluate_topics("p2", brief2, ["Bilge Pump PX-200", "Seal Kit SK-99"], engine)
    r2 = req_gen.generate("p2", brief2, corpus, IntakeSession(brief=brief2), g2)
    a2 = agent_gen.generate("p2", r2, corpus, g2)

    assert "csv_lookup" in a2.selected_tools
    assert "calculator" in a2.selected_tools
    assert "public_http_api" not in a2.selected_tools
    assert a1.identity.agent_id != a2.identity.agent_id

    # Dispatcher enforces unselected tool block
    dispatcher = ToolDispatcher(a1.selected_tools, sample_docs_dir)
    blocked = dispatcher.execute("calculator", {"expression": "2+2"})
    assert blocked.success is False
    assert "NOT authorized" in blocked.error
