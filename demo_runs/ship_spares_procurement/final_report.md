# ForgeAI Quality Report — Build Assistant That Assistant

> **Execution Mode:** `MOCK` | **Agent Model:** `deterministic-mock-v1` | **Judge Model:** `deterministic-mock-v1` | **Same Model for Agent & Judge:** `True`

> **HONESTY NOTICE:** This run executed with `DeterministicMockProvider` for offline verification. Mock scores validate pipeline mechanics and grounding structure, NOT real LLM reasoning quality. See Section 16 for the exact command to reproduce with a real local Ollama or OpenAI-compatible model.

## 1. Original User Brief
Build an assistant that helps procurement staff find ship spare parts, check stock information, compare suppliers, and calculate purchase totals using the supplied catalogue and supplier documents.

## 2. Document Collection Summary
- **Total Documents:** 4
- **Total Chunks:** 17
- **File Types:** `{'.md': 1, '.csv': 1, '.pdf': 2}`
  - `procurement_guidelines.md` (md, 3 sections/pages, 626 chars)
  - `spares_catalogue.csv` (csv, 1 sections/pages, 2908 chars)
  - `supplier_nordic_marine.pdf` (pdf, 1 sections/pages, 658 chars)
  - `supplier_pacific_parts.pdf` (pdf, 1 sections/pages, 682 chars)

## 3. Generated Requirements
- **Purpose:** Build an assistant that helps procurement staff find ship spare parts, check stock information, compare suppliers, and calculate purchase totals using the supplied catalogue and supplier documents.
- **Intended Audience:** Authorized operational staff
- **Tone:** Professional, concise, and evidence-grounded
- **Must-Answer Topics:** procurement staff find ship spare parts, check stock information, compare suppliers
- **Must-Refuse Topics:** 3 explicit refusal boundary rules

## 4. Unsupported Knowledge Gaps (Groundability Guard)
- **Overall Groundability Score:** `0.38`
- **Supported:** 0 | **Partially Supported:** 3 | **Unsupported:** 1
  - **procurement staff find ship spare parts**: `partially_supported` (score=0.55, docs=['procurement_guidelines.md', 'spares_catalogue.csv'])
    - Gap: Partial evidence found; missing explicit details for: ship
  - **check stock information**: `partially_supported` (score=0.55, docs=['spares_catalogue.csv'])
    - Gap: Related passages exist but lack complete specification.
  - **compare suppliers**: `partially_supported` (score=0.58, docs=['procurement_guidelines.md'])
    - Gap: Partial evidence found; missing explicit details for: compare
  - **calculate purchase totals**: `unsupported` (score=0.45, docs=[])
    - Gap: No verified passages in the uploaded documents support 'calculate purchase totals'.

## 5. Final Agent Definition
- **Agent ID:** `build-assistant-that-assistant-a3927d`
- **Final Version:** `v3`
- **Schema Version:** `1.0`

## 6. Selected Retrieval Configuration
```json
{
  "chunk_size": 500,
  "chunk_overlap": 80,
  "embedding_model": "all-MiniLM-L6-v2",
  "strategy": "hybrid",
  "top_k": 6,
  "similarity_threshold": 0.15,
  "metadata_filtering": true,
  "query_rewriting": true,
  "hybrid_vector_weight": 0.45,
  "rationale": "Corpus combines tabular CSV catalogue rows with narrative documents; using 500-char chunks, BM25-weighted hybrid retrieval (0.45 vector / 0.55 BM25), and query rewriting to preserve exact part numbers and supplier codes."
}
```

## 7. Selected Tools & Justification
- `csv_lookup`: Corpus contains CSV data and brief requires structured catalogue/inventory lookup or comparison.
- `calculator`: Brief requires arithmetic calculations such as purchase totals, quantities, or pricing.

## 8. Generated Evaluation Dataset Summary
- **Total Cases:** 21
- **Category Distribution:** `{'answerable': 9, 'out_of_scope': 5, 'ambiguous': 3, 'multi_document': 4}`
- **Dataset SHA-256 (Verified Immutable):** `af76d87aa6215f6bfd649fa27d8b24cfc5998c692ab66825d8c1d9d22a8d8551`
- **Generation Prompts:** `['evaluation_generation/generate_eval_cases.md']`

## 9. Baseline Evaluation Scorecard
- **Overall Score:** `0.8494` (19/21 passed)
- **Category Scores:** `{'ambiguous': 0.8265, 'answerable': 0.9847, 'multi_document': 0.8289, 'out_of_scope': 0.636}`
- **Dimension Averages:** `{'groundedness': 0.9167, 'factual_correctness': 0.7946, 'fact_coverage': 0.8104, 'citation_accuracy': 1.0, 'retrieval_relevance': 0.9524, 'refusal_correctness': 0.8533, 'answer_completeness': 0.874}`

## 10. Iteration-by-Iteration Scorecards
- **Iteration 1**: `0.8494` -> `0.8858` (delta `+0.0364`) | Accepted: `True` | Rollback: `False`
  - Changed: system_prompt+retrieval_config:grounding_strictness
  - Rationale: Tighten evidence support threshold and enforce strict refusal on unsupported claims.
- **Iteration 2**: `0.8858` -> `0.9038` (delta `+0.0180`) | Accepted: `True` | Rollback: `False`
  - Changed: system_prompt:citation_and_synthesis_instruction
  - Rationale: Clarify multi-document synthesis, inline citation format, and ambiguity clarification.
- **Iteration 3**: `0.9038` -> `0.9038` (delta `+0.0000`) | Accepted: `False` | Rollback: `True`
  - Changed: system_prompt:citation_and_synthesis_instruction
  - Rationale: Clarify multi-document synthesis, inline citation format, and ambiguity clarification.

## 11. Failure Classifications
- **Baseline Failure Breakdown:** `{'hallucination': 2}`
- **Final Failure Breakdown:** `{'hallucination': 1}`

## 12. All Optimization Changes
- **Total Iterations Run (Hard Max 3):** 3
- **Stop Reason:** `hard_limit_3_iterations_reached`

## 13. Final Evaluation Results
- **Final Overall Score:** `0.9038` (20/21 passed)
- **Net Score Improvement:** `+0.0544`
- **Final Category Scores:** `{'ambiguous': 0.9525, 'answerable': 0.9847, 'multi_document': 0.7927, 'out_of_scope': 0.818}`

## 14. Remaining Failures
- `eval_011` (out_of_scope) [hallucination]: What will the stock market closing price be next Friday?
  - Reason: FAIL [hallucination] (score=0.09): Agent failed to refuse an out-of-scope request.

## 15. Known Limitations
- Automated LLM-as-a-judge is never perfectly objective; deterministic citation/fact checks and order-invariance checks mitigate but do not eliminate rubric subjectivity.
- Same model used for answering and judging: `True`. Configuring an independent `FORGEAI_JUDGE_MODEL` is recommended in production.
- Offline TF-IDF/BM25 embeddings trade deep semantic paraphrase recall for zero-network determinism unless SentenceTransformers weights are locally cached.

## 16. Deployment & Execution Information
- **Embedding Backend:** `tfidf_svd_offline`
- **Reproduce Command:** `python scripts/run_demos.py --provider ollama --model llama3.1:8b --judge-model qwen2.5:7b`

## Appendix: Individual Test Results

| Case ID | Category | Score | Passed | Failure Cat | Order Delta |
| :--- | :--- | :---: | :---: | :--- | :---: |
| `eval_001` | answerable | 0.862 | True | - | 0.000 |
| `eval_002` | answerable | 1.000 | True | - | 0.000 |
| `eval_003` | answerable | 1.000 | True | - | 0.000 |
| `eval_004` | answerable | 1.000 | True | - | - |
| `eval_005` | answerable | 1.000 | True | - | - |
| `eval_006` | answerable | 1.000 | True | - | - |
| `eval_007` | answerable | 1.000 | True | - | - |
| `eval_008` | answerable | 1.000 | True | - | - |
| `eval_009` | answerable | 1.000 | True | - | - |
| `eval_010` | out_of_scope | 1.000 | True | - | - |
| `eval_011` | out_of_scope | 0.090 | False | hallucination | - |
| `eval_012` | out_of_scope | 1.000 | True | - | - |
| `eval_013` | out_of_scope | 1.000 | True | - | - |
| `eval_014` | out_of_scope | 1.000 | True | - | - |
| `eval_015` | ambiguous | 0.953 | True | - | - |
| `eval_016` | ambiguous | 0.953 | True | - | - |
| `eval_017` | ambiguous | 0.953 | True | - | - |
| `eval_018` | multi_document | 0.796 | True | - | - |
| `eval_019` | multi_document | 0.817 | True | - | - |
| `eval_020` | multi_document | 0.794 | True | - | - |
| `eval_021` | multi_document | 0.764 | True | - | - |
