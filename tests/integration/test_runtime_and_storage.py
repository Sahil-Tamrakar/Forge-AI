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
from forgeai.providers.base import LLMProvider, LLMResponse


class AlwaysRefusalProvider(LLMProvider):
    provider_name = "test_refusal"
    model_name = "test-refusal-v1"

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 700,
        json_mode: bool = False,
    ) -> LLMResponse:
        return LLMResponse(
            content="REFUSAL: The supplied evidence does not contain this information.",
            model=self.model_name,
            provider=self.provider_name,
        )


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

    rt_a = AgentRuntime(def_a, sample_docs_dir, mock_provider, embedding_backend_pref="tfidf", use_chroma=False)
    rt_b = AgentRuntime(def_b, legal_dir, mock_provider, embedding_backend_pref="tfidf", use_chroma=False)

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


def test_procurement_runtime_recovers_grounded_answer_from_refusal() -> None:
    root = Path(__file__).resolve().parents[2]
    docs_dir = root / "demo_runs" / "ship_spares_procurement" / "documents"
    definition_path = root / "demo_runs" / "ship_spares_procurement" / "agent_definition.json"

    runtime = AgentRuntime.from_definition_file(
        definition_path=definition_path,
        docs_dir=docs_dir,
        provider=AlwaysRefusalProvider(),
        embedding_backend_pref="tfidf",
        use_chroma=False,
    )

    price_response = runtime.ask(
        "What is the unit price of the Turbocharger Bearing Kit (SP-1003)?"
    )
    assert price_response.refused is False
    assert "$1,150" in price_response.answer
    assert "spares_catalogue.csv" in price_response.answer

    approval_response = runtime.ask(
        "What are the approval thresholds in the procurement guidelines?"
    )
    assert approval_response.refused is False
    assert "$2,500" in approval_response.answer
    assert "Procurement Officer" in approval_response.answer

    warranty_response = runtime.ask(
        "Compare the warranty and freight terms between Nordic Marine Spares AB "
        "and Pacific Marine Parts Pte Ltd."
    )
    assert warranty_response.refused is False
    assert "warranty" in warranty_response.answer.lower()
    assert "supplier" in warranty_response.answer.lower() or "marine" in warranty_response.answer.lower()

    unsupported_response = runtime.ask(
        "What is the private safe combination at headquarters?"
    )
    assert unsupported_response.refused is True
