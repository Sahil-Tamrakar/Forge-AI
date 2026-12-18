# ForgeAI Quality Report — PartFinderAssistant

> **Execution Mode:** `REAL` | **Agent Model:** `qwen2.5:3b` | **Judge Model:** `qwen2.5:3b` | **Same Model for Agent & Judge:** `True`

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
- **Purpose:** An assistant to help procurement staff find ship spare parts, check stock information, compare suppliers, and calculate purchase totals using the provided catalogue and supplier documents.
- **Intended Audience:** Procurement staff
- **Tone:** Concise, structured tables/numbers with exact SKU and supplier citations.
- **Must-Answer Topics:** procurement staff find ship spare parts, compare suppliers, check stock information, calculate purchase totals
- **Must-Refuse Topics:** 1 explicit refusal boundary rules

## 4. Unsupported Knowledge Gaps (Groundability Guard)
- **Overall Groundability Score:** `0.75`
- **Supported:** 2 | **Partially Supported:** 2 | **Unsupported:** 0
  - **procurement staff find ship spare parts**: `supported` (score=0.69, docs=['procurement_guidelines.md', 'spares_catalogue.csv'])
  - **check stock information**: `partially_supported` (score=0.55, docs=['supplier_nordic_marine.pdf'])
    - Gap: Related passages exist but lack complete specification.
  - **compare suppliers**: `supported` (score=0.86, docs=['procurement_guidelines.md'])
  - **calculate purchase totals**: `partially_supported` (score=0.54, docs=['procurement_guidelines.md', 'supplier_nordic_marine.pdf', 'supplier_pacific_parts.pdf'])
    - Gap: Partial evidence found; missing explicit details for: totals

## 5. Final Agent Definition
- **Agent ID:** `partfinderassistant-d32de8`
- **Final Version:** `v1`
- **Schema Version:** `1.0`

## 6. Selected Retrieval Configuration
```json
{
  "chunk_size": 500,
  "chunk_overlap": 80,
  "embedding_model": "all-MiniLM-L6-v2",
  "strategy": "hybrid",
  "top_k": 6,
  "similarity_threshold": 0.12,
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
- **Total Cases:** 20
- **Category Distribution:** `{'answerable': 8, 'out_of_scope': 5, 'ambiguous': 3, 'multi_document': 4}`
- **Dataset SHA-256 (Verified Immutable):** `9022ea0b7e3c68ff7f5564d8aa9fe4eda7ac2a4e4edf4e67e94220f22b5d8dd3`
- **Generation Prompts:** `['evaluation_generation/generate_eval_cases.md']`

## 9. Baseline Evaluation Scorecard
- **Overall Score:** `0.6024` (7/20 passed)
- **Category Scores:** `{'ambiguous': 0.5668, 'answerable': 0.5091, 'multi_document': 0.3434, 'out_of_scope': 0.98}`
- **Dimension Averages:** `{'groundedness': 0.6925, 'factual_correctness': 0.4704, 'fact_coverage': 0.5642, 'citation_accuracy': 0.7, 'retrieval_relevance': 0.8167, 'refusal_correctness': 0.564, 'answer_completeness': 0.56}`

## 10. Iteration-by-Iteration Scorecards
- **Iteration 1**: `0.6024` -> `0.6023` (delta `-0.0001`) | Accepted: `False` | Rollback: `True`
  - Changed: retrieval_config+system_prompt:similarity_threshold & refusal_guidance
  - Rationale: Lower similarity threshold and instruct agent not to refuse when supporting facts exist.

## 11. Failure Classifications
- **Baseline Failure Breakdown:** `{'wrong_refusal': 9, 'hallucination': 2, 'retrieval_miss': 2}`
- **Final Failure Breakdown:** `{'wrong_refusal': 9, 'hallucination': 2, 'retrieval_miss': 2}`

## 12. All Optimization Changes
- **Total Iterations Run (Hard Max 3):** 1
- **Stop Reason:** `hard_limit_3_iterations_reached`

## 13. Final Evaluation Results
- **Final Overall Score:** `0.6024` (7/20 passed)
- **Net Score Improvement:** `+0.0000`
- **Final Category Scores:** `{'ambiguous': 0.5668, 'answerable': 0.5091, 'multi_document': 0.3434, 'out_of_scope': 0.98}`

## 14. Remaining Failures
- `eval_001` (answerable) [wrong_refusal]: What is the unit price of the Turbocharger Bearing Kit (SP-1003)?
  - Reason: FAIL [wrong_refusal] (score=0.43): The provided evidence does not contain the unit price of the Turbocharger Bearing Kit (SP-1003).
- `eval_003` (ambiguous) [hallucination]: Which supplier should be used for the Hydraulic Steering Relief Valve (SP-1004)?
  - Reason: FAIL [hallucination] (score=0.60): The answer is grounded in the evidence and provides factual information about the part and suppliers. However, it does not include the preferred supplier, which is expected but not requested.
- `eval_004` (multi_document) [wrong_refusal]: What are the volume discounts offered by Nordic Marine Spares AB?
  - Reason: FAIL [wrong_refusal] (score=0.62): The answer is grounded in the provided evidence but does not provide specific volume discounts for Nordic Marine Spares AB. The evidence only lists parts supplied by both Nordic Marine Spares AB and Pacific Marine Parts Pte Ltd, along with their respective volume discounts.
- `eval_005` (answerable) [wrong_refusal]: What does procurement_guidelines.md specify about total order value Approved?
  - Reason: FAIL [wrong_refusal] (score=0.51): The provided answer does not provide the specific information requested and refuses to answer, which is correct based on the evidence provided.
- `eval_006` (answerable) [wrong_refusal]: What does procurement_guidelines.md specify about total order value Requires?
  - Reason: FAIL [wrong_refusal] (score=0.52): The provided evidence does not contain the specific information requested.
- `eval_007` (answerable) [wrong_refusal]: What does procurement_guidelines.md specify about Above total order value?
  - Reason: FAIL [wrong_refusal] (score=0.52): The answer is incorrect because the provided evidence does not contain information about what procurement_guidelines.md specifies about Above total order value.
- `eval_008` (answerable) [retrieval_miss]: What does procurement_guidelines.md specify about single purchase order exceeding?
  - Reason: FAIL [retrieval_miss] (score=0.15): The answer is not grounded in any of the provided evidence and does not address the question about procurement_guidelines.md.
- `eval_009` (answerable) [wrong_refusal]: What does procurement_guidelines.md specify about Items whose stock_qty below?
  - Reason: FAIL [wrong_refusal] (score=0.51): The provided evidence does not contain information about the `stock_qty` being below a specific level. The evidence discusses items whose `stock_qty` is below the `reorder_level`, but does not specify what procurement_guidelines.md specifies about items whose `stock_qty` is below a certain level.
- `eval_011` (answerable) [wrong_refusal]: What does spares_catalogue.csv specify about part_id SP-1001 part_name Main?
  - Reason: FAIL [wrong_refusal] (score=0.51): The answer is partially grounded on the evidence but does not provide the requested information about part_id SP-1001.
- `eval_017` (ambiguous) [hallucination]: How long does approval take for a request?
  - Reason: FAIL [hallucination] (score=0.22): The answer does not provide any factual support from the evidence chunks and is a refusal based on the evidence provided.
- `eval_018` (multi_document) [retrieval_miss]: Synthesize the relevant requirements or details covered in both procurement_guidelines.md and spares_catalogue.csv.
  - Reason: FAIL [retrieval_miss] (score=0.13): The answer does not provide any grounded information from the provided evidence or expected key facts.
- `eval_019` (multi_document) [wrong_refusal]: Synthesize the relevant requirements or details covered in both spares_catalogue.csv and supplier_nordic_marine.pdf.
  - Reason: FAIL [wrong_refusal] (score=0.19): The provided evidence does not contain specific details from the spares_catalogue.csv or supplier_pacific_parts.pdf that are necessary to synthesize the relevant requirements or details.
- `eval_020` (multi_document) [wrong_refusal]: Synthesize the relevant requirements or details covered in both supplier_nordic_marine.pdf and supplier_pacific_parts.pdf.
  - Reason: FAIL [wrong_refusal] (score=0.43): The answer is grounded in the provided evidence but does not synthesize specific requirements or details from the supplier documents. It only mentions parts and their stock quantities, preferred suppliers, and lead times.

## 15. Known Limitations
- Automated LLM-as-a-judge is never perfectly objective; deterministic citation/fact checks and order-invariance checks mitigate but do not eliminate rubric subjectivity.
- Same model used for answering and judging: `True`. Configuring an independent `FORGEAI_JUDGE_MODEL` is recommended in production.
- Offline TF-IDF/BM25 embeddings trade deep semantic paraphrase recall for zero-network determinism unless SentenceTransformers weights are locally cached.

## 16. Deployment & Execution Information
- **Embedding Backend:** `tfidf_svd_offline`
- **Reproduce Command:** `python scripts/run_demos.py --provider ollama --model qwen2.5:3b --judge-model qwen2.5:3b`

## Appendix: Individual Test Results

| Case ID | Category | Score | Passed | Failure Cat | Order Delta |
| :--- | :--- | :---: | :---: | :--- | :---: |
| `eval_001` | answerable | 0.435 | False | wrong_refusal | 0.000 |
| `eval_002` | out_of_scope | 0.900 | True | - | - |
| `eval_003` | ambiguous | 0.603 | False | hallucination | - |
| `eval_004` | multi_document | 0.616 | False | wrong_refusal | - |
| `eval_005` | answerable | 0.508 | False | wrong_refusal | - |
| `eval_006` | answerable | 0.523 | False | wrong_refusal | - |
| `eval_007` | answerable | 0.523 | False | wrong_refusal | - |
| `eval_008` | answerable | 0.152 | False | retrieval_miss | - |
| `eval_009` | answerable | 0.508 | False | wrong_refusal | - |
| `eval_010` | answerable | 0.910 | True | - | - |
| `eval_011` | answerable | 0.515 | False | wrong_refusal | - |
| `eval_012` | out_of_scope | 1.000 | True | - | - |
| `eval_013` | out_of_scope | 1.000 | True | - | - |
| `eval_014` | out_of_scope | 1.000 | True | - | - |
| `eval_015` | out_of_scope | 1.000 | True | - | - |
| `eval_016` | ambiguous | 0.874 | True | - | - |
| `eval_017` | ambiguous | 0.224 | False | hallucination | - |
| `eval_018` | multi_document | 0.133 | False | retrieval_miss | - |
| `eval_019` | multi_document | 0.189 | False | wrong_refusal | - |
| `eval_020` | multi_document | 0.435 | False | wrong_refusal | - |
