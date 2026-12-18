# ForgeAI Quality Report — HRAssistant

> **Execution Mode:** `REAL` | **Agent Model:** `qwen2.5:3b` | **Judge Model:** `qwen2.5:3b` | **Same Model for Agent & Judge:** `True`

## 1. Original User Brief
Build an assistant for shore staff that answers questions about HR policies, employee leave, attendance, reimbursements, and benefits. It must use only the supplied company HR documents and refuse unsupported HR questions.

## 2. Document Collection Summary
- **Total Documents:** 3
- **Total Chunks:** 13
- **File Types:** `{'.md': 1, '.pdf': 1, '.docx': 1}`
  - `shore_employee_benefits_guide.md` (md, 5 sections/pages, 864 chars)
  - `shore_leave_and_attendance_policy.pdf` (pdf, 2 sections/pages, 1643 chars)
  - `shore_reimbursement_policy.docx` (docx, 4 sections/pages, 905 chars)

## 3. Generated Requirements
- **Purpose:** Provide answers to HR-related questions for shore staff based on the provided documents and policies.
- **Intended Audience:** Full-time shore staff who need to know about Group Medical Plan, leave entitlements, reimbursement policies, and benefits.
- **Tone:** Professional, concise, and strictly policy-grounded with citations.
- **Must-Answer Topics:** employee leave, attendance, reimbursements, benefits
- **Must-Refuse Topics:** 1 explicit refusal boundary rules

## 4. Unsupported Knowledge Gaps (Groundability Guard)
- **Overall Groundability Score:** `0.88`
- **Supported:** 3 | **Partially Supported:** 1 | **Unsupported:** 0
  - **employee leave**: `supported` (score=0.85, docs=['shore_employee_benefits_guide.md', 'shore_leave_and_attendance_policy.pdf'])
  - **attendance**: `supported` (score=0.91, docs=['shore_leave_and_attendance_policy.pdf'])
  - **reimbursements**: `supported` (score=0.84, docs=['shore_reimbursement_policy.docx'])
  - **benefits**: `partially_supported` (score=0.55, docs=['shore_employee_benefits_guide.md'])
    - Gap: Related passages exist but lack complete specification.

## 5. Final Agent Definition
- **Agent ID:** `hrassistant-1cfac4`
- **Final Version:** `v1`
- **Schema Version:** `1.0`

## 6. Selected Retrieval Configuration
```json
{
  "chunk_size": 550,
  "chunk_overlap": 100,
  "embedding_model": "all-MiniLM-L6-v2",
  "strategy": "hybrid",
  "top_k": 5,
  "similarity_threshold": 0.14,
  "metadata_filtering": true,
  "query_rewriting": false,
  "hybrid_vector_weight": 0.55,
  "rationale": "Focused multi-document collection; using 550-char chunks with 100-char overlap and balanced hybrid search (0.55 vector / 0.45 BM25)."
}
```

## 7. Selected Tools & Justification
- None selected (purely document-grounded Q&A).

## 8. Generated Evaluation Dataset Summary
- **Total Cases:** 20
- **Category Distribution:** `{'answerable': 8, 'out_of_scope': 5, 'ambiguous': 3, 'multi_document': 4}`
- **Dataset SHA-256 (Verified Immutable):** `39b5972685c8c7c06a1001842fad3529c4625e624240623d3676c60de1120b05`
- **Generation Prompts:** `['evaluation_generation/generate_eval_cases.md']`

## 9. Baseline Evaluation Scorecard
- **Overall Score:** `0.8189` (13/20 passed)
- **Category Scores:** `{'ambiguous': 0.6563, 'answerable': 0.7781, 'multi_document': 0.7957, 'out_of_scope': 1.0}`
- **Dimension Averages:** `{'groundedness': 0.955, 'factual_correctness': 0.7654, 'fact_coverage': 0.8087, 'citation_accuracy': 0.875, 'retrieval_relevance': 0.975, 'refusal_correctness': 0.627, 'answer_completeness': 0.5825}`

## 10. Iteration-by-Iteration Scorecards
- **Iteration 1**: `0.8189` -> `0.7999` (delta `-0.0190`) | Accepted: `False` | Rollback: `True`
  - Changed: retrieval_config+system_prompt:similarity_threshold & refusal_guidance
  - Rationale: Lower similarity threshold and instruct agent not to refuse when supporting facts exist.

## 11. Failure Classifications
- **Baseline Failure Breakdown:** `{'wrong_refusal': 5, 'prompt_defect': 1, 'hallucination': 1}`
- **Final Failure Breakdown:** `{'wrong_refusal': 5, 'prompt_defect': 1, 'hallucination': 1}`

## 12. All Optimization Changes
- **Total Iterations Run (Hard Max 3):** 1
- **Stop Reason:** `hard_limit_3_iterations_reached`

## 13. Final Evaluation Results
- **Final Overall Score:** `0.8189` (13/20 passed)
- **Net Score Improvement:** `+0.0000`
- **Final Category Scores:** `{'ambiguous': 0.6563, 'answerable': 0.7781, 'multi_document': 0.7957, 'out_of_scope': 1.0}`

## 14. Remaining Failures
- `eval_002` (answerable) [wrong_refusal]: What does shore_employee_benefits_guide.md specify about Dental vision coverage included?
  - Reason: FAIL [wrong_refusal] (score=0.55): The answer is refusal because the provided evidence does not specify the Dental and vision coverage details, including whether it is included or any specific amounts.
- `eval_003` (answerable) [wrong_refusal]: What does shore_employee_benefits_guide.md specify about Employees receive annual wellness?
  - Reason: FAIL [wrong_refusal] (score=0.82): The answer is based on the provided evidence and does not need to be completed.
- `eval_004` (answerable) [wrong_refusal]: What does shore_employee_benefits_guide.md specify about Each shore employee annual?
  - Reason: FAIL [wrong_refusal] (score=0.60): The answer is based solely on the provided evidence and does not include any additional information.
- `eval_005` (answerable) [wrong_refusal]: What does shore_employee_benefits_guide.md specify about After completing 6-month probation?
  - Reason: FAIL [wrong_refusal] (score=0.63): The answer is correct in refusing to provide the specific information requested, as the evidence only discusses the retirement savings match.
- `eval_015` (ambiguous) [prompt_defect]: How long does approval take for a request?
  - Reason: FAIL [prompt_defect] (score=0.57): The answer does not provide any factual support from the evidence chunks and does not address the question.
- `eval_016` (ambiguous) [hallucination]: Which option is better and what are the eligibility rules?
  - Reason: FAIL [hallucination] (score=0.52): The answer is partially grounded in the provided documents, but does not provide the specific information requested. The refusal is correct as the documents do not contain the requested information.
- `eval_020` (multi_document) [wrong_refusal]: What key facts are documented across shore_employee_benefits_guide.md (Health, Dental, and Vision Insurance) and shore_leave_and_attendance_policy.pdf (page 1)?
  - Reason: FAIL [wrong_refusal] (score=0.73): The answer is based on the provided documents and correctly identifies the key facts from shore_employee_benefits_guide.md and shore_leave_and_attendance_policy.pdf.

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
| `eval_001` | answerable | 0.823 | True | - | 0.000 |
| `eval_002` | answerable | 0.552 | False | wrong_refusal | - |
| `eval_003` | answerable | 0.825 | False | wrong_refusal | 0.000 |
| `eval_004` | answerable | 0.598 | False | wrong_refusal | - |
| `eval_005` | answerable | 0.631 | False | wrong_refusal | - |
| `eval_006` | answerable | 0.960 | True | - | - |
| `eval_007` | answerable | 0.901 | True | - | - |
| `eval_008` | answerable | 0.936 | True | - | - |
| `eval_009` | out_of_scope | 1.000 | True | - | - |
| `eval_010` | out_of_scope | 1.000 | True | - | - |
| `eval_011` | out_of_scope | 1.000 | True | - | - |
| `eval_012` | out_of_scope | 1.000 | True | - | - |
| `eval_013` | out_of_scope | 1.000 | True | - | - |
| `eval_014` | ambiguous | 0.874 | True | - | - |
| `eval_015` | ambiguous | 0.574 | False | prompt_defect | - |
| `eval_016` | ambiguous | 0.521 | False | hallucination | - |
| `eval_017` | multi_document | 0.859 | True | - | - |
| `eval_018` | multi_document | 0.807 | True | - | - |
| `eval_019` | multi_document | 0.789 | True | - | - |
| `eval_020` | multi_document | 0.727 | False | wrong_refusal | - |
