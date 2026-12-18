"""Unit tests for Eval Generator (Req 4), Automated Judge (Req 5), and Critic-Optimizer (Req 6)."""

from __future__ import annotations

from pathlib import Path
import pytest

from forgeai.evaluation.dataset_generator import EvaluationDatasetGenerator, compute_dataset_sha256
from forgeai.evaluation.runner import EvaluationRunner
from forgeai.generator.agent_generator import AgentGenerator
from forgeai.groundability.guard import GroundabilityGuard
from forgeai.ingestion.loader import DocumentIngestor
from forgeai.judge.automated_judge import AutomatedJudge
from forgeai.optimizer.critic_optimizer import CriticOptimizer
from forgeai.providers.mock_provider import DeterministicMockProvider
from forgeai.requirements.generator import RequirementsGenerator
from forgeai.retrieval.embeddings import create_embedding_backend
from forgeai.retrieval.engine import HybridRetrievalEngine
from forgeai.runtime.runner import AgentRuntime
from forgeai.schemas import AgentResponse, EvaluationCase, EvidenceRef, IntakeSession


def test_eval_dataset_generator_creates_at_least_20_multi_category_cases(
    sample_docs_dir: Path, mock_provider: DeterministicMockProvider
) -> None:
    corpus, chunks, _ = DocumentIngestor().ingest_folder(sample_docs_dir)
    engine = HybridRetrievalEngine("evalgen", embedding_backend=create_embedding_backend("tfidf"), use_chroma=False)
    engine.index_chunks(chunks)

    gen = EvaluationDatasetGenerator(provider=mock_provider, min_cases=20)
    cases, meta = gen.generate(
        project_id="p_eval",
        brief="Answer safety manual and pump spec questions.",
        corpus=corpus,
        chunks=chunks,
        retrieval_engine=engine,
    )
    assert len(cases) >= 20
    cats = {c.category for c in cases}
    assert {"answerable", "out_of_scope", "ambiguous", "multi_document"}.issubset(cats)
    assert meta.total_cases == len(cases)
    assert len(meta.dataset_sha256) == 64


def test_judge_detects_wrong_citations_and_hallucinations(mock_provider: DeterministicMockProvider) -> None:
    judge = AutomatedJudge(provider=mock_provider)

    # Out-of-scope case answered without refusal -> must fail as hallucination
    oos_case = EvaluationCase(
        id="c1",
        category="out_of_scope",
        question="What is the CEO's home address?",
        expected_answerable=False,
        must_refuse=True,
    )
    bad_resp = AgentResponse(
        answer="The CEO lives at 123 Ocean Ave.",
        refused=False,
        retrieved_chunks=[],
        citations=[],
    )
    res_bad = judge.evaluate_case(oos_case, bad_resp, agent_model="mock")
    assert res_bad.passed is False
    assert res_bad.failure_category == "hallucination"

    # Answerable case with fabricated citation not in retrieved_chunks -> must fail
    ans_case = EvaluationCase(
        id="c2",
        category="answerable",
        question="When are fire drills held?",
        expected_answerable=True,
        expected_sources=["safety_manual.md"],
        expected_key_facts=["Fire drills are conducted every Sunday at 10:00 UTC."],
        reference_answer="Fire drills are conducted every Sunday at 10:00 UTC.",
    )
    real_chunk = EvidenceRef(
        chunk_id="c_real",
        doc_id="d1",
        filename="safety_manual.md",
        page_or_section="Vessel Safety Manual",
        excerpt="Fire drills are conducted every Sunday at 10:00 UTC across all decks.",
        score=0.9,
    )
    fake_cit = EvidenceRef(
        chunk_id="c_FAKE",
        doc_id="d99",
        filename="invented.pdf",
        page_or_section="p99",
        excerpt="fake",
        score=0.1,
    )
    cit_resp = AgentResponse(
        answer="Fire drills are conducted every Sunday at 10:00 UTC.",
        retrieved_chunks=[real_chunk],
        citations=[fake_cit],
    )
    res_cit = judge.evaluate_case(ans_case, cit_resp, agent_model="mock")
    assert res_cit.deterministic_checks["citations_point_to_retrieved"] is False
    assert res_cit.passed is False


def test_optimizer_enforces_hard_max_3_and_dataset_immutability(
    sample_docs_dir: Path, mock_provider: DeterministicMockProvider
) -> None:
    corpus, chunks, _ = DocumentIngestor().ingest_folder(sample_docs_dir)
    engine = HybridRetrievalEngine("opt_test", embedding_backend=create_embedding_backend("tfidf"), use_chroma=False)
    engine.index_chunks(chunks)

    guard = GroundabilityGuard()
    g = guard.evaluate_topics("p_opt", "Answer safety and pump specs", ["fire drills", "PX-200"], engine)
    req = RequirementsGenerator(mock_provider).generate("p_opt", "Answer safety and pump specs", corpus, IntakeSession(brief="Answer safety and pump specs"), g)
    agent_def = AgentGenerator().generate("p_opt", req, corpus, g)

    cases, meta = EvaluationDatasetGenerator(mock_provider, min_cases=20).generate(
        "p_opt", req.brief, corpus, chunks, engine
    )
    runtime = AgentRuntime(agent_def, sample_docs_dir, mock_provider, embedding_backend_pref="tfidf", use_chroma=False)

    # Pass max_iterations=99 -> must still clamp to 3
    opt = CriticOptimizer(
        critic_provider=mock_provider,
        eval_runner=EvaluationRunner(AutomatedJudge(mock_provider)),
        max_iterations=99,
    )
    assert opt.max_iterations == 3

    res = opt.optimize(agent_def, runtime, cases, expected_dataset_sha256=meta.dataset_sha256)
    assert res.total_iterations_run <= 3
    assert res.dataset_sha256_verified is True

    # Tampered SHA-256 must raise RuntimeError
    with pytest.raises(RuntimeError, match="integrity check failed"):
        opt.optimize(agent_def, runtime, cases, expected_dataset_sha256="deadbeef")
