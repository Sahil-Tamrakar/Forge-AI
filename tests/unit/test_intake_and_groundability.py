"""Unit tests for Intake Interviewer (Req 1) and Groundability Guard (Req 2)."""

from __future__ import annotations

from pathlib import Path

from forgeai.groundability.guard import GroundabilityGuard
from forgeai.ingestion.loader import DocumentIngestor
from forgeai.intake.interviewer import IntakeInterviewer
from forgeai.providers.mock_provider import DeterministicMockProvider
from forgeai.retrieval.embeddings import create_embedding_backend
from forgeai.retrieval.engine import HybridRetrievalEngine


def test_intake_never_exceeds_five_questions(sample_docs_dir: Path, mock_provider: DeterministicMockProvider) -> None:
    corpus, _, _ = DocumentIngestor().ingest_folder(sample_docs_dir)
    interviewer = IntakeInterviewer(provider=mock_provider, max_questions=10)
    assert interviewer.max_questions == 5
    session = interviewer.run_session(
        brief="Answer equipment questions from the supplied documents.",
        corpus=corpus,
    )
    assert len(session.questions) <= 5


def test_groundability_separates_supported_and_unsupported_topics(sample_docs_dir: Path) -> None:
    _, chunks, _ = DocumentIngestor().ingest_folder(sample_docs_dir)
    engine = HybridRetrievalEngine(
        "test_ground",
        embedding_backend=create_embedding_backend("tfidf"),
        use_chroma=False,
    )
    engine.index_chunks(chunks)

    guard = GroundabilityGuard()
    report = guard.evaluate_topics(
        project_id="test_proj",
        brief="Answer lifejacket mooring safety, bilge pump PX-200 specs, and corporate stock option taxation.",
        topics=[
            "lifejacket mooring operations",
            "bilge pump PX-200 pressure",
            "cryptocurrency payroll tax withholding",
        ],
        retrieval_engine=engine,
    )

    by_topic = {t.topic: t for t in report.topics}
    assert by_topic["lifejacket mooring operations"].status in {"supported", "partially_supported"}
    assert len(by_topic["lifejacket mooring operations"].evidence_refs) >= 1
    assert by_topic["cryptocurrency payroll tax withholding"].status == "unsupported"
    assert by_topic["cryptocurrency payroll tax withholding"].evidence_refs == []
    assert any("cryptocurrency" in b.lower() for b in report.recommended_refusal_boundaries)
