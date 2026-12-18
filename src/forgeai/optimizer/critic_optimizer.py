"""Bounded Critic-Optimizer Loop (Hard Maximum of 3 Optimization Iterations)."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Callable

from forgeai.config import HARD_MAX_OPTIMIZATION_ITERATIONS
from forgeai.evaluation.dataset_generator import compute_dataset_sha256
from forgeai.evaluation.runner import EvaluationRunner
from forgeai.prompts_loader import load_prompt
from forgeai.providers.base import LLMProvider
from forgeai.runtime.runner import AgentRuntime
from forgeai.schemas import (
    AgentDefinition,
    EvaluationCase,
    EvaluationScorecard,
    FailureDiagnosis,
    IterationLog,
    JudgeResult,
    OptimizationResult,
    TargetedChange,
)


class FailureClassifier:
    """Classifies failed evaluations into the 4 required categories with structured diagnosis."""

    def diagnose(self, failed_results: list[JudgeResult]) -> list[FailureDiagnosis]:
        diagnoses: list[FailureDiagnosis] = []
        for res in failed_results:
            cat = res.failure_category or "prompt_defect"
            if cat == "retrieval_miss":
                what = f"Required source evidence was missed or ranked below top-k for {res.case_id}."
                why = "Retrieval parameters (top_k, query_rewriting, similarity_threshold, or hybrid weight) failed to surface expected document chunks."
                target = "retrieval_config"
            elif cat == "wrong_refusal":
                what = f"Agent incorrectly refused an answerable question in {res.case_id}."
                why = "Refusal threshold or prompt conservatism caused the agent to abstain even though evidence existed."
                target = "retrieval_config"
            elif cat == "hallucination":
                what = f"Agent made unsupported claims or failed to refuse out-of-scope query in {res.case_id}."
                why = "Grounding enforcement or citation verification was insufficient to prevent unsupported generation."
                target = "system_prompt"
            else:
                what = f"Response did not meet citation, completeness, or clarification contract in {res.case_id}."
                why = "System prompt or output contract lacked explicit formatting/synthesis instructions."
                target = "system_prompt"

            diagnoses.append(
                FailureDiagnosis(
                    case_id=res.case_id,
                    failure_category=cat,
                    what_failed=what,
                    why_failed=why,
                    supporting_evidence=res.reason,
                    target_component=target,
                )
            )
        return diagnoses


class CriticOptimizer:
    """Executes Baseline -> up to 3 bounded targeted iterations with regression rollback."""

    def __init__(
        self,
        critic_provider: LLMProvider,
        eval_runner: EvaluationRunner,
        max_iterations: int = HARD_MAX_OPTIMIZATION_ITERATIONS,
    ) -> None:
        self.critic_provider = critic_provider
        self.eval_runner = eval_runner
        # Enforce hard limit in code: NEVER exceed 3
        self.max_iterations = min(max(0, max_iterations), HARD_MAX_OPTIMIZATION_ITERATIONS)
        self.classifier = FailureClassifier()

    def _propose_targeted_mutation(
        self,
        current_def: AgentDefinition,
        diagnoses: list[FailureDiagnosis],
        tried_actions: set[str],
    ) -> tuple[AgentDefinition, list[TargetedChange]]:
        candidate = copy.deepcopy(current_def)
        candidate.parent_version = current_def.identity.version
        candidate.identity.version = current_def.identity.version + 1

        counts: dict[str, int] = {}
        for d in diagnoses:
            counts[d.failure_category] = counts.get(d.failure_category, 0) + 1
        dominant = max(counts, key=lambda k: counts[k]) if counts else "prompt_defect"
        target_ids = [d.case_id for d in diagnoses if d.failure_category == dominant]

        # Consult critic LLM (advisory) while keeping mutations bounded & safe
        try:
            prompt_tpl = load_prompt("critic/diagnose_failures.md")
            self.critic_provider.generate_json(
                messages=[
                    {"role": "system", "content": prompt_tpl},
                    {
                        "role": "user",
                        "content": f"Failure breakdown: {counts}\nSample diagnosis: {diagnoses[0].model_dump_json() if diagnoses else ''}",
                    },
                ],
                temperature=0.1,
                max_tokens=300,
            )
        except Exception:
            pass

        changes: list[TargetedChange] = []

        if dominant == "retrieval_miss" and "increase_top_k" not in tried_actions:
            tried_actions.add("increase_top_k")
            old_k = candidate.retrieval_config.top_k
            new_k = min(10, old_k + 2)
            old_rw = candidate.retrieval_config.query_rewriting
            candidate.retrieval_config.top_k = new_k
            candidate.retrieval_config.query_rewriting = True
            changes.append(
                TargetedChange(
                    target_component="retrieval_config",
                    parameter_path="top_k & query_rewriting",
                    previous_value={"top_k": old_k, "query_rewriting": old_rw},
                    new_value={"top_k": new_k, "query_rewriting": True},
                    rationale="Increase top_k and enable query rewriting to capture missed source passages.",
                    target_failure_ids=target_ids,
                )
            )
        elif dominant == "retrieval_miss" and "tune_chunk_and_weights" not in tried_actions:
            tried_actions.add("tune_chunk_and_weights")
            old_ov = candidate.retrieval_config.chunk_overlap
            new_ov = min(250, old_ov + 40)
            old_w = candidate.retrieval_config.hybrid_vector_weight
            new_w = round(max(0.3, min(0.7, 0.5)), 2)
            candidate.retrieval_config.chunk_overlap = new_ov
            candidate.retrieval_config.hybrid_vector_weight = new_w
            changes.append(
                TargetedChange(
                    target_component="retrieval_config",
                    parameter_path="chunk_overlap & hybrid_vector_weight",
                    previous_value={"chunk_overlap": old_ov, "hybrid_vector_weight": old_w},
                    new_value={"chunk_overlap": new_ov, "hybrid_vector_weight": new_w},
                    rationale="Increase chunk overlap and balance hybrid vector/BM25 weights for better recall.",
                    target_failure_ids=target_ids,
                )
            )
        elif dominant == "wrong_refusal" and "relax_refusal_threshold" not in tried_actions:
            tried_actions.add("relax_refusal_threshold")
            old_th = candidate.retrieval_config.similarity_threshold
            new_th = round(max(0.05, old_th - 0.04), 3)
            candidate.retrieval_config.similarity_threshold = new_th
            addition = (
                "\nREFINEMENT (Wrong Refusal Fix): Only refuse when retrieved evidence contains NO facts "
                "relevant to the question. If partial facts exist in <retrieved_evidence>, answer with "
                "those verified facts and explicitly state any remaining gap."
            )
            old_prompt_tail = candidate.system_prompt[-120:]
            candidate.system_prompt = candidate.system_prompt + addition
            changes.append(
                TargetedChange(
                    target_component="retrieval_config+system_prompt",
                    parameter_path="similarity_threshold & refusal_guidance",
                    previous_value={"similarity_threshold": old_th, "prompt_tail": old_prompt_tail},
                    new_value={"similarity_threshold": new_th, "prompt_addition": addition.strip()},
                    rationale="Lower similarity threshold and instruct agent not to refuse when supporting facts exist.",
                    target_failure_ids=target_ids,
                )
            )
        elif dominant == "hallucination" and "strengthen_grounding" not in tried_actions:
            tried_actions.add("strengthen_grounding")
            old_th = candidate.retrieval_config.similarity_threshold
            new_th = round(min(0.35, old_th + 0.03), 3)
            candidate.retrieval_config.similarity_threshold = new_th
            addition = (
                "\nREFINEMENT (Anti-Hallucination): Verify every single entity, number, and policy rule "
                "directly in <retrieved_evidence>. If the exact subject is absent, respond with "
                "'REFUSAL: I cannot answer this question based on the supplied documents.'"
            )
            candidate.system_prompt = candidate.system_prompt + addition
            changes.append(
                TargetedChange(
                    target_component="system_prompt+retrieval_config",
                    parameter_path="grounding_strictness",
                    previous_value={"similarity_threshold": old_th},
                    new_value={"similarity_threshold": new_th, "prompt_addition": addition.strip()},
                    rationale="Tighten evidence support threshold and enforce strict refusal on unsupported claims.",
                    target_failure_ids=target_ids,
                )
            )
        else:
            tag = f"prompt_clarity_{len(tried_actions)}"
            tried_actions.add(tag)
            addition = (
                "\nREFINEMENT (Citation & Synthesis Clarity): Synthesize facts across all relevant retrieved "
                "documents for multi-part questions, cite every claim with [filename | section], and ask "
                "a clear clarifying question when the user's request is ambiguous."
            )
            candidate.system_prompt = candidate.system_prompt + addition
            changes.append(
                TargetedChange(
                    target_component="system_prompt",
                    parameter_path="citation_and_synthesis_instruction",
                    previous_value="base_prompt",
                    new_value=addition.strip(),
                    rationale="Clarify multi-document synthesis, inline citation format, and ambiguity clarification.",
                    target_failure_ids=target_ids,
                )
            )

        return candidate, changes

    def optimize(
        self,
        initial_definition: AgentDefinition,
        runtime: AgentRuntime,
        cases: list[EvaluationCase],
        expected_dataset_sha256: str,
        on_iteration_complete: Callable[[IterationLog, EvaluationScorecard], None] | None = None,
    ) -> OptimizationResult:
        # Verify dataset has not been altered before starting
        actual_sha = compute_dataset_sha256(cases)
        if actual_sha != expected_dataset_sha256:
            raise RuntimeError(
                f"Evaluation dataset integrity check failed! Expected {expected_dataset_sha256}, got {actual_sha}."
            )

        baseline_scorecard = self.eval_runner.run(runtime, cases, iteration=0)
        best_def = copy.deepcopy(initial_definition)
        best_scorecard = baseline_scorecard
        iterations: list[IterationLog] = []
        tried_actions: set[str] = set()
        stopped_reason = "completed_max_iterations"

        if baseline_scorecard.failed_cases == 0 or baseline_scorecard.overall_score >= 0.96:
            stopped_reason = "all_pass_conditions_met_at_baseline"
            return OptimizationResult(
                project_id=initial_definition.project_id,
                baseline_scorecard=baseline_scorecard,
                final_scorecard=baseline_scorecard,
                best_agent_definition=best_def,
                iterations=[],
                total_iterations_run=0,
                stopped_reason=stopped_reason,
                dataset_sha256_verified=True,
            )

        for iter_num in range(1, self.max_iterations + 1):
            # Enforce dataset immutability every iteration
            if compute_dataset_sha256(cases) != expected_dataset_sha256:
                raise RuntimeError("Evaluation dataset was mutated during optimization!")

            failed = [r for r in best_scorecard.results if not r.passed]
            if not failed:
                stopped_reason = "all_cases_passed"
                break

            diagnoses = self.classifier.diagnose(failed)
            prev_cfg_snapshot = {
                "version": best_def.identity.version,
                "retrieval_config": best_def.retrieval_config.model_dump(),
                "selected_tools": best_def.selected_tools,
            }

            candidate_def, changes = self._propose_targeted_mutation(
                best_def, diagnoses, tried_actions
            )
            new_cfg_snapshot = {
                "version": candidate_def.identity.version,
                "retrieval_config": candidate_def.retrieval_config.model_dump(),
                "selected_tools": candidate_def.selected_tools,
            }

            runtime.reload_definition(candidate_def)
            cand_scorecard = self.eval_runner.run(runtime, cases, iteration=iter_num)

            score_before = best_scorecard.overall_score
            score_after = cand_scorecard.overall_score
            delta = round(score_after - score_before, 4)

            accepted = (score_after > score_before + 0.002) or (
                cand_scorecard.passed_cases > best_scorecard.passed_cases and score_after >= score_before
            )
            rollback = not accepted

            if accepted:
                best_def = candidate_def
                best_scorecard = cand_scorecard
            else:
                # Roll back runtime to best accepted definition
                runtime.reload_definition(best_def)

            fail_cats: dict[str, int] = {}
            for d in diagnoses:
                fail_cats[d.failure_category] = fail_cats.get(d.failure_category, 0) + 1

            stop_note = ""
            if best_scorecard.failed_cases == 0:
                stop_note = "all_cases_passed"
                stopped_reason = "all_cases_passed"
            elif iter_num == self.max_iterations:
                stop_note = "hard_limit_3_iterations_reached"
                stopped_reason = "hard_limit_3_iterations_reached"

            log = IterationLog(
                iteration=iter_num,
                failed_test_ids=[r.case_id for r in failed],
                failure_categories=fail_cats,
                diagnoses=diagnoses,
                changes=changes,
                what_changed="; ".join(f"{c.target_component}:{c.parameter_path}" for c in changes),
                why_changed="; ".join(c.rationale for c in changes),
                target_failures=[r.case_id for r in failed],
                previous_config=prev_cfg_snapshot,
                new_config=new_cfg_snapshot,
                score_before=score_before,
                score_after=score_after,
                score_delta=delta,
                accepted=accepted,
                rollback_occurred=rollback,
                stop_reason=stop_note,
            )
            iterations.append(log)

            if on_iteration_complete:
                on_iteration_complete(log, cand_scorecard)

            if stop_note == "all_cases_passed":
                break

        return OptimizationResult(
            project_id=initial_definition.project_id,
            baseline_scorecard=baseline_scorecard,
            final_scorecard=best_scorecard,
            best_agent_definition=best_def,
            iterations=iterations,
            total_iterations_run=len(iterations),
            stopped_reason=stopped_reason,
            dataset_sha256_verified=(compute_dataset_sha256(cases) == expected_dataset_sha256),
        )

    @staticmethod
    def save_iteration_logs(iterations: list[IterationLog], output_dir: Path) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / "iteration_logs.jsonl"
        content = "\n".join(it.model_dump_json() for it in iterations)
        if content:
            content += "\n"
        path.write_text(content, encoding="utf-8")
        return path
