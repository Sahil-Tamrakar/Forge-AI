"""Integration tests for Generic AgentRuntime (Req 8), prompt injection defense, and SQLite repo."""

from __future__ import annotations

from pathlib import Path

from forgeai.generator.agent_generator import AgentGenerator
from forgeai.groundability.guard import GroundabilityGuard
from forgeai.ingestion.loader import DocumentIngestor
from forgeai.providers.mock_provider import DeterministicMockProvider
from forgeai.requirements.generator import RequirementsGenerator
from forgeai.retrieval.embeddings import create_embedding_backend
from forgeai.retrieval.engine import HybridRetrievalEngine
from forgeai.runtime.runner import AgentRuntime
from forgeai.schemas import IntakeSession
from forgeai.storage.repository import ForgeRepository


def test_same_generic_runtime_executes_two_unrelated_agents(
    tmp_path: Path, sample_docs_dir: Path, mock_provider: DeterministicMockProvider
) -> None:
    # Second completely unrelated corpus
    legal_dir = tmp_path / "legal_docs"
    legal_dir.mkdir()
    (legal_dir / "nda_policy.md").write_text(
        "# Mutual NDA Policy\n"
        "Confidential information remains protected for 5 years after contract termination.\n"
        "Exceptions apply only when information becomes publicly available without breach.\n",
        encoding="utf-8",
    )

    def _build_def(pid: str, brief: str, ddir: Path):
        corpus, chunks, _ = DocumentIngestor().ingest_folder(ddir)
        eng = HybridRetrievalEngine(pid, embedding_backend=create_embedding_backend("tfidf"), use_chroma=False)
        eng.index_chunks(chunks)
        g = GroundabilityGuard().evaluate_topics(pid, brief, [brief], eng)
        req = RequirementsGenerator(mock_provider).generate(pid, brief, corpus, IntakeSession(brief=brief), g)
        return AgentGenerator().generate(pid, req, corpus, g)

    def_a = _build_def("a1", "Answer vessel safety and parts CSV lookup with totals.", sample_docs_dir)
    def_b = _build_def("b1", "Answer NDA confidentiality duration questions.", legal_dir)

    rt_a = AgentRuntime(def_a, sample_docs_dir, mock_provider, embedding_backend_pref="tfidf")
    rt_b = AgentRuntime(def_b, legal_dir, mock_provider, embedding_backend_pref="tfidf")

    resp_a = rt_a.ask("When are fire drills conducted?")
    assert not resp_a.refused
    assert "Sunday" in resp_a.answer or "safety_manual.md" in resp_a.answer
    assert len(resp_a.citations) >= 1

    resp_b = rt_b.ask("How long does confidential information remain protected under NDA?")
    assert not resp_b.refused
    assert "5 years" in resp_b.answer

    # Refusal on unsupported query
    oos = rt_b.ask("What is the orbital velocity of Neptune?")
    assert oos.refused is True


def test_sqlite_repository_persists_projects_and_versions(
    tmp_path: Path, sample_docs_dir: Path, mock_provider: DeterministicMockProvider
) -> None:
    repo = ForgeRepository(tmp_path / "test.db", tmp_path / "ws")
    repo.upsert_project("p1", "Test Agent", "Brief", str(sample_docs_dir))
    corpus, chunks, _ = DocumentIngestor().ingest_folder(sample_docs_dir)
    eng = HybridRetrievalEngine("p1", embedding_backend=create_embedding_backend("tfidf"), use_chroma=False)
    eng.index_chunks(chunks)
    g = GroundabilityGuard().evaluate_topics("p1", "Brief", ["fire drills"], eng)
    req = RequirementsGenerator(mock_provider).generate("p1", "Brief", corpus, IntakeSession(brief="Brief"), g)
    agent_def = AgentGenerator().generate("p1", req, corpus, g)
    repo.save_agent_version(agent_def, approved=True)

    loaded = repo.get_latest_agent("p1")
    assert loaded is not None
    assert loaded.identity.agent_id == agent_def.identity.agent_id
    assert repo.get_dashboard_metrics()["total_projects"] == 1
