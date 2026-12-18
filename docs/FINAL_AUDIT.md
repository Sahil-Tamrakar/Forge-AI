# ForgeAI — Final Independent Audit Report

Audit date: 2026-12-18
Repository: c:/Users/sahil/OneDrive/Desktop/OceanAI
Branch: main

## 1. Environment & Verification Summary

- Python 3.12.1, pytest 9.2.0.
- Full test suite: `pytest -v` -> **14 passed, 0 failed** (4.14s).
  - tests/unit/test_intake_and_groundability.py: 2 passed
  - tests/unit/test_generator_and_tools.py: 5 passed
  - tests/unit/test_eval_judge_optimizer.py: 3 passed
  - tests/integration/test_runtime_and_storage.py: 2 passed
  - tests/e2e/test_full_pipeline_and_demos.py: 2 passed
- Streamlit server: started on port 8512; `GET /_stcore/health` -> HTTP 200 "ok". Root and page routes returned 200.
- Generic CLI chat runner: executed on both demo agents with exit code 0.
- Real LLM: **not available**. `ollama` not on PATH; no `.env` with API key. OpenAI-compatible provider requires `OPENAI_API_KEY`.
- ChromaDB: installed 1.5.9; import works. Windows in-process usage can hang/trigger Rust-binding issues during model download; tests default to `FORGEAI_VECTOR_STORE=numpy`.
- sentence-transformers installed but import is slow/heavy; offline TF-IDF fallback is used when weights are not cached.

## 2. TASK 1 — Requirement-by-Requirement Audit (9 Mandatory Requirements)

### REQ-1 Intake Interviewer
- Files: src/forgeai/intake/interviewer.py; prompts/intake/clarification_questions.md; src/forgeai/schemas (IntakeSession/ClarificationQuestion).
- Functionality: Inspects corpus summary before asking; max 5 enforced (HARD_MAX_CLARIFICATION_QUESTIONS and min clamp in IntakeInterviewer.__init__); filters audience questions already answered; supports pre-supplied answers and callback; outputs requirements artifacts downstream.
- Tests: tests/unit/test_intake_and_groundability.py::test_intake_never_exceeds_five_questions (passed).
- Missing/Limitations: Questions are LLM-generated in real mode; mock provider returns up to 3. Interactive CLI dialogue is supported via pipeline pre_supplied_answers; Streamlit page wiring exists.

### REQ-2 Groundability Guard
- Files: src/forgeai/groundability/guard.py; src/forgeai/retrieval/engine.py.
- Functionality: Classifies supported/partially_supported/unsupported; records evidence refs, supporting docs, gaps, refusal boundaries; computes overall score; writes groundability_report.json.
- Tests: test_groundability_separates_supported_and_unsupported_topics (passed).
- Missing/Limitations: Topic extraction (extract_candidate_topics) can yield meta-phrases (e.g., "questions about HR policies"); these may be classified unsupported and inflate refusal boundaries. Evidence refs are accurate for concrete topics.

### REQ-3 Agent Generator
- Files: src/forgeai/generator/agent_generator.py; src/forgeai/schemas (AgentDefinition etc.); src/forgeai/tools/registry.py.
- Functionality: Declarative JSON validated by Pydantic; identity, system prompt, retrieval config tailored to corpus, tool selection by keyword + CSV presence, output contract, refusal boundaries.
- Tests: test_agent_generator_tailors_tools_and_retrieval_per_brief (passed).
- Missing/Limitations: Tool selection is keyword heuristic; could miss nuanced briefs but is deterministic and testable.

### REQ-4 Automatic Evaluation Dataset Generator
- Files: src/forgeai/evaluation/dataset_generator.py; prompts/evaluation_generation/generate_eval_cases.md.
- Functionality: >=20 cases; 4 categories; validates sources, dedups, evidence attachment, top-up from document sentences; saves JSONL + metadata; SHA-256 hash.
- Tests: test_eval_dataset_generator_creates_at_least_20_multi_category_cases (passed).
- Missing/Limitations: In mock mode, out-of-scope/ambiguous questions are generic (not document-specific), which is acceptable for refusal/clarification testing.

### REQ-5 Automated Judge
- Files: src/forgeai/judge/automated_judge.py; prompts/judge/evaluate_response.md.
- Functionality: Deterministic checks (citations, sources, facts, refusal, tools) + LLM judge; bias mitigations (fixed rubric, identity stripping, order-invariance spot check, verbosity focus, same-model tracking).
- Tests: test_judge_detects_wrong_citations_and_hallucinations (passed).
- Missing/Limitations: LLM judge quality depends on real model; mock judge is heuristic.

### REQ-6 Critic-Optimizer
- Files: src/forgeai/optimizer/critic_optimizer.py; prompts/critic/diagnose_failures.md.
- Functionality: Baseline + up to 3 iterations enforced in code; failure classification into 4 categories; targeted mutations; regression rollback; dataset SHA-256 immutability enforced; full iteration logs.
- Tests: test_optimizer_enforces_hard_max_3_and_dataset_immutability (passed).
- Missing/Limitations: Mutations are bounded heuristics; real-model improvement not yet measured.

### REQ-7 Honest Reporting
- Files: src/forgeai/reporting/report_builder.py; pipeline saves artifacts.
- Functionality: final_report.md/json, scorecards, iteration logs, run_manifest with provider_mode=mock.
- Tests: test_committed_demo_artifacts_present_and_valid (passed).
- Missing/Limitations: None major.

### REQ-8 Generic Chat Runner
- Files: src/forgeai/runtime/runner.py; src/forgeai/cli.py; app/pages/chat.py.
- Functionality: Loads any AgentDefinition; builds index; runs tools only if selected; refusal detection; citations extraction; anti-prompt-injection delimiters.
- Tests: test_same_generic_runtime_executes_two_unrelated_agents (passed); test_full_pipeline_end_to_end_on_unseen_corpus (passed).
- Missing/Limitations: None major.

### REQ-9 Two Complete Demonstrations
- Files: demo_runs/hr_policy_assistant/, demo_runs/ship_spares_procurement/.
- Functionality: Both have 21 cases, 4 categories, artifacts, manifests, chat examples.
- Tests: test_committed_demo_artifacts_present_and_valid (passed).
- Missing/Limitations: Both runs executed in mock mode only.

## 3. TASK 2 — Real LLM Integration Audit

### Provider implementations
- OllamaProvider: health_check via /api/tags; generate via /api/chat with retries (max_retries+1), timeout (httpx timeout), json_mode sets format=json; usage counts captured.
- OpenAICompatibleProvider: requires API key; /v1/chat/completions; response_format json_object when json_mode; retries and timeout.
- Factory: create_provider selects by FORGEAI_PROVIDER / judge provider; supports mock/ollama/openai_compatible.

### Verification performed
- Instantiated OllamaProvider and OpenAICompatibleProvider in-process; constructors OK.
- OllamaProvider.health_check() against absent server returned (False, []) as designed.
- OpenAICompatibleProvider.generate() raises LLMProviderError when API key missing (verified by code inspection).
- Retry/timeout: both providers loop attempt 0..max_retries with 0.8*(attempt+1)s sleep; httpx timeout enforced.
- Structured JSON: generate_json retries once with repair prompt; extract_json_payload strips fences and falls back to first object/array.

### Are evaluation questions produced from documents?
- Yes. EvaluationDatasetGenerator sends document excerpts (up to 14 chunks) in user_msg and prompt instructs generation strictly from excerpts. Mock provider parses DOC blocks to synthesize cases. Real LLM path uses the same excerpts.

### Does judge genuinely evaluate answers against evidence?
- Hybrid: deterministic checks (citation-to-retrieved, source retrieval, fact token overlap, refusal correctness, tool constraints) plus LLM rubric. Mock judge is heuristic and cannot be treated as real AI quality. Real LLM judge must be run to claim quality.

### Conclusion
- Provider code is structurally sound. No real model was executed in this environment.

## 4. TASK 3 — Groundability Guard Audit

- Guard distinguishes supported/partial/unsupported using per-chunk term match + retrieval score.
- Unsupported topics produce refusal boundaries and empty evidence_refs (verified by test).
- Evidence refs point to retrieved chunks; supporting docs derived from hits.
- System prompt includes must-refuse boundaries and grounding rules (build_system_prompt).
- Runtime refuses when overlap ratio below threshold (strict_grounding when anti-hallucination refinement applied).
- Known issue: topic extraction can create meta phrases; recommend improving extract_candidate_topics to drop generic phrases. This is a quality improvement, not a correctness failure.

## 5. TASK 4 — Evaluation Dataset Audit (Both Demos)

- HR demo: 21 cases (9 answerable, 5 out_of_scope, 4 multi_document, 3 ambiguous).
- Ship-spares demo: 21 cases (same distribution).
- Each case has expected sources/key facts/reference answer; multi-document cases require >=2 distinct sources (validated).
- Out-of-scope cases are generic unanswerable questions; ambiguous cases test clarification.
- Dataset SHA-256 verified and unchanged across optimization.
- Evidence: demo_runs/*/evaluation_dataset.jsonl and evaluation_generation_metadata.json.

## 6. TASK 5 — Judge and Optimizer Audit

- Four failure categories implemented in judge._classify_failure and FailureClassifier.
- Targeted mutations applied based on dominant failure category; changes logged with previous/new config.
- Scores recomputed each iteration; regression triggers rollback (accepted logic).
- Hard max 3 enforced in CriticOptimizer (min clamp); test verifies max_iterations=99 -> 3.
- Dataset immutability enforced via SHA-256 before and during optimization; tampered hash raises RuntimeError.
- Optimizer cannot change expected answers/scoring rules (cases are read-only; only agent definition mutates).
- Mock provider caveat: improvement deltas are small (0.006) and reflect mock heuristics, not real model quality.

## 7. TASK 6 — Demonstration Differentiation Audit

- HR agent: selected_tools=[]; retrieval chunk_size=550, top_k=5, threshold=0.14, query_rewriting=False.
- Ship-spares agent: selected_tools=[csv_lookup, calculator]; chunk_size=500, top_k=6, threshold=0.12, query_rewriting=True.
- Both use the same generic AgentRuntime and schemas; no HR/procurement hardcoding in factory.
- System prompts and refusal boundaries differ per requirements.
- Irrelevant tools (weather, date, csv for HR) are not attached.

## 8. TASK 7 — Streamlit and Windows Issues

### Streamlit
- Started server successfully on port 8512 (headless).
- Health endpoint `/_stcore/health` returned HTTP 200 "ok".
- Root and dashboard/build_agent routes returned HTTP 200.
- All 7 page modules import cleanly; AppTest passed with 0 exceptions.
- Earlier health probe timeout was due to slow startup, not a code defect.

### Windows / ChromaDB
- ChromaDB 1.5.9 installed. In-process PersistentClient usage can hang during model download or trigger Rust binding issues.
- Decision: Do NOT degrade the NumPy retrieval implementation. Tests default to `FORGEAI_VECTOR_STORE=numpy` (exact L2 cosine + BM25). ChromaDB remains selectable via `FORGEAI_VECTOR_STORE=chromadb`.
- Embeddings: SentenceTransformers when cached; otherwise HashedTfidfEmbeddingBackend + BM25 (offline).

### Generic CLI chat
- `python -m forgeai.cli chat` on both demo agents completed with exit code 0.

## 8.5 Real-LLM Connection Tests (2026-12-18)

### OpenAI (gpt-4o-mini)
- Result: FAILED — HTTP 429 insufficient quota / no credits.

### Groq free tier (openai/gpt-oss-20b)
- Small test request: SUCCESS (token usage tracked, provider is not mock).
- Full demo run: FAILED — HTTP 429 tokens-per-minute limit (8000 TPM). Free tier is too rate-limited for the 21-case x 3-iteration pipeline.
- Code improvements made: evidence truncation, reasoning-field fallback, retry backoff, pacing delay (all provider-agnostic).

### Recommendation
- For full demonstrations, use a provider with a higher free-tier token budget:
  - Google Gemini (free): 1M TPM, 15 RPM — set OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/ and model gemini-2.0-flash.
  - Ollama (local, unlimited): install Ollama and use FORGEAI_PROVIDER=ollama.
- Groq remains suitable for small/quick tests.

### Ollama local (qwen2.5:3b) — SUCCESS (full demos executed)
- Environment: Ollama 0.40.24 on Windows. Initially the GPU path failed (`CUDA error: device kernel image is invalid` with driver 546.30 on RTX 3060 Laptop), so the first demo run used CPU-only. After the NVIDIA driver was updated to 621.47, Ollama runs in GPU mode: `CUDA0` RTX 3060 Laptop detected, all 37/37 layers offloaded (`size_vram == size`), and both demos were rerun on GPU. `qwen3:4b` was tried first but its template hardcodes thinking, so it consumed the token budget in `thinking` and failed JSON parsing; switched to the non-thinking `qwen2.5:3b`.
- Small connection test: PASSED — plain text reply (`ok`), valid JSON reply (`{"status": "ok"}`), token usage tracked, `is_mock=False`.
- Intake JSON test: PASSED — returned 4 clarification questions.
- Full demo run: `FORGEAI_MAX_OPTIMIZATION_ITERATIONS=1 PYTHONPATH=src python scripts/run_demos.py --provider ollama --model qwen2.5:3b --judge-model qwen2.5:3b` -> exit code 0, both bundles exported with `provider_mode=real`, `agent_model=qwen2.5:3b`, `judge_model=qwen2.5:3b`, `same_model_for_agent_and_judge=true`.
- Bug found and fixed during this run (over-refusal): `GroundabilityGuard` (a) marked vacuous brief phrases with no meaningful terms (e.g. "questions about HR policies") as unsupported, and (b) verified terms only against top-k probe hits instead of the full indexed corpus, so valid topics (e.g. "benefits", "calculate purchase totals") were flagged unsupported and the generator injected contradictory MUST-REFUSE rules into the system prompt (e.g. "Refuse questions asking about 'benefits' because the supplied documents contain no supporting evidence"). Fix: skip vacuous topics, verify lexical terms against all indexed chunks (filenames + sections + text), and ignore capability/action verbs when scoring topic grounding. After the fix, both agents' system prompts contain only the generic refusal boundary, and procurement's calculation question is answered correctly instead of refused.
- Results after the guard fix and GPU rerun (honest, small 3B model):
  - HR policy assistant: 20 generated cases; baseline 0.8189 (13/20 passed), final 0.8189 (13/20) — the single optimization iteration scored 0.7999 and was rolled back. Failures: 5 `wrong_refusal`, 1 `prompt_defect`, 1 `hallucination`. Chat examples: 1/4 answered, 3 refused (the out-of-scope CEO question is correctly refused; two answerable questions — travel per diem and retirement/wellness — are still refused by the 3B model).
  - Ship spares procurement: 20 generated cases; baseline 0.6024 (7/20 passed), final 0.6024 (7/20) — the single iteration scored 0.6023 and was rolled back. Tools selected: `csv_lookup`, `calculator`. Failures: 9 `wrong_refusal`, 2 `hallucination`, 2 `retrieval_miss`. Chat examples: 2/4 answered (stock lookup and 10-unit total calculation, using `csv_lookup` + `calculator`), 2 refused (warranty/freight comparison and out-of-scope steel futures).
- Observed remaining quality issues with `qwen2.5:3b`: (a) the model generated awkward eval questions from document snippets, which it then sometimes refused; (b) it still over-refuses some answerable questions even with relevant chunks retrieved (small-model conservatism); (c) chunk text for BM25/embeddings excludes section headings, so facts keyed only by a heading (e.g. the "Retirement Savings Match" section) may not be retrieved; (d) the optimizer's mutations lowered scores and were correctly rolled back both times. (a)/(b) are model-capability limits; (c) is a known retrieval limitation; a larger model (e.g. 7B+ or a hosted model) should produce materially better scores.
- Artifacts in `demo_runs/` are the real-mode `qwen2.5:3b` bundles from the final GPU + guard-fix run; previous mock-mode bundles are not kept in the repo (regenerable with `python scripts/run_demos.py --provider mock`).

### (OpenAI details above)

- .env loaded successfully: FORGEAI_PROVIDER=openai_compatible, FORGEAI_MODEL=gpt-4o-mini.
- Judge configured with the same model (openai_compatible / gpt-4o-mini).
- Provider instantiated as OpenAICompatibleProvider (is_mock=False) — mock provider NOT used.
- API key loaded from .env; .env is gitignored; key was not printed or logged.
- Small test request result: **FAILED with HTTP 429 — insufficient quota / no credits remaining.**
- Token usage tracking is implemented (record_usage / get_usage_totals in base.py and openai_provider.py).
- Sensible API error handling is implemented (auth/quota/rate-limit/transient errors, retry with backoff).
- Conclusion: Code path is correct, but the OpenAI account has no credits. Full demonstrations were NOT run.
- Action required: add credits at https://platform.openai.com/settings/organization/billing/ then re-run the small test and, if successful, the demos.

## 9. TASK 8 — Final Acceptance

### Tests
- Command: `PYTHONPATH=src pytest -q` -> 18 passed.

### Real model runs
- Executed with local Ollama `qwen2.5:3b` (agent and judge) in GPU mode (driver 621.47), 1 optimization iteration; see section 8.5 for full results and honest limitations.
- Reproduce with real model:
  1. Install Ollama and pull models: `ollama pull qwen2.5:3b` (or a larger non-thinking model such as `llama3.1:8b` / `qwen2.5:7b` for better quality).
  2. Create `.env` from `.env.example` setting FORGEAI_PROVIDER=ollama, FORGEAI_MODEL=qwen2.5:3b, FORGEAI_JUDGE_PROVIDER=ollama, FORGEAI_JUDGE_MODEL=qwen2.5:3b, FORGEAI_VECTOR_STORE=numpy (default) or chromadb (optional).
  3. Run: `python scripts/run_demos.py --provider ollama --model qwen2.5:3b --judge-model qwen2.5:3b`.
  4. Launch UI: `$env:PYTHONPATH="src"; streamlit run app/streamlit_app.py`.

### Remaining limitations
1. Demo scores come from a 3B local model with itself as judge; not evidence of frontier-LLM quality, and the optimizer's mutations were rolled back.
2. ChromaDB Windows in-process instability; default test backend is NumPy cosine + BM25.
3. Offline embeddings fallback (TF-IDF) when SentenceTransformer weights are not cached.
4. Tool selection is keyword-heuristic; may need tuning for unseen briefs.
5. Groundability topic extraction can produce meta-phrases; recommend refinement (the guard now skips vacuous phrases).
6. Chunk text passed to BM25/embeddings does not include section headings, so heading-only facts can be missed in retrieval.
7. Judge order-invariance check only runs on sampled cases with >=2 retrieved chunks.

### Artifact paths
- demo_runs/hr_policy_assistant/
- demo_runs/ship_spares_procurement/
