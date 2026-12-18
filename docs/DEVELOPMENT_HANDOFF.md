# ForgeAI — Development Handoff

## 1. What was built

ForgeAI is an agent factory: given a brief + documents, it ingests docs, runs intake (<=5 questions), groundability guard, requirements, agent generation, eval dataset (>=20), judge, critic-optimizer (<=3 iters), reports, and a generic chat runtime. Two demos committed.

## 2. How to run

- Tests: `pytest -v` (14 passed).
- UI: `$env:PYTHONPATH="src"; streamlit run app/streamlit_app.py` then open http://localhost:8501; health at /_stcore/health.
- Demos (mock): `python scripts/run_demos.py` (already run; artifacts committed).
- Demos (real): install Ollama, pull llama3.1:8b and qwen2.5:7b, create .env, run `python scripts/run_demos.py --provider ollama --model llama3.1:8b --judge-model qwen2.5:7b`.
- Chat: `python -m forgeai.cli chat --definition demo_runs/<demo>/agent_definition.json --docs demo_runs/<demo>/documents` (see CLI help).

## 3. Key files

- Pipeline: src/forgeai/pipeline.py
- Runtime: src/forgeai/runtime/runner.py
- Providers: src/forgeai/providers/
- Schemas: src/forgeai/schemas/
- Prompts: prompts/
- Docs: docs/
- Demos: demo_runs/

## 4. Known limitations

- No real LLM executed in this environment.
- ChromaDB Windows instability; default test backend NumPy.
- Offline TF-IDF embeddings when SentenceTransformer weights not cached.
- Mock scores are not real model quality.

## 5. Next steps

1. Install Ollama and run demos with a real model; compare scores.
2. Refine topic extraction in extract_candidate_topics.
3. Optionally enable ChromaDB on Linux/macOS for production.
4. Add more tests for provider retry/timeout with mocked HTTP.
