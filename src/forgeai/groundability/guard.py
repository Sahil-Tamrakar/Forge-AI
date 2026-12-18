"""Groundability Guard: maps required topics to verified document evidence and flags gaps."""

from __future__ import annotations

import re

from forgeai.retrieval.engine import HybridRetrievalEngine
from forgeai.schemas import (
    EvidenceRef,
    GroundabilityReport,
    RetrievalConfig,
    TopicCoverage,
)

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "about", "into", "your", "our", "all", "any", "not", "but", "questions",
    "assistant", "policies", "policy", "rules", "information", "details", "using",
    "supplied", "documents", "staff", "help", "helps", "find", "check", "answer",
    "answers", "explains", "explain", "must", "should", "refuse", "unrelated",
    # Capability/action verbs describe what the assistant does, not document topics;
    # counting them as missing facts creates bogus refusal boundaries.
    "calculate", "compute", "compare", "locate", "search", "lookup", "look", "list",
    "show", "summarize", "determine", "identify", "retrieve", "provide", "give",
    "get", "use", "using", "perform", "support", "supports", "handle", "handles",
    "estimate",
}


def _meaningful_terms(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9_-]+", text.lower())
    return [t for t in tokens if len(t) >= 3 and t not in _STOPWORDS]


class GroundabilityGuard:
    """Verifies whether required topics are genuinely supported by document evidence."""

    def evaluate_topics(
        self,
        project_id: str,
        brief: str,
        topics: list[str],
        retrieval_engine: HybridRetrievalEngine,
    ) -> GroundabilityReport:
        probe_config = RetrievalConfig(
            strategy="hybrid",
            top_k=5,
            similarity_threshold=0.05,
            metadata_filtering=False,
            query_rewriting=False,
        )

        coverages: list[TopicCoverage] = []
        supported: list[str] = []
        partial: list[str] = []
        unsupported: list[str] = []
        refusal_boundaries: list[str] = []
        warnings: list[str] = []

        # Full indexed corpus, used for lexical verification. Relying only on the
        # top-k probe retrieval misses valid evidence for broad topics (e.g. "benefits"
        # appears only in the document filename/title and may not rank in top-k).
        all_chunks = list(getattr(retrieval_engine, "_chunks", []))
        all_chunk_texts = [
            f"{c.filename} {c.page_or_section} {c.text}".lower() for c in all_chunks
        ]
        full_corpus_text = " ".join(all_chunk_texts)

        for topic in topics:
            topic_clean = topic.strip()
            if not topic_clean:
                continue
            terms = _meaningful_terms(topic_clean)
            # Ignore vacuous phrases (e.g. "questions about HR policies") that have
            # no meaningful lexical terms; marking them unsupported creates bogus
            # refusal boundaries.
            if not terms:
                continue
            hits: list[EvidenceRef] = retrieval_engine.retrieve(topic_clean, probe_config)

            # Verify genuine lexical/factual presence rather than superficial vector similarity
            best_score = max((h.score for h in hits), default=0.0)
            combined_hit_text = full_corpus_text or " ".join(
                f"{h.filename} {h.page_or_section} {h.excerpt}".lower() for h in hits
            )
            term_hits = [t for t in terms if t in combined_hit_text]
            term_ratio = len(term_hits) / max(1, len(terms))

            # Require at least one chunk (text or header/filename) with direct term match
            per_chunk_match = max(
                (
                    sum(1 for t in terms if t in chunk_text) / max(1, len(terms))
                    for chunk_text in all_chunk_texts
                ),
                default=0.0,
            )
            if per_chunk_match == 0.0:
                per_chunk_match = max(
                    (
                        sum(
                            1
                            for t in terms
                            if t in f"{h.filename} {h.page_or_section} {h.excerpt}".lower()
                        )
                        / max(1, len(terms))
                        for h in hits
                    ),
                    default=0.0,
                )

            support_score = round(0.55 * per_chunk_match + 0.45 * min(1.0, best_score * 1.4), 3)

            if per_chunk_match >= 0.65 and best_score >= 0.22:
                status = "supported"
                supported.append(topic_clean)
                gap_desc = ""
                rationale = (
                    f"Direct evidence found across {len({h.filename for h in hits})} document(s) "
                    f"(matched terms: {', '.join(term_hits[:5])})."
                )
            elif (term_ratio >= 0.4 and best_score >= 0.14) or per_chunk_match >= 0.4:
                status = "partially_supported"
                partial.append(topic_clean)
                missing = [t for t in terms if t not in combined_hit_text]
                gap_desc = (
                    f"Partial evidence found; missing explicit details for: {', '.join(missing)}"
                    if missing
                    else "Related passages exist but lack complete specification."
                )
                rationale = f"Partial coverage (term match {term_ratio:.0%}, retrieval score {best_score:.2f})."
                warnings.append(f"Partial gap for '{topic_clean}': {gap_desc}")
            else:
                status = "unsupported"
                unsupported.append(topic_clean)
                gap_desc = (
                    f"No verified passages in the uploaded documents support '{topic_clean}'."
                )
                rationale = (
                    f"Insufficient grounding (term match {term_ratio:.0%}, top retrieval score {best_score:.2f})."
                )
                refusal_boundaries.append(
                    f"Refuse questions asking about '{topic_clean}' because the supplied documents contain no supporting evidence."
                )
                warnings.append(f"Unsupported topic detected: '{topic_clean}'. Added refusal boundary.")

            supporting_docs = sorted({h.filename for h in hits if status != "unsupported"})
            evidence = hits[:3] if status != "unsupported" else []

            coverages.append(
                TopicCoverage(
                    topic=topic_clean,
                    status=status,
                    supporting_documents=supporting_docs,
                    evidence_refs=evidence,
                    gap_description=gap_desc,
                    rationale=rationale,
                    support_score=support_score,
                )
            )

        if coverages:
            weights = {"supported": 1.0, "partially_supported": 0.5, "unsupported": 0.0}
            overall = sum(weights[c.status] for c in coverages) / len(coverages)
        else:
            overall = 0.0

        refusal_boundaries.append(
            "Refuse any request whose factual claims are absent from the supplied documents."
        )

        return GroundabilityReport(
            project_id=project_id,
            brief=brief,
            overall_groundability_score=round(overall, 4),
            topics=coverages,
            supported_topics=supported,
            partially_supported_topics=partial,
            unsupported_topics=unsupported,
            recommended_refusal_boundaries=refusal_boundaries,
            warnings=warnings,
        )
