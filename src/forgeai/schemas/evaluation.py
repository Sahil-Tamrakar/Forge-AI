"""Schemas for evaluation dataset generation, runtime traces, and judging."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field

from forgeai.schemas.documents import EvidenceRef

EvalCategory = Literal["answerable", "out_of_scope", "ambiguous", "multi_document"]
FailureCategory = Literal["retrieval_miss", "prompt_defect", "hallucination", "wrong_refusal"]


class EvaluationCase(BaseModel):
    id: str
    category: EvalCategory
    question: str
    expected_answerable: bool
    expected_sources: list[str] = Field(default_factory=list)
    expected_page_or_section: str = ""
    expected_key_facts: list[str] = Field(default_factory=list)
    reference_answer: str = ""
    evidence: list[EvidenceRef] = Field(default_factory=list)
    must_refuse: bool = False
    expected_clarification: bool = False
    expected_tools: list[str] = Field(default_factory=list)


class EvaluationDatasetMetadata(BaseModel):
    project_id: str
    dataset_sha256: str
    total_cases: int
    category_counts: dict[str, int] = Field(default_factory=dict)
    source_documents: list[str] = Field(default_factory=list)
    generation_model: str
    generation_mode: str  # "real" | "mock"
    prompt_files_used: list[str] = Field(default_factory=list)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class ToolCallTrace(BaseModel):
    tool_id: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    output: Any = None
    success: bool = True
    error: str = ""


class AgentResponse(BaseModel):
    answer: str
    citations: list[EvidenceRef] = Field(default_factory=list)
    retrieved_chunks: list[EvidenceRef] = Field(default_factory=list)
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)
    refused: bool = False
    refusal_reason: str = ""
    clarification_requested: bool = False
    latency_ms: float = 0.0
    model_used: str = ""
    provider_mode: str = "real"


class DimensionScores(BaseModel):
    groundedness: float = Field(ge=0.0, le=1.0)
    factual_correctness: float = Field(ge=0.0, le=1.0)
    fact_coverage: float = Field(ge=0.0, le=1.0)
    citation_accuracy: float = Field(ge=0.0, le=1.0)
    retrieval_relevance: float = Field(ge=0.0, le=1.0)
    refusal_correctness: float = Field(ge=0.0, le=1.0)
    answer_completeness: float = Field(ge=0.0, le=1.0)


class JudgeResult(BaseModel):
    case_id: str
    category: EvalCategory
    question: str
    agent_answer: str
    retrieved_chunks: list[EvidenceRef] = Field(default_factory=list)
    citations: list[EvidenceRef] = Field(default_factory=list)
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)
    score: float = Field(ge=0.0, le=1.0)
    passed: bool
    dimensions: DimensionScores
    deterministic_checks: dict[str, bool] = Field(default_factory=dict)
    llm_judge_notes: str = ""
    reason: str
    evidence_considered: list[str] = Field(default_factory=list)
    failure_category: FailureCategory | None = None
    order_invariance_checked: bool = False
    order_invariance_delta: float | None = None
    same_model_for_agent_and_judge: bool = False


class EvaluationScorecard(BaseModel):
    run_id: str
    project_id: str
    agent_version: int
    iteration: int = 0
    provider_mode: str = "real"  # "real" | "mock"
    agent_model: str
    judge_model: str
    same_model_for_agent_and_judge: bool
    dataset_sha256: str
    total_cases: int
    passed_cases: int
    failed_cases: int
    overall_score: float = Field(ge=0.0, le=1.0)
    category_scores: dict[str, float] = Field(default_factory=dict)
    dimension_averages: dict[str, float] = Field(default_factory=dict)
    failure_breakdown: dict[str, int] = Field(default_factory=dict)
    results: list[JudgeResult] = Field(default_factory=list)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
