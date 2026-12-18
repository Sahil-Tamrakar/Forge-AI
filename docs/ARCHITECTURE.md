# ForgeAI — System Architecture

## 1. Architectural Philosophy

ForgeAI implements a strict separation between **The Agent Factory** (design-time intelligence, evaluation, and bounded optimization) and **The Generic Agent Runtime** (execution-time interpreter of declarative `agent_definition.json` artifacts).

Key design principles inspired by the reference systems:
- **Declarative Agent Definitions** *(inspired by Mozilla Agent Factory)*: Generated agents are versioned JSON specifications (`agent_definition.json`), not arbitrary generated Python code.
- **Role-Separated QA & Ingestion** *(inspired by Doc2Agent)*: Distinct modules handle ingestion, groundability verification, evaluation, judging, and optimization via typed Pydantic contracts.
- **Multi-Type Synthetic Test Generation** *(inspired by RAGAS & Giskard RAGET)*: Automatic generation of answerable, out-of-scope, ambiguous, and multi-document cases grounded in chunk-level evidence.
- **Observable Versioned Evaluation** *(inspired by RAG-Evaluator)*: SQLite + artifact-backed evaluation experiments, per-question traces, and side-by-side baseline-vs-iteration scorecards.
- **Bounded Critic–Optimizer Loop** *(inspired by Auto-Refine & Self-Refine)*: Diagnose failures into 4 categories, mutate targeted knobs only, rollback regressions, and enforce a hard cap of `MAX_OPTIMIZATION_ITERATIONS = 3`.

---

## 2. High-Level Architecture Diagram

```mermaid
flowchart TD
    User["User Brief + Uploaded Document Folder"] --> Ingestion["Document Inspector & Ingestion Engine\n(PDF, DOCX, CSV, MD, TXT)"]
    Ingestion --> ChunkStore["Retrieval Engine\n(Vector Index + BM25 Lexical Index)"]
    User --> Intake["Intake Interviewer\n(<= 5 Context-Aware Questions)"]
    Ingestion --> Intake
    Intake --> ReqGen["Requirements Generator\n(requirements.json / requirements.md)"]
    ReqGen --> Ground["Groundability Guard\n(Supported / Partially / Unsupported)"]
    ChunkStore --> Ground
    Ground --> AgentGen["Agent Generator\n(Prompt, Retrieval Config, Tool Selection, Output Contract)"]
    ToolReg["Tool Registry\n(csv_lookup, calculator, public_http_api, current_date)"] --> AgentGen
    AgentGen --> AgentDef["Declarative agent_definition.json (v1)"]

    ChunkStore --> EvalGen["Evaluation Dataset Generator\n(>= 20 Cases: A/B/C/D)"]
    EvalGen --> FixedDataset["Fixed evaluation_dataset.jsonl"]

    AgentDef --> Runtime["Generic Agent Runtime\n(Loads Definition, Index, Selected Tools)"]
    FixedDataset --> EvalRunner["Evaluation Runner"]
    Runtime --> EvalRunner
    EvalRunner --> Judge["Automated Judge\n(Deterministic Checks + LLM-as-a-Judge)"]
    Judge --> Scorecard["Scorecard & Failure Traces"]
    Scorecard --> Classifier["Failure Classifier\n(retrieval_miss, prompt_defect, hallucination, wrong_refusal)"]
    Classifier --> Optimizer["Critic-Optimizer (Hard Limit <= 3 Iterations)\nTargeted Mutation + Rollback Guard"]
    Optimizer -->|Accepted Mutation| AgentDef
    Optimizer -->|Stop / Converged / Max 3| Reporter["Reporting & Artifact Manager\n(final_report.md, scorecards, manifests)"]
    AgentDef --> ChatRunner["Generic Chat Runner\n(CLI & Streamlit Page 7)"]
```

---

## 3. Module Inventory (`src/forgeai/`)

| Module | Responsibility |
| :--- | :--- |
| `config/` | Pydantic Settings from `.env` / environment variables; paths, provider selection, hard limits. |
| `schemas/` | Typed Pydantic v2 models for documents, requirements, groundability, agent definition, evals, judge, optimizer, reports. |
| `providers/` | `LLMProvider` ABC + `OllamaProvider`, `OpenAICompatibleProvider`, `DeterministicMockProvider`. |
| `storage/` | SQLite repository for projects, runs, evaluation experiments, iteration logs, and versioned snapshots. |
| `ingestion/` | Extractors for PDF (`PyMuPDF`/`pypdf`), DOCX (`python-docx`), CSV (`pandas`), TXT/MD; metadata & structure-aware chunker. |
| `retrieval/` | Hybrid retrieval engine: ChromaDB / FAISS / cosine dense vector store + `rank_bm25` lexical scorer + query rewriter + RRF fusion. |
| `tools/` | Tool Registry & 4 safe implementations (`csv_lookup`, `calculator`, `public_http_api`, `current_date`) with workspace sandboxing. |
| `intake/` | Document-first brief analyzer and <=5-question interactive interviewer (CLI & Streamlit). |
| `requirements/` | Structured requirements builder producing `requirements.json` and `requirements.md`. |
| `groundability/` | Topic-to-chunk evidence mapper distinguishing genuine factual support from superficial lexical overlap. |
| `generator/` | Agent Generator producing validated `agent_definition.json` with tailored prompt, retrieval config, tools, and output contract. |
| `evaluation/` | Automatic Evaluation Dataset Generator (>=20 cases across 4 categories) + Evaluation Runner. |
| `judge/` | Hybrid Deterministic + LLM Judge with fixed rubric, blind prompt/model metadata stripping, order-invariance sampling, and anti-verbosity scoring. |
| `optimizer/` | 4-class Failure Classifier + Critic-Optimizer enforcing `MAX_OPTIMIZATION_ITERATIONS = 3`, bounded mutations, regression rollback, and immutable eval dataset verification. |
| `runtime/` | Generic Agent Runtime & Chat Runner loading any `agent_definition.json`, isolating untrusted retrieved text, executing selected tools only, enforcing refusals. |
| `reporting/` | Generates honest Markdown and JSON final reports, manifests, and downloadable artifacts. |
