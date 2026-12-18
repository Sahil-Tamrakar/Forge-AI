"""Schemas for failure classification and bounded critic-optimizer iterations."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field

from forgeai.schemas.agent import AgentDefinition
from forgeai.schemas.evaluation import EvaluationScorecard, FailureCategory


class FailureDiagnosis(BaseModel):
    case_id: str
    failure_category: FailureCategory
    what_failed: str
    why_failed: str
    supporting_evidence: str
    target_component: str  # "retrieval_config" | "system_prompt" | "output_contract" | "refusal_boundaries"


class TargetedChange(BaseModel):
    target_component: str
    parameter_path: str
    previous_value: Any
    new_value: Any
    rationale: str
    target_failure_ids: list[str] = Field(default_factory=list)


class IterationLog(BaseModel):
    iteration: int = Field(ge=1, le=3)
    failed_test_ids: list[str] = Field(default_factory=list)
    failure_categories: dict[str, int] = Field(default_factory=dict)
    diagnoses: list[FailureDiagnosis] = Field(default_factory=list)
    changes: list[TargetedChange] = Field(default_factory=list)
    what_changed: str
    why_changed: str
    target_failures: list[str] = Field(default_factory=list)
    previous_config: dict[str, Any] = Field(default_factory=dict)
    new_config: dict[str, Any] = Field(default_factory=dict)
    score_before: float
    score_after: float
    score_delta: float
    accepted: bool
    rollback_occurred: bool
    stop_reason: str = ""
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class OptimizationResult(BaseModel):
    project_id: str
    baseline_scorecard: EvaluationScorecard
    final_scorecard: EvaluationScorecard
    best_agent_definition: AgentDefinition
    iterations: list[IterationLog] = Field(default_factory=list)
    total_iterations_run: int = Field(ge=0, le=3)
    stopped_reason: str
    dataset_sha256_verified: bool = True
