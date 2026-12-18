"""Evaluation Runner executing a fixed evaluation dataset against an AgentRuntime."""

from __future__ import annotations

import time
import uuid
from typing import Callable

from forgeai.judge.automated_judge import AutomatedJudge
from forgeai.runtime.runner import AgentRuntime
from forgeai.schemas import (
    EvaluationCase,
    EvaluationScorecard,
    JudgeResult,
)
from forgeai.evaluation.dataset_generator import compute_dataset_sha256


class EvaluationRunner:
    """Runs all fixed EvaluationCases through AgentRuntime and scores them via AutomatedJudge."""

    def __init__(self, judge: AutomatedJudge) -> None:
        self.judge = judge

    def run(
        self,
        runtime: AgentRuntime,
        cases: list[EvaluationCase],
        iteration: int = 0,
        progress_callback: Callable[[int, int, str], None] | None = None,
    ) -> EvaluationScorecard:
        results: list[JudgeResult] = []
        total = len(cases)

        for idx, case in enumerate(cases, start=1):
            if progress_callback:
                progress_callback(idx, total, case.id)
            agent_resp = runtime.ask(case.question)
            # Pace requests only for real (rate-limited) providers; mock runs stay fast.
            if not getattr(runtime.provider, "is_mock", False):
                time.sleep(2.0)
            check_order = idx <= 3 and case.category in {"answerable", "multi_document"}
            judged = self.judge.evaluate_case(
                case=case,
                response=agent_resp,
                agent_model=runtime.provider.model_name,
                check_order_invariance=check_order,
            )
            results.append(judged)

        passed_cases = sum(1 for r in results if r.passed)
        failed_cases = total - passed_cases
        overall_score = round(sum(r.score for r in results) / max(1, total), 4)

        # Per-category scores
        cat_groups: dict[str, list[float]] = {}
        for r in results:
            cat_groups.setdefault(r.category, []).append(r.score)
        category_scores = {
            k: round(sum(v) / len(v), 4) for k, v in sorted(cat_groups.items())
        }

        # Dimension averages
        dim_names = [
            "groundedness",
            "factual_correctness",
            "fact_coverage",
            "citation_accuracy",
            "retrieval_relevance",
            "refusal_correctness",
            "answer_completeness",
        ]
        dimension_averages = {
            dn: round(
                sum(getattr(r.dimensions, dn) for r in results) / max(1, total), 4
            )
            for dn in dim_names
        }

        failure_breakdown: dict[str, int] = {}
        for r in results:
            if r.failure_category:
                failure_breakdown[r.failure_category] = (
                    failure_breakdown.get(r.failure_category, 0) + 1
                )

        same_model = (
            runtime.provider.model_name == self.judge.provider.model_name
            and runtime.provider.provider_name == self.judge.provider.provider_name
        )

        return EvaluationScorecard(
            run_id=f"run_{uuid.uuid4().hex[:8]}",
            project_id=runtime.definition.project_id,
            agent_version=runtime.definition.identity.version,
            iteration=iteration,
            provider_mode="mock" if runtime.provider.is_mock else "real",
            agent_model=runtime.provider.model_name,
            judge_model=self.judge.provider.model_name,
            same_model_for_agent_and_judge=same_model,
            dataset_sha256=compute_dataset_sha256(cases),
            total_cases=total,
            passed_cases=passed_cases,
            failed_cases=failed_cases,
            overall_score=overall_score,
            category_scores=category_scores,
            dimension_averages=dimension_averages,
            failure_breakdown=failure_breakdown,
            results=results,
        )
