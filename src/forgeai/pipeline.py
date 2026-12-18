"""End-to-end ForgeAI Factory Pipeline Orchestrator."""

from __future__ import annotations

import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from forgeai.config import ForgeSettings, get_settings
from forgeai.evaluation.dataset_generator import EvaluationDatasetGenerator
from forgeai.evaluation.runner import EvaluationRunner
from forgeai.generator.agent_generator import AgentGenerator
from forgeai.groundability.guard import GroundabilityGuard
from forgeai.ingestion.loader import DocumentIngestor
from forgeai.intake.interviewer import IntakeInterviewer, extract_candidate_topics
from forgeai.judge.automated_judge import AutomatedJudge
from forgeai.optimizer.critic_optimizer import CriticOptimizer
from forgeai.providers.base import LLMProvider
from forgeai.providers.factory import create_provider
from forgeai.reporting.report_builder import ReportBuilder
from forgeai.requirements.generator import RequirementsGenerator
from forgeai.retrieval.embeddings import create_embedding_backend
from forgeai.retrieval.engine import HybridRetrievalEngine
from forgeai.runtime.runner import AgentRuntime
from forgeai.schemas import (
    AgentDefinition,
    ClarificationAnswer,
    ClarificationQuestion,
    CorpusSummary,
    DocumentChunk,
    EvaluationCase,
    EvaluationDatasetMetadata,
    GroundabilityReport,
    IntakeSession,
    OptimizationResult,
    RequirementsSpec,
)
from forgeai.storage.repository import ForgeRepository


@dataclass
class DesignStageOutput:
    project_id: str
    project_dir: Path
    docs_dir: Path
    corpus: CorpusSummary
    chunks: list[DocumentChunk]
    intake: IntakeSession
    groundability: GroundabilityReport
    requirements: RequirementsSpec
    agent_definition: AgentDefinition
    retrieval_engine: HybridRetrievalEngine
    embedding_backend_name: str


class ForgePipeline:
    """Coordinates all 14 ForgeAI modules end-to-end without domain hardcoding."""

    def __init__(
        self,
        settings: ForgeSettings | None = None,
        agent_provider: LLMProvider | None = None,
        judge_provider: LLMProvider | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.agent_provider = agent_provider or create_provider(self.settings, role="agent")
        self.judge_provider = judge_provider or create_provider(self.settings, role="judge")
        self.repo = ForgeRepository(
            db_path=self.settings.forgeai_db_path,
            workspace_dir=self.settings.forgeai_workspace_dir,
        )

    def inspect_and_intake(
        self,
        project_id: str,
        brief: str,
        docs_dir: Path,
        answers_callback: Callable[[list[ClarificationQuestion]], list[ClarificationAnswer]] | None = None,
        pre_supplied_answers: dict[str, str] | None = None,
    ) -> tuple[CorpusSummary, list[DocumentChunk], HybridRetrievalEngine, IntakeSession, str]:
        docs_path = Path(docs_dir).resolve()
        ingestor = DocumentIngestor()
        corpus, chunks, _ = ingestor.ingest_folder(docs_path)

        emb = create_embedding_backend(
            self.settings.forgeai_embedding_backend,
            model_name=self.settings.forgeai_embedding_model,
        )
        pdir = self.repo.upsert_project(
            project_id=project_id,
            name=project_id,
            brief=brief,
            docs_dir=str(docs_path),
            status="ingested",
        )
        engine = HybridRetrievalEngine(
            collection_name=f"{project_id}_grounding",
            persist_dir=pdir / "chroma_grounding",
            embedding_backend=emb,
            use_chroma=(self.settings.forgeai_vector_store == "chromadb"),
        )
        engine.index_chunks(chunks)

        interviewer = IntakeInterviewer(
            provider=self.agent_provider,
            max_questions=self.settings.effective_max_clarification_questions,
        )
        intake = interviewer.run_session(
            brief=brief,
            corpus=corpus,
            answers_callback=answers_callback,
            pre_supplied_answers=pre_supplied_answers,
        )
        return corpus, chunks, engine, intake, emb.backend_name

    def design_agent(
        self,
        project_id: str,
        brief: str,
        docs_dir: Path,
        corpus: CorpusSummary,
        chunks: list[DocumentChunk],
        retrieval_engine: HybridRetrievalEngine,
        intake: IntakeSession,
        embedding_backend_name: str,
        extra_topics: list[str] | None = None,
    ) -> DesignStageOutput:
        pdir = self.repo.get_project_dir(project_id)
        topics = extra_topics or extract_candidate_topics(brief)

        guard = GroundabilityGuard()
        groundability = guard.evaluate_topics(
            project_id=project_id,
            brief=brief,
            topics=topics,
            retrieval_engine=retrieval_engine,
        )
        self.repo.save_json_artifact(project_id, "groundability_report.json", groundability)

        req_gen = RequirementsGenerator(provider=self.agent_provider)
        requirements = req_gen.generate(
            project_id=project_id,
            brief=brief,
            corpus=corpus,
            intake=intake,
            groundability=groundability,
        )
        RequirementsGenerator.save_artifacts(requirements, pdir)
        self.repo.upsert_project(
            project_id=project_id,
            name=requirements.assistant_name,
            brief=brief,
            docs_dir=str(Path(docs_dir).resolve()),
            status="requirements_ready",
        )

        agent_gen = AgentGenerator()
        agent_def = agent_gen.generate(
            project_id=project_id,
            requirements=requirements,
            corpus=corpus,
            groundability=groundability,
            embedding_model=self.settings.forgeai_embedding_model,
        )
        self.repo.save_agent_version(agent_def, approved=False)
        self.repo.update_project_status(project_id, "agent_generated")

        return DesignStageOutput(
            project_id=project_id,
            project_dir=pdir,
            docs_dir=Path(docs_dir).resolve(),
            corpus=corpus,
            chunks=chunks,
            intake=intake,
            groundability=groundability,
            requirements=requirements,
            agent_definition=agent_def,
            retrieval_engine=retrieval_engine,
            embedding_backend_name=embedding_backend_name,
        )

    def generate_eval_dataset(
        self,
        design: DesignStageOutput,
    ) -> tuple[list[EvaluationCase], EvaluationDatasetMetadata]:
        eval_gen = EvaluationDatasetGenerator(
            provider=self.agent_provider,
            min_cases=self.settings.effective_min_eval_cases,
        )
        cases, meta = eval_gen.generate(
            project_id=design.project_id,
            brief=design.requirements.brief,
            corpus=design.corpus,
            chunks=design.chunks,
            retrieval_engine=design.retrieval_engine,
        )
        EvaluationDatasetGenerator.save_dataset(cases, meta, design.project_dir)
        self.repo.update_project_status(design.project_id, "eval_dataset_ready")
        return cases, meta

    def evaluate_and_optimize(
        self,
        design: DesignStageOutput,
        cases: list[EvaluationCase],
        dataset_meta: EvaluationDatasetMetadata,
        reproduce_command: str = "",
        export_dir: Path | None = None,
    ) -> OptimizationResult:
        runtime = AgentRuntime(
            definition=design.agent_definition,
            docs_dir=design.docs_dir,
            provider=self.agent_provider,
            persist_index_dir=design.project_dir / "chroma_runtime",
            embedding_backend_pref=self.settings.forgeai_embedding_backend,
            use_chroma=(self.settings.forgeai_vector_store == "chromadb"),
        )
        judge = AutomatedJudge(provider=self.judge_provider)
        eval_runner = EvaluationRunner(judge=judge)
        optimizer = CriticOptimizer(
            critic_provider=self.agent_provider,
            eval_runner=eval_runner,
            max_iterations=self.settings.effective_max_optimization_iterations,
        )

        def _on_iter(log, cand_scorecard):
            self.repo.save_evaluation_run(cand_scorecard)
            self.repo.save_iteration_log(design.project_id, log)

        opt_result = optimizer.optimize(
            initial_definition=design.agent_definition,
            runtime=runtime,
            cases=cases,
            expected_dataset_sha256=dataset_meta.dataset_sha256,
            on_iteration_complete=_on_iter,
        )
        self.repo.save_evaluation_run(opt_result.baseline_scorecard)
        self.repo.save_agent_version(opt_result.best_agent_definition, approved=True)
        CriticOptimizer.save_iteration_logs(opt_result.iterations, design.project_dir)

        ReportBuilder.save_all(
            output_dir=design.project_dir,
            brief=design.requirements.brief,
            corpus=design.corpus,
            requirements=design.requirements,
            groundability=design.groundability,
            final_agent=opt_result.best_agent_definition,
            dataset_meta=dataset_meta,
            opt_result=opt_result,
            embedding_backend=design.embedding_backend_name,
            reproduce_command=reproduce_command,
        )
        self.repo.update_project_status(design.project_id, "completed")

        if export_dir is not None:
            self.export_bundle(design, export_dir)

        return opt_result

    def run_full_pipeline(
        self,
        brief: str,
        docs_dir: Path,
        project_id: str | None = None,
        pre_supplied_answers: dict[str, str] | None = None,
        answers_callback: Callable[[list[ClarificationQuestion]], list[ClarificationAnswer]] | None = None,
        reproduce_command: str = "",
        export_dir: Path | None = None,
    ) -> tuple[DesignStageOutput, list[EvaluationCase], EvaluationDatasetMetadata, OptimizationResult]:
        pid = project_id or f"proj_{uuid.uuid4().hex[:8]}"
        corpus, chunks, engine, intake, emb_name = self.inspect_and_intake(
            project_id=pid,
            brief=brief,
            docs_dir=docs_dir,
            answers_callback=answers_callback,
            pre_supplied_answers=pre_supplied_answers,
        )
        design = self.design_agent(
            project_id=pid,
            brief=brief,
            docs_dir=docs_dir,
            corpus=corpus,
            chunks=chunks,
            retrieval_engine=engine,
            intake=intake,
            embedding_backend_name=emb_name,
        )
        cases, meta = self.generate_eval_dataset(design)
        opt_result = self.evaluate_and_optimize(
            design=design,
            cases=cases,
            dataset_meta=meta,
            reproduce_command=reproduce_command,
            export_dir=export_dir,
        )
        return design, cases, meta, opt_result

    @staticmethod
    def export_bundle(design: DesignStageOutput, export_dir: Path) -> None:
        export_dir = Path(export_dir)
        export_dir.mkdir(parents=True, exist_ok=True)
        (export_dir / "brief.md").write_text(design.requirements.brief + "\n", encoding="utf-8")

        target_docs = export_dir / "documents"
        if design.docs_dir.resolve() != target_docs.resolve():
            if target_docs.exists():
                shutil.rmtree(target_docs)
            shutil.copytree(design.docs_dir, target_docs)

        artifact_names = [
            "requirements.json",
            "requirements.md",
            "groundability_report.json",
            "agent_definition.json",
            "evaluation_dataset.jsonl",
            "evaluation_generation_metadata.json",
            "iteration_logs.jsonl",
            "baseline_scorecard.json",
            "final_scorecard.json",
            "final_report.md",
            "final_report.json",
            "run_manifest.json",
        ]
        for fname in artifact_names:
            src = design.project_dir / fname
            if src.exists():
                shutil.copy2(src, export_dir / fname)
