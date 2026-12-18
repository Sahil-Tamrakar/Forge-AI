"""Schemas for ingested documents, chunks, and evidence references."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class DocumentRecord(BaseModel):
    doc_id: str
    filename: str
    file_path: str
    file_type: str
    title: str = ""
    num_pages: int = 1
    num_chars: int = 0
    summary: str = ""
    headers: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    sha256: str = ""


class DocumentChunk(BaseModel):
    chunk_id: str
    doc_id: str
    filename: str
    page_or_section: str = "1"
    chunk_index: int = 0
    text: str
    char_start: int = 0
    char_end: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvidenceRef(BaseModel):
    chunk_id: str
    doc_id: str
    filename: str
    page_or_section: str = "1"
    excerpt: str
    score: float = 0.0


class CorpusSummary(BaseModel):
    total_documents: int
    total_chunks: int
    file_types: dict[str, int] = Field(default_factory=dict)
    documents: list[DocumentRecord] = Field(default_factory=list)
    key_themes: list[str] = Field(default_factory=list)
