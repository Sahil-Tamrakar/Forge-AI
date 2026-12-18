"""Embedding backends with SentenceTransformers support and offline TF-IDF fallback."""

from __future__ import annotations

import hashlib
import re
from abc import ABC, abstractmethod
from typing import Sequence

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer


class EmbeddingBackend(ABC):
    backend_name: str

    @abstractmethod
    def fit_and_embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        """Fit if necessary and return L2-normalized dense embeddings [N, D]."""

    @abstractmethod
    def embed_queries(self, queries: Sequence[str]) -> np.ndarray:
        """Embed query strings into [M, D] L2-normalized vectors."""


class HashedTfidfEmbeddingBackend(EmbeddingBackend):
    """Fast, offline-safe lexical-dense embedding using TF-IDF + deterministic random projection."""

    backend_name = "tfidf_svd_offline"

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim
        self.vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=4096,
            sublinear_tf=True,
        )
        self._proj: np.ndarray | None = None
        self._fitted = False

    def _ensure_projection(self, vocab_size: int) -> np.ndarray:
        if self._proj is None or self._proj.shape[0] != vocab_size:
            rng = np.random.default_rng(42)
            self._proj = rng.normal(0, 1.0 / np.sqrt(self.dim), size=(vocab_size, self.dim)).astype(
                np.float32
            )
        return self._proj

    @staticmethod
    def _l2_normalize(mat: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        return (mat / norms).astype(np.float32)

    def fit_and_embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        try:
            sparse = self.vectorizer.fit_transform(list(texts))
            self._fitted = True
            proj = self._ensure_projection(sparse.shape[1])
            dense = sparse.toarray().astype(np.float32) @ proj
            return self._l2_normalize(dense)
        except ValueError:
            # Fallback if texts have empty vocabulary
            self._fitted = False
            return self._hash_embed(texts)

    def embed_queries(self, queries: Sequence[str]) -> np.ndarray:
        if not queries:
            return np.zeros((0, self.dim), dtype=np.float32)
        if not self._fitted:
            return self._hash_embed(queries)
        sparse = self.vectorizer.transform(list(queries))
        proj = self._ensure_projection(sparse.shape[1])
        dense = sparse.toarray().astype(np.float32) @ proj
        return self._l2_normalize(dense)

    def _hash_embed(self, texts: Sequence[str]) -> np.ndarray:
        mat = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row_idx, txt in enumerate(texts):
            for tok in re.findall(r"[a-z0-9_]+", txt.lower()):
                digest = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
                mat[row_idx, digest % self.dim] += 1.0
        return self._l2_normalize(mat)


class SentenceTransformerBackend(EmbeddingBackend):
    """Local SentenceTransformer embedding backend."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2", local_files_only: bool = False) -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.backend_name = f"sentence_transformers:{model_name}"
        self.model = SentenceTransformer(model_name, local_files_only=local_files_only)

    def fit_and_embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)
        vecs = self.model.encode(list(texts), normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)

    def embed_queries(self, queries: Sequence[str]) -> np.ndarray:
        if not queries:
            return np.zeros((0, 384), dtype=np.float32)
        vecs = self.model.encode(list(queries), normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)


def create_embedding_backend(
    backend_pref: str = "auto",
    model_name: str = "all-MiniLM-L6-v2",
) -> EmbeddingBackend:
    """Create embedding backend. 'auto' uses cached SentenceTransformer if offline-available, else TF-IDF projection."""
    pref = backend_pref.lower().strip()
    if pref in {"tfidf", "offline", "mock"}:
        return HashedTfidfEmbeddingBackend()
    if pref == "sentence_transformers":
        return SentenceTransformerBackend(model_name=model_name, local_files_only=False)
    # Auto: try local cached SentenceTransformer first without blocking on network downloads
    try:
        return SentenceTransformerBackend(model_name=model_name, local_files_only=True)
    except Exception:
        return HashedTfidfEmbeddingBackend()
