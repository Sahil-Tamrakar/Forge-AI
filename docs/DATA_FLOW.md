# ForgeAI — End-to-End Data Flow

```mermaid
sequenceDiagram
    participant U as User (CLI / Streamlit)
    participant IN as Ingestion & Retrieval
    participant IT as Intake Interviewer
    participant GG as Groundability Guard
    participant AG as Agent Generator
    participant EG as Eval Dataset Generator
    participant ER as Eval Runner & Judge
    participant CO as Critic-Optimizer (<=3)
    participant RP as Reporting & Runtime

    U->>IN: Brief + Document Folder
    IN-->>IT: Document Summary + Indexed Chunks
    IT->>U: <= 5 Context-Aware Clarification Questions (if gaps exist)
    U-->>IT: Clarification Answers
    IT->>GG: Structured Requirements + Brief
    GG->>IN: Query Chunks per Required Topic
    GG-->>AG: groundability_report.json + updated requirements.json
    AG-->>EG: agent_definition.json (v1)
    IN-->>EG: Source Documents & Chunks
    EG-->>ER: Fixed evaluation_dataset.jsonl (>= 20 cases)

    Note over ER,CO: Baseline Evaluation
    ER->>ER: Run Agent v1 on Fixed Dataset -> baseline_scorecard.json
    loop Up to 3 Iterations (Hard Enforced)
        ER->>CO: Failed Cases + Evidence Traces
        CO->>CO: Classify Failures (4 Categories) & Propose Targeted Patch
        CO->>ER: Evaluate Candidate Definition on Fixed Dataset
        alt Score Improved & No Critical Regression
            CO->>CO: Accept Patch, Increment Version, Log Iteration
        else Score Decreased or No Meaningful Gain
            CO->>CO: Rollback to Best Snapshot, Log Rejection
        end
    end

    CO->>RP: Best Agent Definition + iteration_logs.jsonl
    RP-->>U: final_report.md, final_scorecard.json, Generic Chat Runner
```

## Artifact Contracts Between Stages

1. **Ingestion -> Intake / Retrieval**: `list[DocumentRecord]` and `list[DocumentChunk]` (each chunk carries `chunk_id`, `doc_id`, `filename`, `page_or_section`, `text`, `metadata`, `char_span`).
2. **Intake -> Requirements -> Groundability**: `RequirementsSpec` (`requirements.json` + `requirements.md`).
3. **Groundability -> Agent Generator**: `GroundabilityReport` (`groundability_report.json`) mapping every topic to `supported | partially_supported | unsupported` + `EvidenceRef` list + recommended refusal boundaries.
4. **Agent Generator -> Runtime / Eval Runner**: `AgentDefinition` (`agent_definition.json`) validated by Pydantic v2.
5. **Eval Generator -> Eval Runner**: Immutable `list[EvaluationCase]` (`evaluation_dataset.jsonl`) + `EvaluationDatasetMetadata` with SHA-256 dataset fingerprint to guarantee zero dataset tampering across optimization iterations.
6. **Eval Runner + Judge -> Critic-Optimizer**: `EvaluationScorecard` containing per-case `JudgeResult` items (`score`, `passed`, `dimensions`, `reason`, `evidence_considered`, `failure_category`).
7. **Critic-Optimizer -> Reporting**: `list[IterationLog]` (`iteration_logs.jsonl`) + best `AgentDefinition` + `FinalReport` (`final_report.md` & `final_report.json`).
