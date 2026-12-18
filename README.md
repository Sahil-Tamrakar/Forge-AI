# ForgeAI — The Agent That Builds Agents

> **OceanAI Jr. GenAI Engineer Assignment**  
> An autonomous agent factory that receives a natural-language assistant brief and an arbitrary folder of documents, then independently inspects the corpus, conducts a bounded intake interview, verifies groundability, generates a declarative agent definition, creates >= 20 multi-category evaluation cases, evaluates via a hybrid deterministic + LLM judge, optimizes within a hard cap of 3 iterations, and delivers an honest quality report and generic chat runtime.

---

## 1. Problem Statement & Core Philosophy

ForgeAI is **not** a basic RAG chatbot. It is an autonomous agent-engineering factory with strict separation between:
1. **The Agent Factory** (`intake`, `ingestion`, `groundability`, `requirements`, `generator`, `evaluation`, `judge`, `optimizer`, `reporting`), and
2. **The Generic Agent Runtime** (`runtime`), which loads any declarative `agent_definition.json` without domain-specific hardcoding.

Key guarantees:
- **Zero Domain Hardcoding:** Works on unseen briefs and unseen folders of PDF, DOCX, CSV, MD, and TXT documents.
- **No Fabricated Capabilities:** The Groundability Guard maps required topics to actual chunk-level evidence before generation and injects explicit refusal boundaries for unsupported topics.
- **Declarative Agents Over Arbitrary Code:** Agents are Pydantic-validated JSON specifications (`agent_definition.json`), never arbitrary generated Python scripts.
- **Anti-Gaming Optimization:** Evaluation datasets are SHA-256 fingerprinted and verified immutable across all optimization iterations. Regressions are automatically rolled back.
- **Honest Reporting:** Mock-provider verification runs are explicitly labeled `mock` and never presented as real LLM evaluations.

---

## 2. System Architecture & Data Flow

```mermaid
flowchart TD
    User["User Brief + Document Folder"] --> Ingestion["Document Inspector & Ingestion\n(PyMuPDF, python-docx, pandas, MD/TXT)"]
    Ingestion --> Retrieval["Hybrid Retrieval Engine\n(ChromaDB/Cosine + BM25 + RRF)"]
    User --> Intake["Intake Interviewer (<= 5 Questions)"]
    Ingestion --> Intake
    Intake --> Req["Requirements Generator\n(requirements.json / requirements.md)"]
    Req --> Guard["Groundability Guard\n(Supported / Partial / Unsupported)"]
    Retrieval --> Guard
    Guard --> Gen["Agent Generator\n(Declarative agent_definition.json)"]
    Tools["Tool Registry (4 Tools)\ncsv_lookup | calculator | public_http_api | current_date"] --> Gen
    Retrieval --> EvalGen["Auto Eval Generator (>= 20 Cases:\nAnswerable, Out-of-Scope, Ambiguous, Multi-Doc)"]
    Gen --> Runtime["Generic Agent Runtime"]
    EvalGen --> Runner["Evaluation Runner & Automated Judge\n(Deterministic + LLM Rubric + Order Check)"]
    Runtime --> Runner
    Runner --> Opt["Critic-Optimizer (Hard Max 3 Iterations)\n4-Class Failure Classifier + Rollback"]
    Opt -->|Improved Snapshot| Gen
    Opt --> Report["Honest Quality Report & Manifest"]
    Gen --> Chat["Generic Chat Runner (CLI & Streamlit)"]
```

For detailed architecture, artifact contracts, and design rationales, see:
- [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [docs/DATA_FLOW.md](docs/DATA_FLOW.md)
- [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md)

---

## 3. Technology Stack

- **Language & Validation:** Python 3.11+, Pydantic v2, `pydantic-settings`
- **Ingestion:** PyMuPDF (`pymupdf`), `python-docx`, `pandas`
- **Retrieval & Storage:** ChromaDB + SentenceTransformers (with offline TF-IDF projection fallback) + `rank_bm25` + SQLite (`forgeai.db`)
- **LLM Abstraction:** `OllamaProvider`, `OpenAICompatibleProvider`, `DeterministicMockProvider` (for automated CI tests only)
- **Frontend & CLI:** 7-page Streamlit platform (`app/streamlit_app.py`) + Typer/Rich CLI (`src/forgeai/cli.py`)
- **Testing:** `pytest` (unit, integration, end-to-end)

---

## 4. Folder Structure

```text
forgeai/
├── app/                          # 7-page Streamlit platform
│   ├── streamlit_app.py
│   ├── ui_helpers.py
│   └── pages/                    # dashboard, build_agent, configuration, evaluation, optimization, reports, chat
├── src/forgeai/
│   ├── config.py                 # Environment settings + hard architectural ceilings
│   ├── pipeline.py               # End-to-end factory orchestrator
│   ├── cli.py                    # CLI for pipeline & generic chat runner
│   ├── schemas/                  # Typed Pydantic v2 models
│   ├── providers/                # Ollama, OpenAI-compatible, and deterministic mock providers
│   ├── storage/                  # SQLite repository & project artifact store
│   ├── ingestion/                # PDF, DOCX, CSV, MD, TXT ingestion & chunking
│   ├── retrieval/                # Hybrid vector (ChromaDB/NumPy) + BM25 engine
│   ├── tools/                    # 4 registered tools + restricted ToolDispatcher
│   ├── intake/                   # Document-first <= 5 question Intake Interviewer
│   ├── groundability/            # Topic-to-evidence Groundability Guard
│   ├── requirements/             # requirements.json & requirements.md generator
│   ├── generator/                # Declarative agent_definition.json generator
│   ├── evaluation/               # >= 20 case generator & evaluation runner
│   ├── judge/                    # Hybrid deterministic + LLM judge with bias mitigations
│   ├── optimizer/                # 4-category failure classifier & <= 3 iteration optimizer
│   ├── runtime/                  # Generic AgentRuntime (zero domain hardcoding)
│   └── reporting/                # Honest Markdown/JSON report & manifest builder
├── prompts/                      # Versioned prompts for every stage + demo doc generation
├── demo_runs/                    # Complete committed artifacts for both demos
│   ├── hr_policy_assistant/
│   └── ship_spares_procurement/
├── docs/                         # Requirements, architecture, data flow, design decisions
├── scripts/                      # Demo doc generator & pipeline runner scripts
├── tests/                        # unit/, integration/, e2e/
├── .env.example
├── Dockerfile
└── docker-compose.yml
```

---

## 5. Installation & Setup

```bash
# 1. Create and activate virtual environment
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
```

### Ollama Local Model Setup (Recommended Free Local Execution)

```bash
# Install Ollama from https://ollama.com and pull recommended open-weight models:
ollama pull llama3.1:8b
ollama pull qwen2.5:7b

# In .env:
FORGEAI_PROVIDER=ollama
FORGEAI_MODEL=llama3.1:8b
FORGEAI_JUDGE_PROVIDER=ollama
FORGEAI_JUDGE_MODEL=qwen2.5:7b
OLLAMA_BASE_URL=http://localhost:11434
```

---

## 6. Running the Application

### Launch the 7-Page Streamlit Dashboard

```bash
# Windows PowerShell:
$env:PYTHONPATH="src"; streamlit run app/streamlit_app.py

# Linux/macOS:
PYTHONPATH=src streamlit run app/streamlit_app.py
```

### Run the Factory via CLI (Any Unseen Brief & Folder)

```bash
# With interactive <= 5 question intake interview:
PYTHONPATH=src python -m forgeai.cli run-pipeline \
  --brief "Build an assistant that answers safety manual questions and refuses medical advice." \
  --docs ./my_docs \
  --provider ollama \
  --model llama3.1:8b \
  --interactive
```

### Use the Generic Chat Runner CLI

```bash
# Run HR Policy Assistant:
PYTHONPATH=src python -m forgeai.cli chat \
  --agent demo_runs/hr_policy_assistant/agent_definition.json \
  --docs demo_runs/hr_policy_assistant/documents \
  --provider ollama --model llama3.1:8b

# Run Ship-Spares Procurement Assistant (SAME runtime):
PYTHONPATH=src python -m forgeai.cli chat \
  --agent demo_runs/ship_spares_procurement/agent_definition.json \
  --docs demo_runs/ship_spares_procurement/documents \
  --provider ollama --model llama3.1:8b
```

### Reproduce Both Mandatory Demonstrations

```bash
# With a real local Ollama model:
python scripts/run_demos.py --provider ollama --model llama3.1:8b --judge-model qwen2.5:7b

# Offline deterministic CI verification mode (explicitly labeled 'mock'):
python scripts/run_demos.py --provider mock
```

---

## 7. How Key Subsystems Enforce Integrity

- **Why the Factory Is Separate from Generated Agents:** The factory owns design-time reasoning, dataset creation, evaluation, and mutation. Generated agents are static, versioned `agent_definition.json` files executed by a single generic `AgentRuntime` so agents remain portable, auditable, and strictly bounded.
- **How Groundability Is Enforced:** `GroundabilityGuard` probes the hybrid retrieval index for every topic extracted from the brief, requiring both lexical term verification and semantic/BM25 score thresholds before marking a topic `supported`. Absent topics become explicit `must_refuse` boundaries in `agent_definition.json`.
- **How the Judge Works:** Combines deterministic verifiers (citation-to-retrieved-chunk validation, expected source presence, key-fact coverage, tool-use check, refusal behavior) with a rubric-based LLM judge. Strips model identity and system prompts from judge inputs, performs order-invariance spot checks by reversing retrieved evidence order, focuses on factual support over verbosity, and logs `same_model_for_agent_and_judge`.
- **How the Optimizer Decides Keep vs. Rollback & Prevents Evaluation Gaming:** `CriticOptimizer` fingerprints `evaluation_dataset.jsonl` via SHA-256 and verifies the hash before and after every iteration. Only targeted configuration/prompt parameters are mutated (never expected answers, key facts, documents, or scoring rules). Candidate changes are kept only when overall score or pass count improves without regression; otherwise the runtime rolls back to the best snapshot. `HARD_MAX_OPTIMIZATION_ITERATIONS = 3` is enforced in code.

---

## 8. Requirement-to-Test Traceability Matrix

| Requirement | Implementation Module(s) | Automated Test(s) | Demo Evidence |
| :--- | :--- | :--- | :--- |
| **REQ-1: Intake Interviewer** | `src/forgeai/intake/interviewer.py`, `src/forgeai/requirements/generator.py` | `tests/unit/test_intake_and_groundability.py::test_intake_never_exceeds_five_questions` | `demo_runs/*/requirements.json`, `requirements.md` |
| **REQ-2: Groundability Guard** | `src/forgeai/groundability/guard.py` | `tests/unit/test_intake_and_groundability.py::test_groundability_separates_supported_and_unsupported_topics` | `demo_runs/*/groundability_report.json` |
| **REQ-3: Agent Generator** | `src/forgeai/generator/agent_generator.py`, `src/forgeai/tools/registry.py` | `tests/unit/test_generator_and_tools.py` | `demo_runs/*/agent_definition.json` |
| **REQ-4: Auto Eval Dataset Gen** | `src/forgeai/evaluation/dataset_generator.py`, `prompts/evaluation_generation/` | `tests/unit/test_eval_judge_optimizer.py::test_eval_dataset_generator_creates_at_least_20_multi_category_cases` | `demo_runs/*/evaluation_dataset.jsonl` (>=20 cases) |
| **REQ-5: Automated Judge** | `src/forgeai/judge/automated_judge.py`, `prompts/judge/` | `tests/unit/test_eval_judge_optimizer.py::test_judge_detects_wrong_citations_and_hallucinations` | `demo_runs/*/baseline_scorecard.json`, `final_scorecard.json` |
| **REQ-6: Critic–Optimizer (<=3)** | `src/forgeai/optimizer/critic_optimizer.py` | `tests/unit/test_eval_judge_optimizer.py::test_optimizer_enforces_hard_max_3_and_dataset_immutability` | `demo_runs/*/iteration_logs.jsonl` |
| **REQ-7: Honest Reporting** | `src/forgeai/reporting/report_builder.py` | `tests/e2e/test_full_pipeline_and_demos.py::test_full_pipeline_end_to_end_on_unseen_corpus` | `demo_runs/*/final_report.md`, `run_manifest.json` |
| **REQ-8: Generic Chat Runner** | `src/forgeai/runtime/runner.py`, `src/forgeai/cli.py`, `app/pages/chat.py` | `tests/integration/test_runtime_and_storage.py::test_same_generic_runtime_executes_two_unrelated_agents` | `demo_runs/*/chat_examples.json` |
| **REQ-9: Two Demonstrations** | `scripts/generate_demo_documents.py`, `scripts/run_demos.py` | `tests/e2e/test_full_pipeline_and_demos.py::test_committed_demo_artifacts_present_and_valid` | `demo_runs/hr_policy_assistant/`, `demo_runs/ship_spares_procurement/` |

---

## 9. Running Automated Tests

```bash
pytest -v
```

---

## 10. Known Limitations

1. **Local Model Availability:** In environments without a running Ollama daemon or external API key, ForgeAI falls back only when explicitly configured with `FORGEAI_PROVIDER=mock`, which stamps all outputs as `mock` and tests structural pipeline behavior rather than real LLM reasoning.
2. **Offline Embeddings:** When HuggingFace SentenceTransformer weights are not pre-cached locally, `create_embedding_backend("auto")` falls back to `HashedTfidfEmbeddingBackend` + BM25, which has lower semantic synonym recall than neural dense embeddings.
3. **LLM Judge Subjectivity:** Even with rubric standardization, order-invariance spot checks, and identity stripping, single-model LLM judging retains inherent variance; pairing an independent `FORGEAI_JUDGE_MODEL` is recommended.
4. **Tool Calling Heuristic:** The generic runtime dispatches registered tools deterministically based on query intent and schema rather than relying on unrestricted function-calling loops, prioritizing predictability and safety across small local models.

---

## 10.5 Audit & Handoff

- Independent audit: `docs/FINAL_AUDIT.md`
- Development handoff: `docs/DEVELOPMENT_HANDOFF.md`

## 11. Deployment (Docker)

```bash
docker compose up --build
```
Access the Streamlit UI at `http://localhost:8501`.
