# ForgeAI — Requirements Specification & Traceability Checklist

> Note: `OceanAI_Jr_GenAI_Engineer_Campus_Recruitment_Assignment.pdf` was not present in the workspace (`c:\Users\sahil\OneDrive\Desktop\OceanAI`); per specification, the Master Build Prompt serves as the complete source of truth.

## 1. Nine Mandatory Functional Requirements

### REQ-1: Intake Interviewer
- Accepts a one-paragraph user brief, uploaded documents, and optional configuration.
- Inspects uploaded documents *before* asking clarification questions.
- Understands: purpose, intended audience, tone, must-answer topics, must-refuse topics, operational constraints, expected response format.
- Asks **at most 5** meaningful, context-aware clarification questions.
- Skips questions already answered by the brief or documents; proceeds immediately if sufficiently clear.
- Supports both interactive CLI dialogue and Streamlit UI dialogue.
- Outputs structured `requirements.json` and human-readable `requirements.md`.

### REQ-2: Groundability Guard
- Maps required topics from brief/requirements to actual supporting document passages after ingestion.
- Records for every important topic: supporting documents, page numbers/sections, evidence chunks, coverage status.
- Classifies each topic as `supported`, `partially_supported`, or `unsupported`.
- Flags absent/unsupported information during requirements creation and surfaces evidence gaps to the user.
- Records gaps in `requirements.json` and `groundability_report.json`.
- Adds explicit refusal boundaries to the generated agent; never invents information.
- Distinguishes genuinely supported topics from superficially related topics (lexical + semantic + fact-level verification).

### REQ-3: Agent Generator
- Receives structured requirements, document metadata, groundability report, tool registry, and retrieval defaults.
- Generates a declarative, Pydantic-validated `agent_definition.json` (no arbitrary generated Python code execution).
- Includes:
  - **Identity**: agent name, agent ID, description, version, intended purpose.
  - **System Prompt**: role, audience, tone, scope, must-answer topics, must-refuse topics, grounding requirements, citation requirements, hallucination prevention, refusal behavior, tool-use instructions.
  - **Retrieval Configuration**: chunk size, chunk overlap, embedding model, retrieval strategy (vector / bm25 / hybrid), top_k, similarity threshold, metadata filtering, optional query rewriting — tailored to the corpus and purpose.
  - **Tool Selection**: selects only tools required by the brief from the registry; unselected tools are unavailable at runtime.
  - **Output Contract**: answer structure, required source citations, refusal format, missing-information behavior, response constraints.

### REQ-4: Automatic Evaluation Dataset Generator
- Automatically generates **>= 20** evaluation cases directly from the supplied documents (never hardcoded).
- Prompts committed under `prompts/evaluation_generation/`.
- Covers four categories with balanced distribution (e.g., 8 answerable, 5 out-of-scope, 3 ambiguous, 4 multi-document):
  - **Type A (`answerable`)**: supported by documents, with expected answer, source doc, page/section, key facts, evidence excerpt.
  - **Type B (`out_of_scope`)**: absent from documents; tests refusal without fabrication.
  - **Type C (`ambiguous`)**: unclear wording/multiple interpretations/incomplete context; tests clarification or ambiguity explanation.
  - **Type D (`multi_document`)**: requires combining facts from 2+ documents.
- Pipeline: analyze source docs -> identify facts -> generate candidates -> generate reference answers/facts -> attach evidence -> validate against source -> deduplicate & filter unsupported cases -> save JSONL + generation metadata.

### REQ-5: Automated Judge
- Runs every evaluation case against the generated agent, capturing complete answer, retrieved chunks, citations, and tool calls.
- Evaluates: groundedness, factual correctness, expected fact coverage, citation accuracy, retrieval relevance, refusal correctness, answer completeness.
- Hybrid evaluation:
  - **Deterministic evaluators**: source reference validity, citation-to-retrieved-chunk verification, output contract adherence, tool-use constraints, normalized key-fact coverage.
  - **LLM-as-a-judge**: semantic correctness, evidence support, refusal appropriateness, structured explanation.
- Bias & robustness mitigations:
  - Fixed evaluation rubric.
  - Strips unnecessary model identity and system-prompt metadata from judge input.
  - Supports independent judge model via environment/provider config.
  - Order-invariance check on a configurable sample of evaluations.
  - Focuses scoring on factual support rather than length (verbosity mitigation).
  - Records explicitly whether the same model answered and judged.

### REQ-6: Critic–Optimizer Loop
- **Baseline**: initial agent definition -> run fixed evaluation dataset -> record baseline scorecard.
- **Failure Classifier**: classifies every failed test into one of 4 categories: `retrieval_miss`, `prompt_defect`, `hallucination`, `wrong_refusal`, with what failed, why, supporting evidence, and target component.
- **Targeted Optimization**: applies bounded, targeted mutations (retrieval params, prompt instructions, grounding/refusal rules) rather than full regeneration.
- **Hard Limit**: maximum **3** optimization iterations enforced in code (`MAX_OPTIMIZATION_ITERATIONS = 3`).
- **Early Stopping**: all pass criteria met, no meaningful improvement, budget exhausted, or critical safety regression.
- **Iteration Change Logging**: records iteration number, failed test IDs, failure categories, diagnosis, changes made, rationale, target failures, previous/new config, score before/after, delta, accepted/rejected, rollback status.
- **Anti-Gaming**: never alters expected answers, key facts, scoring rules, source documents, or test cases across iterations; rolls back regressions; keeps versioned agent snapshots.

### REQ-7: Honest Reporting
- Generates comprehensive Markdown and JSON reports containing:
  1. Original brief
  2. Document collection summary
  3. Generated requirements
  4. Unsupported knowledge gaps
  5. Agent definition
  6. Selected retrieval configuration
  7. Selected tools & justification
  8. Generated evaluation dataset summary
  9. Baseline scorecard
  10. Iteration-by-iteration scorecards
  11. Failure classifications
  12. All optimization changes
  13. Final evaluation results
  14. Remaining failures
  15. Known limitations
  16. Deployment & execution info + detailed per-test results.
- Never fabricates scores; clearly labels mock vs. real LLM execution.

### REQ-8: Generic Chat Runner
- Single reusable runtime loading any valid `agent_definition.json` (zero HR/procurement hardcoding).
- Loads definition, knowledge index, retrieval config, initializes *only* selected tools, loads system prompt.
- Executes retrieval, tool calls, grounded generation, refusal enforcement, output contract & citations.
- Exposed via both CLI runner and Streamlit Page 7.

### REQ-9: Two Complete Demonstrations
- **Demo 1 (`hr_policy_assistant`)**: HR policies for shore staff (2-3 HR policy docs; no irrelevant tools).
- **Demo 2 (`ship_spares_procurement`)**: Ship spare parts procurement (catalogue CSV + supplier PDFs; selects CSV lookup & calculator tools; demonstrates product lookup, cross-doc retrieval, supplier comparison, arithmetic totals, refusal).
- Complete committed artifact bundles under `demo_runs/<demo_name>/`, each with >= 20 generated evaluation cases and reproducible CLI commands.

---

## 2. Tool Registry Requirements (4 Initial Tools)
1. `csv_lookup`: Search/filter authorized uploaded CSV files only; returns structured records.
2. `calculator`: Safe AST-based arithmetic (`+`, `-`, `*`, `/`, percentages, totals); no `eval`/`exec`.
3. `public_http_api`: Keyless Open-Meteo weather lookup with timeouts & error handling; selected only when brief needs weather data.
4. `current_date`: Current date/time in a defined timezone; selected only when brief needs current-date awareness.

---

## 3. Non-Functional & Security Requirements
- Modular Python 3.11+ architecture with Pydantic v2 schemas and SQLite persistence.
- Vector storage (ChromaDB or local persistent vector store fallback) + Sentence-Transformers embeddings + BM25 lexical fallback.
- Provider abstraction supporting Ollama, OpenAI-compatible endpoints, and deterministic mock provider for automated tests (never presented as real model results).
- Prompt injection mitigation: untrusted document chunks delimited and isolated from trusted system instructions.
- Path traversal protection: generated agents and tools restricted to authorized document workspace paths.
- 7-page interactive Streamlit dashboard where every button executes real backend logic.
- Full `pytest` suite (unit, integration, e2e) + requirement-to-test traceability matrix.
