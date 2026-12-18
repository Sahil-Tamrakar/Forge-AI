"""Hybrid retrieval engine combining ChromaDB/cosine vector search and BM25."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi

from forgeai.prompts_loader import load_prompt
from forgeai.providers.base import LLMProvider
from forgeai.retrieval.embeddings import EmbeddingBackend, create_embedding_backend
from forgeai.schemas import DocumentChunk, EvidenceRef, RetrievalConfig


def _tokenize_bm25(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_.-]+", text.lower())


class HybridRetrievalEngine:
    """Indexes DocumentChunks into ChromaDB (or numpy fallback) + BM25 and executes hybrid queries."""

    def __init__(
        self,
        collection_name: str,
        persist_dir: Path | None = None,
        embedding_backend: EmbeddingBackend | None = None,
        use_chroma: bool = True,
    ) -> None:
        self.collection_name = re.sub(r"[^a-zA-Z0-9_-]", "_", collection_name)[:50] or "forgeai_default"
        self.persist_dir = persist_dir
        self.embedding_backend = embedding_backend or create_embedding_backend("auto")
        self.use_chroma = use_chroma

        self._chunks: list[DocumentChunk] = []
        self._chunk_map: dict[str, DocumentChunk] = {}
        self._doc_vectors: np.ndarray | None = None
        self._bm25: BM25Okapi | None = None
        self._chroma_collection: Any = None

    def index_chunks(self, chunks: list[DocumentChunk]) -> None:
        self._chunks = list(chunks)
        self._chunk_map = {c.chunk_id: c for c in self._chunks}
        if not self._chunks:
            self._doc_vectors = None
            self._bm25 = None
            return

        texts = [c.text for c in self._chunks]
        tokenized = [_tokenize_bm25(t) for t in texts]
        self._bm25 = BM25Okapi(tokenized)
        self._doc_vectors = self.embedding_backend.fit_and_embed_documents(texts)

        if self.use_chroma:
            try:
                import chromadb

                if self.persist_dir is not None:
                    self.persist_dir.mkdir(parents=True, exist_ok=True)
                    client = chromadb.PersistentClient(path=str(self.persist_dir))
                else:
                    client = chromadb.EphemeralClient()

                # Recreate collection cleanly for updated chunking params
                try:
                    client.delete_collection(self.collection_name)
                except Exception:
                    pass
                col = client.get_or_create_collection(
                    name=self.collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
                col.add(
                    ids=[c.chunk_id for c in self._chunks],
                    embeddings=self._doc_vectors.tolist(),
                    documents=texts,
                    metadatas=[
                        {"filename": c.filename, "page_or_section": c.page_or_section}
                        for c in self._chunks
                    ],
                )
                self._chroma_collection = col
            except Exception:
                self._chroma_collection = None

    def rewrite_query(self, query: str, provider: LLMProvider | None) -> str:
        if provider is None:
            return query
        try:
            prompt = load_prompt("optimizer/propose_targeted_change.md")
            resp = provider.generate(
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": query},
                ],
                temperature=0.0,
                max_tokens=120,
            )
            rewritten = resp.content.strip()
            return rewritten if rewritten else query
        except Exception:
            return query

    def retrieve(
        self,
        query: str,
        config: RetrievalConfig,
        filename_filter: str | None = None,
        provider: LLMProvider | None = None,
    ) -> list[EvidenceRef]:
        if not self._chunks:
            return []

        effective_query = (
            self.rewrite_query(query, provider) if config.query_rewriting else query
        )
        top_k = config.top_k
        candidate_n = min(len(self._chunks), max(top_k * 3, 12))

        # 1. Dense scores
        dense_scores: dict[str, float] = {}
        if config.strategy in {"hybrid", "vector"} and self._doc_vectors is not None:
            q_vec = self.embedding_backend.embed_queries([effective_query])
            if self._chroma_collection is not None:
                where = (
                    {"filename": filename_filter}
                    if (config.metadata_filtering and filename_filter)
                    else None
                )
                res = self._chroma_collection.query(
                    query_embeddings=q_vec.tolist(),
                    n_results=candidate_n,
                    where=where,
                )
                ids = res.get("ids", [[]])[0]
                dists = res.get("distances", [[]])[0]
                for cid, dist in zip(ids, dists):
                    dense_scores[cid] = max(0.0, 1.0 - float(dist))
            else:
                sims = (self._doc_vectors @ q_vec[0]).tolist()
                for chunk, sim in zip(self._chunks, sims):
                    if config.metadata_filtering and filename_filter and chunk.filename != filename_filter:
                        continue
                    dense_scores[chunk.chunk_id] = max(0.0, float(sim))

        # 2. BM25 lexical scores
        bm25_scores: dict[str, float] = {}
        if config.strategy in {"hybrid", "bm25"} and self._bm25 is not None:
            q_tokens = _tokenize_bm25(effective_query)
            raw_bm25 = self._bm25.get_scores(q_tokens)
            max_bm25 = float(np.max(raw_bm25)) if len(raw_bm25) else 0.0
            for chunk, raw in zip(self._chunks, raw_bm25):
                if config.metadata_filtering and filename_filter and chunk.filename != filename_filter:
                    continue
                norm_score = float(raw) / max_bm25 if max_bm25 > 0 else 0.0
                bm25_scores[chunk.chunk_id] = norm_score

        # 3. Combine scores
        combined: dict[str, float] = {}
        if config.strategy == "vector":
            combined = dense_scores
        elif config.strategy == "bm25":
            combined = bm25_scores
        else:
            w_vec = config.hybrid_vector_weight
            w_lex = 1.0 - w_vec
            all_ids = set(dense_scores) | set(bm25_scores)
            for cid in all_ids:
                combined[cid] = w_vec * dense_scores.get(cid, 0.0) + w_lex * bm25_scores.get(cid, 0.0)

        ranked = sorted(combined.items(), key=lambda item: item[1], reverse=True)
        results: list[EvidenceRef] = []
        for cid, score in ranked:
            if score < config.similarity_threshold and len(results) >= 1:
                continue
            if score <= 0.0 and len(results) >= 1:
                continue
            chunk = self._chunk_map[cid]
            results.append(
                EvidenceRef(
                    chunk_id=chunk.chunk_id,
                    doc_id=chunk.doc_id,
                    filename=chunk.filename,
                    page_or_section=chunk.page_or_section,
                    excerpt=chunk.text,
                    score=round(float(score), 4),
                )
            )
            if len(results) >= top_k:
                break

        # If threshold filtered everything out but we have positive lexical/vector match >= 0.05, return top-1
        if not results and ranked and ranked[0][1] >= max(0.05, config.similarity_threshold * 0.5):
            cid, score = ranked[0]
            chunk = self._chunk_map[cid]
            results.append(
                EvidenceRef(
                    chunk_id=chunk.chunk_id,
                    doc_id=chunk.doc_id,
                    filename=chunk.filename,
                    page_or_section=chunk.page_or_section,
                    excerpt=chunk.text,
                    score=round(float(score), 4),
                )
            )
        return results
