"""Schemas for intake interview, structured requirements, and groundability."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

from forgeai.schemas.documents import EvidenceRef

CoverageStatus = Literal["supported", "partially_supported", "unsupported"]


class ClarificationQuestion(BaseModel):
    id: str
    question: str
    reason: str
    suggested_options: list[str] = Field(default_factory=list)


class ClarificationAnswer(BaseModel):
    question_id: str
    question: str
    answer: str


class IntakeSession(BaseModel):
    brief: str
    questions: list[ClarificationQuestion] = Field(default_factory=list, max_length=5)
    answers: list[ClarificationAnswer] = Field(default_factory=list)
    skipped_reason: str = ""


class TopicCoverage(BaseModel):
    topic: str
    status: CoverageStatus
    supporting_documents: list[str] = Field(default_factory=list)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    gap_description: str = ""
    rationale: str = ""
    support_score: float = 0.0


class GroundabilityReport(BaseModel):
    project_id: str
    brief: str
    overall_groundability_score: float = Field(ge=0.0, le=1.0)
    topics: list[TopicCoverage] = Field(default_factory=list)
    supported_topics: list[str] = Field(default_factory=list)
    partially_supported_topics: list[str] = Field(default_factory=list)
    unsupported_topics: list[str] = Field(default_factory=list)
    recommended_refusal_boundaries: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class RequirementsSpec(BaseModel):
    project_id: str
    assistant_name: str
    brief: str
    purpose: str
    intended_audience: str
    scope: str
    tone: str
    must_answer_topics: list[str] = Field(default_factory=list)
    must_refuse_topics: list[str] = Field(default_factory=list)
    operational_constraints: list[str] = Field(default_factory=list)
    expected_response_format: str = "Structured grounded answer with inline [filename | section] citations"
    document_coverage: list[TopicCoverage] = Field(default_factory=list)
    unsupported_requirements: list[str] = Field(default_factory=list)
    clarification_qa: list[ClarificationAnswer] = Field(default_factory=list)
