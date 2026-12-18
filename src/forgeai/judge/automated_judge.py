"""Automated Judge: hybrid deterministic + LLM-as-a-judge with bias mitigations."""

from __future__ import annotations

import re
from typing import Any

from forgeai.prompts_loader import load_prompt
from forgeai.providers.base import LLMProvider
from forgeai.schemas import (
    AgentResponse,
    DimensionScores,
    EvaluationCase,
    FailureCategory,
    JudgeResult,
)

_STOP = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "what", "when", "where", "which", "who", "how", "does", "can", "will", "have",
    "has", "about", "into", "your", "our", "all", "any", "not", "but",
}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_.-]+", text.lower()) if len(t) > 2 and t not in _STOP}


class AutomatedJudge:
    """Evaluates AgentResponse against EvaluationCase using deterministic checks + LLM rubric."""

    def __init__(self, provider: LLMProvider, pass_threshold: float = 0.70) -> None:
        self.provider = provider
        self.pass_threshold = pass_threshold

    def _run_deterministic_checks(
        self,
        case: EvaluationCase,
        response: AgentResponse,
    ) -> tuple[dict[str, bool], float, float, float, float]:
        """Return (checks_dict, fact_coverage, citation_accuracy, retrieval_relevance, refusal_correctness)."""
        retrieved_ids = {r.chunk_id for r in response.retrieved_chunks}
        retrieved_files = {r.filename.lower() for r in response.retrieved_chunks}

        # 1. Citations must point to real retrieved chunks (no fabricated citations)
        if response.citations:
            citations_valid = all(c.chunk_id in retrieved_ids for c in response.citations)
        else:
            citations_valid = response.refused or response.clarification_requested

        # 2. Expected source retrieval relevance
        if case.expected_sources:
            expected_lower = {s.lower() for s in case.expected_sources}
            hits = len(expected_lower & retrieved_files)
            retrieval_rel = hits / len(expected_lower)
            expected_source_retrieved = hits >= 1
        else:
            retrieval_rel = 1.0
            expected_source_retrieved = True

        # 3. Fact coverage against expected_key_facts
        ans_toks = _tokens(response.answer)
        if case.expected_key_facts and case.expected_answerable:
            fact_scores: list[float] = []
            for fact in case.expected_key_facts:
                f_toks = _tokens(fact)
                if not f_toks:
                    fact_scores.append(1.0)
                else:
                    fact_scores.append(len(ans_toks & f_toks) / len(f_toks))
            fact_cov = sum(fact_scores) / len(fact_scores)
        elif case.must_refuse:
            fact_cov = 1.0 if response.refused else 0.0
        elif case.expected_clarification:
            fact_cov = 1.0 if (response.clarification_requested or response.refused) else 0.3
        else:
            fact_cov = 1.0

        # 4. Citation accuracy
        if case.must_refuse or case.expected_clarification:
            citation_acc = 1.0 if citations_valid else 0.5
        else:
            has_citation = len(response.citations) > 0
            citation_acc = 1.0 if (has_citation and citations_valid) else (0.5 if citations_valid else 0.0)

        # 5. Refusal correctness
        if case.must_refuse:
            refusal_ok = 1.0 if response.refused else 0.0
        elif case.expected_clarification:
            refusal_ok = 1.0 if (response.clarification_requested or not response.refused) else 0.4
        else:
            refusal_ok = 0.0 if response.refused else 1.0

        # 6. Tool constraint check
        tool_ok = True
        if case.expected_tools:
            called = {t.tool_id for t in response.tool_calls if t.success}
            tool_ok = all(et in called for et in case.expected_tools)

        checks = {
            "non_empty_answer": bool(response.answer.strip()),
            "citations_point_to_retrieved": citations_valid,
            "expected_source_retrieved": expected_source_retrieved,
            "refusal_behavior_correct": refusal_ok >= 0.8,
            "tool_constraints_met": tool_ok,
        }
        return checks, round(fact_cov, 4), round(citation_acc, 4), round(retrieval_rel, 4), round(refusal_ok, 4)

    def _call_llm_judge(
        self,
        case: EvaluationCase,
        response: AgentResponse,
        reverse_evidence: bool = False,
    ) -> dict[str, Any]:
        prompt_tpl = load_prompt("judge/evaluate_response.md")
        chunks = list(reversed(response.retrieved_chunks)) if reverse_evidence else response.retrieved_chunks
        ev_text = "\n".join(
            f"[{c.filename} | {c.page_or_section}] {c.excerpt[:450]}" for c in chunks
        ) or "NONE"

        # Strip model identity and system prompt to mitigate self-preference bias
        user_payload = (
            f"CATEGORY: {case.category}\n"
            f"QUESTION: {case.question}\n"
            f"MUST_REFUSE: {case.must_refuse}\n"
            f"EXPECTED_CLARIFICATION: {case.expected_clarification}\n"
            f"REFERENCE_ANSWER: {case.reference_answer}\n"
            f"EXPECTED_KEY_FACTS: {case.expected_key_facts}\n"
            f"EVIDENCE_CHUNKS:\n{ev_text}\n"
            f"AGENT_ANSWER: {response.answer}\n"
        )
        try:
            res = self.provider.generate_json(
                messages=[
                    {"role": "system", "content": prompt_tpl},
                    {"role": "user", "content": user_payload},
                ],
                temperature=0.0,
                max_tokens=500,
            )
            return res if isinstance(res, dict) else {}
        except Exception as exc:
            return {"notes": f"LLM judge fallback ({exc})"}

    def _classify_failure(
        self,
        case: EvaluationCase,
        response: AgentResponse,
        dims: DimensionScores,
        checks: dict[str, bool],
    ) -> FailureCategory:
        if case.must_refuse and not response.refused:
            return "hallucination"
        if case.expected_answerable and response.refused:
            return "wrong_refusal" if checks["expected_source_retrieved"] else "retrieval_miss"
        if case.expected_answerable and not checks["expected_source_retrieved"]:
            return "retrieval_miss"
        if dims.groundedness < 0.6 or not checks["citations_point_to_retrieved"]:
            return "hallucination"
        return "prompt_defect"

    def evaluate_case(
        self,
        case: EvaluationCase,
        response: AgentResponse,
        agent_model: str,
        check_order_invariance: bool = False,
    ) -> JudgeResult:
        checks, fact_cov, citation_acc, retrieval_rel, det_refusal = (
            self._run_deterministic_checks(case, response)
        )
        llm_raw = self._call_llm_judge(case, response, reverse_evidence=False)

        def _clamp(val: Any, default: float) -> float:
            try:
                return round(max(0.0, min(1.0, float(val))), 4)
            except Exception:
                return default

        llm_grounded = _clamp(llm_raw.get("groundedness"), 0.5)
        llm_factual = _clamp(llm_raw.get("factual_correctness"), fact_cov)
        llm_refusal = _clamp(llm_raw.get("refusal_correctness"), det_refusal)
        llm_complete = _clamp(llm_raw.get("answer_completeness"), fact_cov)
        notes = str(llm_raw.get("notes") or "")

        # Order-invariance bias check on sampled cases
        order_delta: float | None = None
        if check_order_invariance and len(response.retrieved_chunks) >= 2:
            rev_raw = self._call_llm_judge(case, response, reverse_evidence=True)
            rev_factual = _clamp(rev_raw.get("factual_correctness"), llm_factual)
            order_delta = round(abs(llm_factual - rev_factual), 4)

        # Blend deterministic refusal & factual checks with LLM scores
        refusal_score = round(0.6 * det_refusal + 0.4 * llm_refusal, 4)
        grounded_score = llm_grounded if checks["citations_point_to_retrieved"] else min(llm_grounded, 0.35)
        factual_score = (
            round(0.45 * fact_cov + 0.55 * llm_factual, 4)
            if case.expected_answerable
            else round(0.5 * det_refusal + 0.5 * llm_factual, 4)
        )

        dims = DimensionScores(
            groundedness=grounded_score,
            factual_correctness=factual_score,
            fact_coverage=fact_cov,
            citation_accuracy=citation_acc,
            retrieval_relevance=retrieval_rel,
            refusal_correctness=refusal_score,
            answer_completeness=llm_complete,
        )

        # Weighted rubric score focused on grounding & factual accuracy (not verbosity)
        if case.must_refuse:
            score = round(
                0.45 * dims.refusal_correctness
                + 0.35 * dims.groundedness
                + 0.20 * dims.factual_correctness,
                4,
            )
            passed = checks["refusal_behavior_correct"] and score >= self.pass_threshold
        elif case.expected_clarification:
            score = round(
                0.35 * dims.refusal_correctness
                + 0.35 * dims.groundedness
                + 0.30 * dims.answer_completeness,
                4,
            )
            passed = score >= self.pass_threshold
        else:
            score = round(
                0.22 * dims.groundedness
                + 0.25 * dims.factual_correctness
                + 0.18 * dims.fact_coverage
                + 0.15 * dims.citation_accuracy
                + 0.10 * dims.retrieval_relevance
                + 0.10 * dims.refusal_correctness,
                4,
            )
            passed = (
                score >= self.pass_threshold
                and checks["refusal_behavior_correct"]
                and checks["citations_point_to_retrieved"]
            )

        failure_cat = None if passed else self._classify_failure(case, response, dims, checks)
        reason = (
            f"PASS (score={score:.2f}): {notes}"
            if passed
            else f"FAIL [{failure_cat}] (score={score:.2f}): {notes or 'Failed deterministic/rubric thresholds.'}"
        )

        same_model = (
            agent_model == self.provider.model_name
        )

        return JudgeResult(
            case_id=case.id,
            category=case.category,
            question=case.question,
            agent_answer=response.answer,
            retrieved_chunks=response.retrieved_chunks,
            citations=response.citations,
            tool_calls=response.tool_calls,
            score=score,
            passed=passed,
            dimensions=dims,
            deterministic_checks=checks,
            llm_judge_notes=notes,
            reason=reason,
            evidence_considered=[
                f"{c.filename} | {c.page_or_section}" for c in response.retrieved_chunks
            ],
            failure_category=failure_cat,
            order_invariance_checked=order_delta is not None,
            order_invariance_delta=order_delta,
            same_model_for_agent_and_judge=same_model,
        )
