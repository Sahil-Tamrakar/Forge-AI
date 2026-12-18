"""Schemas for declarative agent definitions and tool registry metadata."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field

RetrievalStrategy = Literal["hybrid", "vector", "bm25"]


class ToolSpec(BaseModel):
    tool_id: str
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    usage_conditions: list[str] = Field(default_factory=list)
    implementation_ref: str


class RetrievalConfig(BaseModel):
    chunk_size: int = Field(default=600, ge=150, le=2500)
    chunk_overlap: int = Field(default=100, ge=0, le=600)
    embedding_model: str = "all-MiniLM-L6-v2"
    strategy: RetrievalStrategy = "hybrid"
    top_k: int = Field(default=5, ge=1, le=20)
    similarity_threshold: float = Field(default=0.15, ge=0.0, le=1.0)
    metadata_filtering: bool = True
    query_rewriting: bool = False
    hybrid_vector_weight: float = Field(default=0.6, ge=0.0, le=1.0)
    rationale: str = ""


class OutputContract(BaseModel):
    answer_structure: str
    required_citations: str
    refusal_format: str
    missing_info_behavior: str
    response_constraints: list[str] = Field(default_factory=list)


class AgentIdentity(BaseModel):
    agent_id: str
    name: str
    description: str
    version: int = 1
    intended_purpose: str


class AgentDefinition(BaseModel):
    schema_version: str = "1.0"
    project_id: str
    identity: AgentIdentity
    system_prompt: str
    retrieval_config: RetrievalConfig
    selected_tools: list[str] = Field(default_factory=list)
    tool_selection_rationale: dict[str, str] = Field(default_factory=dict)
    output_contract: OutputContract
    refusal_boundaries: list[str] = Field(default_factory=list)
    groundability_summary: dict[str, Any] = Field(default_factory=dict)
    parent_version: int | None = None
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
