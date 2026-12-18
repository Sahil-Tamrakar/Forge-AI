"""Schemas for final reporting and reproducible run manifests."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field


class RunManifest(BaseModel):
    project_id: str
    run_id: str
    provider_mode: str  # "real" | "mock"
    agent_model: str
    judge_model: str
    same_model_for_agent_and_judge: bool
    embedding_backend: str
    dataset_sha256: str
    total_cases: int
    total_iterations: int
    baseline_score: float
    final_score: float
    score_improvement: float
    reproduce_command: str = ""
    artifacts: dict[str, str] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
