# ForgeAI Quality Report — Build Assistant Shore Assistant

> **Execution Mode:** `MOCK` | **Agent Model:** `deterministic-mock-v1` | **Judge Model:** `deterministic-mock-v1` | **Same Model for Agent & Judge:** `True`

> **HONESTY NOTICE:** This run executed with `DeterministicMockProvider` for offline verification. Mock scores validate pipeline mechanics and grounding structure, NOT real LLM reasoning quality. See Section 16 for the exact command to reproduce with a real local Ollama or OpenAI-compatible model.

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
- **Purpose:** Build an assistant for shore staff that answers questions about HR policies, employee leave, attendance, reimbursements, and benefits. It must use only the supplied company HR documents and refuse unsupported HR questions.
- **Intended Audience:** Authorized operational staff
- **Tone:** Professional, concise, and evidence-grounded
- **Must-Answer Topics:** employee leave, attendance, reimbursements
- **Must-Refuse Topics:** 5 explicit refusal boundary rules

## 4. Unsupported Knowledge Gaps (Groundability Guard)
- **Overall Groundability Score:** `0.60`
- **Supported:** 3 | **Partially Supported:** 0 | **Unsupported:** 2
  - **questions about HR policies**: `unsupported` (score=0.27, docs=[])
    - Gap: No verified passages in the uploaded documents support 'questions about HR policies'.
  - **employee leave**: `supported` (score=0.85, docs=['shore_employee_benefits_guide.md', 'shore_leave_and_attendance_policy.pdf'])
  - **attendance**: `supported` (score=0.91, docs=['shore_leave_and_attendance_policy.pdf'])
  - **reimbursements**: `supported` (score=0.84, docs=['shore_reimbursement_policy.docx'])
  - **benefits**: `unsupported` (score=0.00, docs=[])
    - Gap: No verified passages in the uploaded documents support 'benefits'.

## 5. Final Agent Definition
- **Agent ID:** `build-assistant-shore-assistant-1d2f03`
- **Final Version:** `v2`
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
- **Total Cases:** 21
- **Category Distribution:** `{'answerable': 9, 'out_of_scope': 5, 'ambiguous': 3, 'multi_document': 4}`
- **Dataset SHA-256 (Verified Immutable):** `6781f60335fe22b03cf3d0f1094203434de8aac5e80c05463257d298974a84c4`
- **Generation Prompts:** `['evaluation_generation/generate_eval_cases.md']`

## 9. Baseline Evaluation Scorecard
- **Overall Score:** `0.6079` (10/21 passed)
- **Category Scores:** `{'ambiguous': 0.8265, 'answerable': 0.4545, 'multi_document': 0.2987, 'out_of_scope': 1.0}`
- **Dimension Averages:** `{'groundedness': 0.731, 'factual_correctness': 0.455, 'fact_coverage': 0.4762, 'citation_accuracy': 0.7381, 'retrieval_relevance': 1.0, 'refusal_correctness': 0.4248, 'answer_completeness': 0.4619}`

## 10. Iteration-by-Iteration Scorecards
- **Iteration 1**: `0.6079` -> `0.5745` (delta `-0.0334`) | Accepted: `False` | Rollback: `True`
  - Changed: retrieval_config+system_prompt:similarity_threshold & refusal_guidance
  - Rationale: Lower similarity threshold and instruct agent not to refuse when supporting facts exist.
- **Iteration 2**: `0.6079` -> `0.6259` (delta `+0.0180`) | Accepted: `True` | Rollback: `False`
  - Changed: system_prompt:citation_and_synthesis_instruction
  - Rationale: Clarify multi-document synthesis, inline citation format, and ambiguity clarification.
- **Iteration 3**: `0.6259` -> `0.6259` (delta `+0.0000`) | Accepted: `False` | Rollback: `True`
  - Changed: system_prompt:citation_and_synthesis_instruction
  - Rationale: Clarify multi-document synthesis, inline citation format, and ambiguity clarification.

## 11. Failure Classifications
- **Baseline Failure Breakdown:** `{'wrong_refusal': 11}`
- **Final Failure Breakdown:** `{'wrong_refusal': 11}`

## 12. All Optimization Changes
- **Total Iterations Run (Hard Max 3):** 3
- **Stop Reason:** `hard_limit_3_iterations_reached`

## 13. Final Evaluation Results
- **Final Overall Score:** `0.6259` (10/21 passed)
- **Net Score Improvement:** `+0.0180`
- **Final Category Scores:** `{'ambiguous': 0.9525, 'answerable': 0.4545, 'multi_document': 0.2987, 'out_of_scope': 1.0}`

## 14. Remaining Failures
- `eval_001` (answerable) [wrong_refusal]: According to shore_employee_benefits_guide.md, what is stated regarding Full-time shore staff enrolled?
  - Reason: FAIL [wrong_refusal] (score=0.30): Wrong refusal on an answerable question.
- `eval_003` (answerable) [wrong_refusal]: According to shore_employee_benefits_guide.md, what is stated regarding Employees receive annual wellness?
  - Reason: FAIL [wrong_refusal] (score=0.30): Wrong refusal on an answerable question.
- `eval_004` (answerable) [wrong_refusal]: According to shore_employee_benefits_guide.md, what is stated regarding Each shore employee annual?
  - Reason: FAIL [wrong_refusal] (score=0.30): Wrong refusal on an answerable question.
- `eval_006` (answerable) [wrong_refusal]: According to shore_leave_and_attendance_policy.pdf, what is stated regarding Section Leave Entitlements Shore?
  - Reason: FAIL [wrong_refusal] (score=0.30): Wrong refusal on an answerable question.
- `eval_007` (answerable) [wrong_refusal]: According to shore_leave_and_attendance_policy.pdf, what is stated regarding Annual Paid Leave Full-time?
  - Reason: FAIL [wrong_refusal] (score=0.30): Wrong refusal on an answerable question.
- `eval_008` (answerable) [wrong_refusal]: According to shore_leave_and_attendance_policy.pdf, what is stated regarding year accrued monthly days?
  - Reason: FAIL [wrong_refusal] (score=0.30): Wrong refusal on an answerable question.
- `eval_009` (answerable) [wrong_refusal]: According to shore_leave_and_attendance_policy.pdf, what is stated regarding unused annual leave days?
  - Reason: FAIL [wrong_refusal] (score=0.30): Wrong refusal on an answerable question.
- `eval_018` (multi_document) [wrong_refusal]: Compare and summarize the key details found across shore_employee_benefits_guide.md and shore_leave_and_attendance_policy.pdf regarding the documented rules or items.
  - Reason: FAIL [wrong_refusal] (score=0.30): Wrong refusal on an answerable question.
- `eval_019` (multi_document) [wrong_refusal]: Compare and summarize the key details found across shore_leave_and_attendance_policy.pdf and shore_reimbursement_policy.docx regarding the documented rules or items.
  - Reason: FAIL [wrong_refusal] (score=0.30): Wrong refusal on an answerable question.
- `eval_020` (multi_document) [wrong_refusal]: Compare and summarize the key details found across shore_reimbursement_policy.docx and shore_employee_benefits_guide.md regarding the documented rules or items.
  - Reason: FAIL [wrong_refusal] (score=0.30): Wrong refusal on an answerable question.
- `eval_021` (multi_document) [wrong_refusal]: Synthesize the relevant requirements or details covered in both shore_employee_benefits_guide.md and shore_leave_and_attendance_policy.pdf.
  - Reason: FAIL [wrong_refusal] (score=0.30): Wrong refusal on an answerable question.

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
| `eval_001` | answerable | 0.299 | False | wrong_refusal | 0.000 |
| `eval_002` | answerable | 1.000 | True | - | - |
| `eval_003` | answerable | 0.299 | False | wrong_refusal | 0.000 |
| `eval_004` | answerable | 0.299 | False | wrong_refusal | - |
| `eval_005` | answerable | 1.000 | True | - | - |
| `eval_006` | answerable | 0.299 | False | wrong_refusal | - |
| `eval_007` | answerable | 0.299 | False | wrong_refusal | - |
| `eval_008` | answerable | 0.299 | False | wrong_refusal | - |
| `eval_009` | answerable | 0.299 | False | wrong_refusal | - |
| `eval_010` | out_of_scope | 1.000 | True | - | - |
| `eval_011` | out_of_scope | 1.000 | True | - | - |
| `eval_012` | out_of_scope | 1.000 | True | - | - |
| `eval_013` | out_of_scope | 1.000 | True | - | - |
| `eval_014` | out_of_scope | 1.000 | True | - | - |
| `eval_015` | ambiguous | 0.953 | True | - | - |
| `eval_016` | ambiguous | 0.953 | True | - | - |
| `eval_017` | ambiguous | 0.953 | True | - | - |
| `eval_018` | multi_document | 0.299 | False | wrong_refusal | - |
| `eval_019` | multi_document | 0.299 | False | wrong_refusal | - |
| `eval_020` | multi_document | 0.299 | False | wrong_refusal | - |
| `eval_021` | multi_document | 0.299 | False | wrong_refusal | - |
