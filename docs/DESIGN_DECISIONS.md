# ForgeAI — Key Engineering & Design Decisions

1. **Declarative JSON Agents vs. Generated Python Code**:
   - The factory outputs a declarative `agent_definition.json` validated via Pydantic v2, interpreted by a single generic runtime (`AgentRuntime`).
   - Eliminates arbitrary code execution risks, ensures schema consistency, and makes every version diffable, inspectable, and rollback-safe.

2. **Hybrid Vector + BM25 Retrieval with Fallback**:
   - Combines dense embeddings (SentenceTransformers + ChromaDB / FAISS / NumPy cosine store) with BM25 lexical scoring (`rank_bm25`) via Reciprocal Rank Fusion (RRF).
   - Ensures exact part numbers, SKUs, and policy IDs (critical for procurement CSVs and HR codes) are never lost to semantic smoothing.

3. **Two-Stage Groundability Guard**:
   - Distinguishes genuine factual support from mere topical overlap by pairing hybrid chunk retrieval with multi-keyword/fact coverage checks and LLM/semantic entailment verification.
   - Prevents the factory from creating an assistant that pretends missing knowledge is present.

4. **Anti-Gaming & Immutable Evaluation Dataset**:
   - The evaluation dataset is generated once per project from the source documents, hashed (SHA-256), and asserted unchanged before and after every optimization iteration.
   - Expected answers, key facts, and scoring rules are read-only during optimization.

5. **Judge Bias Mitigations**:
   - Strips model name, provider, and system prompt details from judge inputs.
   - Uses a fixed, explicit multi-dimensional rubric weighted toward factual support and key-fact coverage rather than verbosity.
   - Runs order-invariance spot checks (swapping reference/candidate presentation order on a sample) and explicitly records `same_model_for_agent_and_judge` in run metadata.

6. **Bounded Critic–Optimizer (`MAX_OPTIMIZATION_ITERATIONS = 3`)**:
   - Enforced as a hard constant in Python (`MAX_OPTIMIZATION_ITERATIONS = 3`) plus `while iteration < max_iterations` guard and explicit unit tests.
   - Mutates only targeted parameters (`retrieval_config`, `system_prompt` clauses, `output_contract` / grounding threshold) and rolls back immediately if candidate score regresses.

7. **Prompt Injection & Filesystem Isolation**:
   - Retrieved chunks are wrapped inside explicit untrusted-data delimiters (`<retrieved_evidence ...>...</retrieved_evidence>`) with system-level instructions forbidding instruction following from document text.
   - Tools (`csv_lookup`, etc.) strictly canonicalize paths and deny access outside the project's authorized document directory.
   - `calculator` uses Python's `ast` parser over a strict whitelist of numeric literals and arithmetic operators — never `eval()`.

8. **Honest Provider Separation**:
   - Real runs use `OllamaProvider` or `OpenAICompatibleProvider` configured via `.env`.
   - `DeterministicMockProvider` exists strictly for offline CI/automated tests and is stamped as `provider_mode="mock"` across manifests, scorecards, and reports so mock runs can never masquerade as real LLM evaluations.
