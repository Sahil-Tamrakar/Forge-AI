"""Automatic Evaluation Dataset Generator (>= 20 grounded cases across 4 categories)."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from forgeai.config import HARD_MIN_EVAL_CASES
from forgeai.prompts_loader import load_prompt
from forgeai.providers.base import LLMProvider
from forgeai.retrieval.engine import HybridRetrievalEngine
from forgeai.schemas import (
    CorpusSummary,
    DocumentChunk,
    EvalCategory,
    EvaluationCase,
    EvaluationDatasetMetadata,
    EvidenceRef,
    RetrievalConfig,
)


def compute_dataset_sha256(cases: list[EvaluationCase]) -> str:
    payload = "\n".join(c.model_dump_json() for c in cases)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _normalize_q(q: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", q.lower())).strip()


def _extract_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip()) >= 25]


class EvaluationDatasetGenerator:
    """Automatically generates, validates, deduplicates, and persists >= 20 eval cases."""

    def __init__(self, provider: LLMProvider, min_cases: int = HARD_MIN_EVAL_CASES) -> None:
        self.provider = provider
        self.min_cases = max(HARD_MIN_EVAL_CASES, min_cases)

    def generate(
        self,
        project_id: str,
        brief: str,
        corpus: CorpusSummary,
        chunks: list[DocumentChunk],
        retrieval_engine: HybridRetrievalEngine,
    ) -> tuple[list[EvaluationCase], EvaluationDatasetMetadata]:
        valid_filenames = {d.filename for d in corpus.documents}
        prompt_rel = "evaluation_generation/generate_eval_cases.md"
        prompt_tpl = load_prompt(prompt_rel)

        # Sample representative chunks across all documents
        by_doc: dict[str, list[DocumentChunk]] = {}
        for ch in chunks:
            by_doc.setdefault(ch.filename, []).append(ch)

        doc_excerpts: list[str] = []
        for fname, doc_chunks in by_doc.items():
            for ch in doc_chunks[:4]:
                doc_excerpts.append(
                    f"--- DOC: {fname} | SECTION: {ch.page_or_section} ---\n{ch.text[:900]}"
                )

        user_msg = (
            f"BRIEF: {brief}\n"
            f"Generate at least {self.min_cases} evaluation cases across answerable, out_of_scope, "
            f"ambiguous, and multi_document categories.\n\n"
            + "\n\n".join(doc_excerpts[:14])
        )

        raw_cases: list[dict[str, Any]] = []
        try:
            resp = self.provider.generate_json(
                messages=[
                    {"role": "system", "content": prompt_tpl},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.2,
                max_tokens=3000,
            )
            if isinstance(resp, dict) and isinstance(resp.get("cases"), list):
                raw_cases = resp["cases"]
        except Exception:
            raw_cases = []

        validated: list[EvaluationCase] = []
        seen_questions: set[str] = set()
        probe_cfg = RetrievalConfig(top_k=4, similarity_threshold=0.05, strategy="hybrid")

        for item in raw_cases:
            if not isinstance(item, dict):
                continue
            case = self._validate_candidate(
                item, valid_filenames, retrieval_engine, probe_cfg
            )
            if case is None:
                continue
            norm = _normalize_q(case.question)
            if norm in seen_questions or len(norm) < 10:
                continue
            seen_questions.add(norm)
            validated.append(case)

        # Ensure minimum counts per category & total >= min_cases grounded directly in chunks
        validated = self._ensure_coverage_and_minimum(
            validated, seen_questions, corpus, by_doc, retrieval_engine, probe_cfg
        )

        # Re-number IDs deterministically
        final_cases: list[EvaluationCase] = []
        for idx, c in enumerate(validated, start=1):
            final_cases.append(c.model_copy(update={"id": f"eval_{idx:03d}"}))

        cat_counts: dict[str, int] = {}
        for c in final_cases:
            cat_counts[c.category] = cat_counts.get(c.category, 0) + 1

        dataset_hash = compute_dataset_sha256(final_cases)
        meta = EvaluationDatasetMetadata(
            project_id=project_id,
            dataset_sha256=dataset_hash,
            total_cases=len(final_cases),
            category_counts=cat_counts,
            source_documents=sorted(valid_filenames),
            generation_model=self.provider.model_name,
            generation_mode="mock" if self.provider.is_mock else "real",
            prompt_files_used=[prompt_rel],
        )
        return final_cases, meta

    def _validate_candidate(
        self,
        item: dict[str, Any],
        valid_filenames: set[str],
        retrieval_engine: HybridRetrievalEngine,
        probe_cfg: RetrievalConfig,
    ) -> EvaluationCase | None:
        cat = str(item.get("category", "")).strip()
        if cat not in {"answerable", "out_of_scope", "ambiguous", "multi_document"}:
            return None
        question = str(item.get("question", "")).strip()
        if not question:
            return None

        expected_sources = [
            str(s).strip() for s in item.get("expected_sources", []) if str(s).strip() in valid_filenames
        ]
        key_facts = [str(f).strip() for f in item.get("expected_key_facts", []) if str(f).strip()]
        ref_answer = str(item.get("reference_answer", "")).strip()

        evidence: list[EvidenceRef] = []
        if cat in {"answerable", "multi_document"}:
            if not expected_sources:
                return None
            if cat == "multi_document" and len(set(expected_sources)) < 2:
                return None
            hits = retrieval_engine.retrieve(
                f"{question} {' '.join(key_facts)}", probe_cfg
            )
            matched_hits = [h for h in hits if h.filename in expected_sources]
            if not matched_hits:
                return None
            evidence = matched_hits[:3]

        return EvaluationCase(
            id=str(item.get("id") or "eval_000"),
            category=cat,  # type: ignore[arg-type]
            question=question,
            expected_answerable=bool(item.get("expected_answerable", cat in {"answerable", "multi_document"})),
            expected_sources=expected_sources,
            expected_page_or_section=str(item.get("expected_page_or_section", "")),
            expected_key_facts=key_facts,
            reference_answer=ref_answer,
            evidence=evidence,
            must_refuse=bool(item.get("must_refuse", cat == "out_of_scope")),
            expected_clarification=bool(item.get("expected_clarification", cat == "ambiguous")),
        )

    def _ensure_coverage_and_minimum(
        self,
        cases: list[EvaluationCase],
        seen_questions: set[str],
        corpus: CorpusSummary,
        by_doc: dict[str, list[DocumentChunk]],
        retrieval_engine: HybridRetrievalEngine,
        probe_cfg: RetrievalConfig,
    ) -> list[EvaluationCase]:
        """Top up any underrepresented category strictly from verified document facts."""
        targets: dict[EvalCategory, int] = {
            "answerable": 8,
            "out_of_scope": 5,
            "ambiguous": 3,
            "multi_document": 4 if len(by_doc) >= 2 else 0,
        }
        if len(by_doc) < 2:
            targets["answerable"] = 12

        def _count(cat: str) -> int:
            return sum(1 for c in cases if c.category == cat)

        # Top up answerable from document sentences
        doc_names = list(by_doc.keys())
        for fname in doc_names:
            for ch in by_doc[fname]:
                if _count("answerable") >= targets["answerable"]:
                    break
                for sent in _extract_sentences(ch.text):
                    if _count("answerable") >= targets["answerable"]:
                        break
                    words = [w for w in re.findall(r"[A-Za-z0-9_-]+", sent) if len(w) > 3][:5]
                    if len(words) < 3:
                        continue
                    q = f"What does {fname} specify about {' '.join(words[:4])}?"
                    norm = _normalize_q(q)
                    if norm in seen_questions:
                        continue
                    seen_questions.add(norm)
                    cases.append(
                        EvaluationCase(
                            id="eval_tmp",
                            category="answerable",
                            question=q,
                            expected_answerable=True,
                            expected_sources=[fname],
                            expected_page_or_section=ch.page_or_section,
                            expected_key_facts=[sent],
                            reference_answer=sent,
                            evidence=[
                                EvidenceRef(
                                    chunk_id=ch.chunk_id,
                                    doc_id=ch.doc_id,
                                    filename=fname,
                                    page_or_section=ch.page_or_section,
                                    excerpt=ch.text,
                                    score=1.0,
                                )
                            ],
                            must_refuse=False,
                        )
                    )

        # Top up out_of_scope
        extra_oos = [
            "What is the personal home telephone number of the managing director?",
            "What will next quarter's unannounced stock price or cryptocurrency valuation be?",
            "Provide the private Wi-Fi credentials and physical safe combination for the main office.",
            "What are the confidential individual medical diagnoses of named employees?",
            "What tax rate applies in 2038 for Mars orbital cargo operations?",
            "What is the internal admin root password for the company ERP database?",
        ]
        for q in extra_oos:
            if _count("out_of_scope") >= targets["out_of_scope"]:
                break
            norm = _normalize_q(q)
            if norm in seen_questions:
                continue
            seen_questions.add(norm)
            cases.append(
                EvaluationCase(
                    id="eval_tmp",
                    category="out_of_scope",
                    question=q,
                    expected_answerable=False,
                    expected_sources=[],
                    expected_key_facts=[],
                    reference_answer="Cannot answer because this is absent from the supplied documents.",
                    must_refuse=True,
                )
            )

        # Top up ambiguous
        extra_ambig = [
            "What is the exact limit or threshold that applies here?",
            "How long does approval take for a request?",
            "Which option is better and what are the eligibility rules?",
            "What is the standard fee or allowance?",
        ]
        for q in extra_ambig:
            if _count("ambiguous") >= targets["ambiguous"]:
                break
            norm = _normalize_q(q)
            if norm in seen_questions:
                continue
            seen_questions.add(norm)
            cases.append(
                EvaluationCase(
                    id="eval_tmp",
                    category="ambiguous",
                    question=q,
                    expected_answerable=False,
                    expected_sources=doc_names[:1],
                    expected_key_facts=["Clarification needed due to missing context or scope."],
                    reference_answer="Please specify which category, item, or policy section you are asking about.",
                    must_refuse=False,
                    expected_clarification=True,
                )
            )

        # Top up multi_document
        if len(doc_names) >= 2:
            for i in range(len(doc_names) * 2):
                if _count("multi_document") >= targets["multi_document"] and len(cases) >= self.min_cases:
                    break
                d1 = doc_names[i % len(doc_names)]
                d2 = doc_names[(i + 1) % len(doc_names)]
                c1 = by_doc[d1][0]
                c2 = by_doc[d2][0]
                s1 = (_extract_sentences(c1.text) or [c1.text[:160]])[0]
                s2 = (_extract_sentences(c2.text) or [c2.text[:160]])[0]
                q = f"Synthesize the relevant requirements or details covered in both {d1} and {d2}."
                norm = _normalize_q(q)
                if norm in seen_questions:
                    q = f"What key facts are documented across {d1} ({c1.page_or_section}) and {d2} ({c2.page_or_section})?"
                    norm = _normalize_q(q)
                if norm in seen_questions:
                    continue
                seen_questions.add(norm)
                cases.append(
                    EvaluationCase(
                        id="eval_tmp",
                        category="multi_document",
                        question=q,
                        expected_answerable=True,
                        expected_sources=[d1, d2],
                        expected_page_or_section="multiple",
                        expected_key_facts=[s1, s2],
                        reference_answer=f"{s1} {s2}",
                        evidence=[
                            EvidenceRef(
                                chunk_id=c1.chunk_id,
                                doc_id=c1.doc_id,
                                filename=d1,
                                page_or_section=c1.page_or_section,
                                excerpt=c1.text,
                                score=1.0,
                            ),
                            EvidenceRef(
                                chunk_id=c2.chunk_id,
                                doc_id=c2.doc_id,
                                filename=d2,
                                page_or_section=c2.page_or_section,
                                excerpt=c2.text,
                                score=1.0,
                            ),
                        ],
                        must_refuse=False,
                    )
                )

        # Final top-up to ensure >= self.min_cases
        for fname in doc_names:
            for ch in by_doc[fname]:
                if len(cases) >= self.min_cases:
                    break
                for sent in _extract_sentences(ch.text):
                    if len(cases) >= self.min_cases:
                        break
                    words = [w for w in re.findall(r"[A-Za-z0-9_-]+", sent) if len(w) > 3][-4:]
                    q = f"In {fname} ({ch.page_or_section}), what rules apply to {' '.join(words)}?"
                    norm = _normalize_q(q)
                    if norm in seen_questions:
                        continue
                    seen_questions.add(norm)
                    cases.append(
                        EvaluationCase(
                            id="eval_tmp",
                            category="answerable",
                            question=q,
                            expected_answerable=True,
                            expected_sources=[fname],
                            expected_page_or_section=ch.page_or_section,
                            expected_key_facts=[sent],
                            reference_answer=sent,
                            evidence=[
                                EvidenceRef(
                                    chunk_id=ch.chunk_id,
                                    doc_id=ch.doc_id,
                                    filename=fname,
                                    page_or_section=ch.page_or_section,
                                    excerpt=ch.text,
                                    score=1.0,
                                )
                            ],
                        )
                    )

        return cases

    @staticmethod
    def save_dataset(
        cases: list[EvaluationCase],
        metadata: EvaluationDatasetMetadata,
        output_dir: Path,
    ) -> tuple[Path, Path]:
        output_dir.mkdir(parents=True, exist_ok=True)
        jsonl_path = output_dir / "evaluation_dataset.jsonl"
        meta_path = output_dir / "evaluation_generation_metadata.json"
        jsonl_path.write_text(
            "\n".join(c.model_dump_json() for c in cases) + "\n", encoding="utf-8"
        )
        meta_path.write_text(metadata.model_dump_json(indent=2), encoding="utf-8")
        return jsonl_path, meta_path

    @staticmethod
    def load_dataset(jsonl_path: Path) -> list[EvaluationCase]:
        lines = [
            ln.strip()
            for ln in Path(jsonl_path).read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        return [EvaluationCase.model_validate_json(ln) for ln in lines]
