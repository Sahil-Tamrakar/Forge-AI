"""Honest Reporting and Artifact Manager producing Markdown, JSON reports, and RunManifest."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from forgeai.schemas import (
    AgentDefinition,
    CorpusSummary,
    EvaluationDatasetMetadata,
    GroundabilityReport,
    OptimizationResult,
    RequirementsSpec,
    RunManifest,
)


class ReportBuilder:
    """Generates complete, honest quality reports and run manifests."""

    @staticmethod
    def build_manifest(
        project_id: str,
        opt_result: OptimizationResult,
        dataset_meta: EvaluationDatasetMetadata,
        embedding_backend: str,
        reproduce_command: str = "",
        artifacts: dict[str, str] | None = None,
    ) -> RunManifest:
        baseline = opt_result.baseline_scorecard
        final = opt_result.final_scorecard
        return RunManifest(
            project_id=project_id,
            run_id=final.run_id,
            provider_mode=final.provider_mode,
            agent_model=final.agent_model,
            judge_model=final.judge_model,
            same_model_for_agent_and_judge=final.same_model_for_agent_and_judge,
            embedding_backend=embedding_backend,
            dataset_sha256=dataset_meta.dataset_sha256,
            total_cases=dataset_meta.total_cases,
            total_iterations=opt_result.total_iterations_run,
            baseline_score=baseline.overall_score,
            final_score=final.overall_score,
            score_improvement=round(final.overall_score - baseline.overall_score, 4),
            reproduce_command=reproduce_command,
            artifacts=artifacts or {},
            metadata={
                "stopped_reason": opt_result.stopped_reason,
                "dataset_sha256_verified": opt_result.dataset_sha256_verified,
                "best_agent_version": opt_result.best_agent_definition.identity.version,
            },
        )

    @staticmethod
    def render_markdown(
        brief: str,
        corpus: CorpusSummary,
        requirements: RequirementsSpec,
        groundability: GroundabilityReport,
        final_agent: AgentDefinition,
        dataset_meta: EvaluationDatasetMetadata,
        opt_result: OptimizationResult,
        manifest: RunManifest,
    ) -> str:
        baseline = opt_result.baseline_scorecard
        final = opt_result.final_scorecard
        delta = round(final.overall_score - baseline.overall_score, 4)
        remaining_failures = [r for r in final.results if not r.passed]

        lines: list[str] = [
            f"# ForgeAI Quality Report — {final_agent.identity.name}",
            "",
            f"> **Execution Mode:** `{manifest.provider_mode.upper()}` | "
            f"**Agent Model:** `{manifest.agent_model}` | "
            f"**Judge Model:** `{manifest.judge_model}` | "
            f"**Same Model for Agent & Judge:** `{manifest.same_model_for_agent_and_judge}`",
            "",
        ]
        if manifest.provider_mode == "mock":
            lines.extend([
                "> **HONESTY NOTICE:** This run executed with `DeterministicMockProvider` for offline verification. "
                "Mock scores validate pipeline mechanics and grounding structure, NOT real LLM reasoning quality. "
                "See Section 16 for the exact command to reproduce with a real local Ollama or OpenAI-compatible model.",
                "",
            ])

        lines.extend([
            "## 1. Original User Brief",
            brief,
            "",
            "## 2. Document Collection Summary",
            f"- **Total Documents:** {corpus.total_documents}",
            f"- **Total Chunks:** {corpus.total_chunks}",
            f"- **File Types:** `{corpus.file_types}`",
        ])
        for doc in corpus.documents:
            lines.append(
                f"  - `{doc.filename}` ({doc.file_type}, {doc.num_pages} sections/pages, {doc.num_chars} chars)"
            )

        lines.extend([
            "",
            "## 3. Generated Requirements",
            f"- **Purpose:** {requirements.purpose}",
            f"- **Intended Audience:** {requirements.intended_audience}",
            f"- **Tone:** {requirements.tone}",
            f"- **Must-Answer Topics:** {', '.join(requirements.must_answer_topics) or 'None'}",
            f"- **Must-Refuse Topics:** {len(requirements.must_refuse_topics)} explicit refusal boundary rules",
            "",
            "## 4. Unsupported Knowledge Gaps (Groundability Guard)",
            f"- **Overall Groundability Score:** `{groundability.overall_groundability_score:.2f}`",
            f"- **Supported:** {len(groundability.supported_topics)} | "
            f"**Partially Supported:** {len(groundability.partially_supported_topics)} | "
            f"**Unsupported:** {len(groundability.unsupported_topics)}",
        ])
        for cov in groundability.topics:
            lines.append(
                f"  - **{cov.topic}**: `{cov.status}` (score={cov.support_score:.2f}, docs={cov.supporting_documents})"
            )
            if cov.gap_description:
                lines.append(f"    - Gap: {cov.gap_description}")

        lines.extend([
            "",
            "## 5. Final Agent Definition",
            f"- **Agent ID:** `{final_agent.identity.agent_id}`",
            f"- **Final Version:** `v{final_agent.identity.version}`",
            f"- **Schema Version:** `{final_agent.schema_version}`",
            "",
            "## 6. Selected Retrieval Configuration",
            f"```json\n{final_agent.retrieval_config.model_dump_json(indent=2)}\n```",
            "",
            "## 7. Selected Tools & Justification",
        ])
        if final_agent.selected_tools:
            for tid in final_agent.selected_tools:
                lines.append(f"- `{tid}`: {final_agent.tool_selection_rationale.get(tid, '')}")
        else:
            lines.append("- None selected (purely document-grounded Q&A).")

        lines.extend([
            "",
            "## 8. Generated Evaluation Dataset Summary",
            f"- **Total Cases:** {dataset_meta.total_cases}",
            f"- **Category Distribution:** `{dataset_meta.category_counts}`",
            f"- **Dataset SHA-256 (Verified Immutable):** `{dataset_meta.dataset_sha256}`",
            f"- **Generation Prompts:** `{dataset_meta.prompt_files_used}`",
            "",
            "## 9. Baseline Evaluation Scorecard",
            f"- **Overall Score:** `{baseline.overall_score:.4f}` ({baseline.passed_cases}/{baseline.total_cases} passed)",
            f"- **Category Scores:** `{baseline.category_scores}`",
            f"- **Dimension Averages:** `{baseline.dimension_averages}`",
            "",
            "## 10. Iteration-by-Iteration Scorecards",
        ])
        if not opt_result.iterations:
            lines.append("- No optimization iterations required (stopped at baseline).")
        else:
            for it in opt_result.iterations:
                lines.append(
                    f"- **Iteration {it.iteration}**: `{it.score_before:.4f}` -> `{it.score_after:.4f}` "
                    f"(delta `{it.score_delta:+.4f}`) | Accepted: `{it.accepted}` | Rollback: `{it.rollback_occurred}`"
                )
                lines.append(f"  - Changed: {it.what_changed}")
                lines.append(f"  - Rationale: {it.why_changed}")

        lines.extend([
            "",
            "## 11. Failure Classifications",
            f"- **Baseline Failure Breakdown:** `{baseline.failure_breakdown}`",
            f"- **Final Failure Breakdown:** `{final.failure_breakdown}`",
            "",
            "## 12. All Optimization Changes",
            f"- **Total Iterations Run (Hard Max 3):** {opt_result.total_iterations_run}",
            f"- **Stop Reason:** `{opt_result.stopped_reason}`",
            "",
            "## 13. Final Evaluation Results",
            f"- **Final Overall Score:** `{final.overall_score:.4f}` ({final.passed_cases}/{final.total_cases} passed)",
            f"- **Net Score Improvement:** `{delta:+.4f}`",
            f"- **Final Category Scores:** `{final.category_scores}`",
            "",
            "## 14. Remaining Failures",
        ])
        if not remaining_failures:
            lines.append("- None (all evaluation cases passed).")
        else:
            for rf in remaining_failures:
                lines.append(f"- `{rf.case_id}` ({rf.category}) [{rf.failure_category}]: {rf.question}")
                lines.append(f"  - Reason: {rf.reason}")

        lines.extend([
            "",
            "## 15. Known Limitations",
            "- Automated LLM-as-a-judge is never perfectly objective; deterministic citation/fact checks and order-invariance checks mitigate but do not eliminate rubric subjectivity.",
            f"- Same model used for answering and judging: `{manifest.same_model_for_agent_and_judge}`. Configuring an independent `FORGEAI_JUDGE_MODEL` is recommended in production.",
            "- Offline TF-IDF/BM25 embeddings trade deep semantic paraphrase recall for zero-network determinism unless SentenceTransformers weights are locally cached.",
            "",
            "## 16. Deployment & Execution Information",
            f"- **Embedding Backend:** `{manifest.embedding_backend}`",
            f"- **Reproduce Command:** `{manifest.reproduce_command or 'forgeai run-pipeline ...'}`",
            "",
            "## Appendix: Individual Test Results",
            "",
            "| Case ID | Category | Score | Passed | Failure Cat | Order Delta |",
            "| :--- | :--- | :---: | :---: | :--- | :---: |",
        ])
        for r in final.results:
            od = f"{r.order_invariance_delta:.3f}" if r.order_invariance_delta is not None else "-"
            lines.append(
                f"| `{r.case_id}` | {r.category} | {r.score:.3f} | {r.passed} | {r.failure_category or '-'} | {od} |"
            )

        return "\n".join(lines) + "\n"

    @classmethod
    def save_all(
        cls,
        output_dir: Path,
        brief: str,
        corpus: CorpusSummary,
        requirements: RequirementsSpec,
        groundability: GroundabilityReport,
        final_agent: AgentDefinition,
        dataset_meta: EvaluationDatasetMetadata,
        opt_result: OptimizationResult,
        embedding_backend: str,
        reproduce_command: str = "",
    ) -> dict[str, Path]:
        output_dir.mkdir(parents=True, exist_ok=True)

        baseline_path = output_dir / "baseline_scorecard.json"
        final_score_path = output_dir / "final_scorecard.json"
        ground_path = output_dir / "groundability_report.json"
        agent_path = output_dir / "agent_definition.json"
        report_md_path = output_dir / "final_report.md"
        report_json_path = output_dir / "final_report.json"
        manifest_path = output_dir / "run_manifest.json"

        baseline_path.write_text(
            opt_result.baseline_scorecard.model_dump_json(indent=2), encoding="utf-8"
        )
        final_score_path.write_text(
            opt_result.final_scorecard.model_dump_json(indent=2), encoding="utf-8"
        )
        ground_path.write_text(
            groundability.model_dump_json(indent=2), encoding="utf-8"
        )
        agent_path.write_text(final_agent.model_dump_json(indent=2), encoding="utf-8")

        artifacts_map = {
            "requirements_json": "requirements.json",
            "requirements_md": "requirements.md",
            "groundability_report": "groundability_report.json",
            "agent_definition": "agent_definition.json",
            "evaluation_dataset": "evaluation_dataset.jsonl",
            "evaluation_generation_metadata": "evaluation_generation_metadata.json",
            "iteration_logs": "iteration_logs.jsonl",
            "baseline_scorecard": "baseline_scorecard.json",
            "final_scorecard": "final_scorecard.json",
            "final_report_md": "final_report.md",
            "final_report_json": "final_report.json",
            "run_manifest": "run_manifest.json",
        }
        manifest = cls.build_manifest(
            project_id=final_agent.project_id,
            opt_result=opt_result,
            dataset_meta=dataset_meta,
            embedding_backend=embedding_backend,
            reproduce_command=reproduce_command,
            artifacts=artifacts_map,
        )
        md_text = cls.render_markdown(
            brief=brief,
            corpus=corpus,
            requirements=requirements,
            groundability=groundability,
            final_agent=final_agent,
            dataset_meta=dataset_meta,
            opt_result=opt_result,
            manifest=manifest,
        )
        report_md_path.write_text(md_text, encoding="utf-8")
        manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

        report_json_payload: dict[str, Any] = {
            "manifest": manifest.model_dump(),
            "brief": brief,
            "corpus": corpus.model_dump(),
            "requirements": requirements.model_dump(),
            "groundability": groundability.model_dump(),
            "final_agent_definition": final_agent.model_dump(),
            "dataset_metadata": dataset_meta.model_dump(),
            "baseline_scorecard": opt_result.baseline_scorecard.model_dump(),
            "iterations": [it.model_dump() for it in opt_result.iterations],
            "final_scorecard": opt_result.final_scorecard.model_dump(),
        }
        report_json_path.write_text(
            json.dumps(report_json_payload, indent=2), encoding="utf-8"
        )

        return {
            "baseline_scorecard": baseline_path,
            "final_scorecard": final_score_path,
            "groundability_report": ground_path,
            "agent_definition": agent_path,
            "final_report_md": report_md_path,
            "final_report_json": report_json_path,
            "run_manifest": manifest_path,
        }
