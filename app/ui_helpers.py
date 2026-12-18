"""Shared helpers for the ForgeAI Streamlit dashboard."""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure src/ is on sys.path when launched via `streamlit run app/streamlit_app.py`
ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import streamlit as st

from forgeai.config import ForgeSettings, get_settings
from forgeai.pipeline import ForgePipeline
from forgeai.schemas import (
    AgentDefinition,
    EvaluationCase,
    EvaluationDatasetMetadata,
    EvaluationScorecard,
    GroundabilityReport,
    IterationLog,
    RequirementsSpec,
    RunManifest,
)
from forgeai.storage.repository import ForgeRepository


def get_app_settings() -> ForgeSettings:
    provider = st.session_state.get("provider_override")
    model = st.session_state.get("model_override")
    judge_model = st.session_state.get("judge_model_override")
    overrides: dict[str, object] = {}
    if provider:
        overrides["forgeai_provider"] = provider
    if model:
        overrides["forgeai_model"] = model
    if judge_model:
        overrides["forgeai_judge_model"] = judge_model
    return get_settings(**overrides)


def get_repo() -> ForgeRepository:
    s = get_app_settings()
    return ForgeRepository(db_path=s.forgeai_db_path, workspace_dir=s.forgeai_workspace_dir)


def get_pipeline() -> ForgePipeline:
    return ForgePipeline(settings=get_app_settings())


def load_project_artifacts(project_dir: Path) -> dict[str, object]:
    """Load all persisted JSON/JSONL artifacts for a project or demo_run directory."""
    out: dict[str, object] = {}
    if not project_dir.exists():
        return out

    def _read_model(fname: str, cls):
        p = project_dir / fname
        if p.exists():
            return cls.model_validate_json(p.read_text(encoding="utf-8"))
        return None

    out["requirements"] = _read_model("requirements.json", RequirementsSpec)
    out["groundability"] = _read_model("groundability_report.json", GroundabilityReport)
    out["agent_definition"] = _read_model("agent_definition.json", AgentDefinition)
    out["dataset_meta"] = _read_model("evaluation_generation_metadata.json", EvaluationDatasetMetadata)
    out["baseline_scorecard"] = _read_model("baseline_scorecard.json", EvaluationScorecard)
    out["final_scorecard"] = _read_model("final_scorecard.json", EvaluationScorecard)
    out["manifest"] = _read_model("run_manifest.json", RunManifest)

    ds_path = project_dir / "evaluation_dataset.jsonl"
    if ds_path.exists():
        out["eval_cases"] = [
            EvaluationCase.model_validate_json(ln)
            for ln in ds_path.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]

    it_path = project_dir / "iteration_logs.jsonl"
    if it_path.exists():
        out["iterations"] = [
            IterationLog.model_validate_json(ln)
            for ln in it_path.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]

    rep_md = project_dir / "final_report.md"
    if rep_md.exists():
        out["final_report_md"] = rep_md.read_text(encoding="utf-8")

    rep_json = project_dir / "final_report.json"
    if rep_json.exists():
        out["final_report_json"] = rep_json.read_text(encoding="utf-8")

    brief_p = project_dir / "brief.md"
    if brief_p.exists():
        out["brief"] = brief_p.read_text(encoding="utf-8").strip()

    return out


def discover_available_agents(repo: ForgeRepository) -> list[dict[str, str]]:
    """Return all agents from SQLite projects plus committed demo_runs/."""
    entries: list[dict[str, str]] = []
    for p in repo.list_projects():
        pdir = Path(p["project_dir"])
        agent_file = pdir / "agent_definition.json"
        if agent_file.exists():
            entries.append(
                {
                    "label": f"[Workspace] {p['name']} ({p['project_id']})",
                    "project_id": p["project_id"],
                    "project_dir": str(pdir),
                    "agent_path": str(agent_file),
                    "docs_dir": p["docs_dir"],
                }
            )

    demo_root = ROOT_DIR / "demo_runs"
    if demo_root.exists():
        for d in sorted(demo_root.iterdir()):
            agent_file = d / "agent_definition.json"
            docs_dir = d / "documents"
            if d.is_dir() and agent_file.exists() and docs_dir.exists():
                try:
                    ad = AgentDefinition.model_validate_json(agent_file.read_text(encoding="utf-8"))
                    name = ad.identity.name
                except Exception:
                    name = d.name
                entries.append(
                    {
                        "label": f"[Demo] {name} ({d.name})",
                        "project_id": d.name,
                        "project_dir": str(d),
                        "agent_path": str(agent_file),
                        "docs_dir": str(docs_dir),
                    }
                )
    return entries


def apply_custom_css() -> None:
    st.markdown(
        """
        <style>
        .forge-header {
            padding: 0.75rem 1.25rem;
            border-radius: 10px;
            background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
            color: #f8fafc;
            border-left: 5px solid #38bdf8;
            margin-bottom: 1.25rem;
        }
        .forge-header h1 { margin: 0; font-size: 1.65rem; color: #f8fafc; }
        .forge-header p { margin: 0.25rem 0 0 0; font-size: 0.92rem; color: #cbd5e1; }
        .status-pill {
            display: inline-block;
            padding: 2px 10px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
        }
        .pill-ok { background: #dcfce7; color: #166534; }
        .pill-warn { background: #fef9c3; color: #854d0e; }
        .pill-bad { background: #fee2e2; color: #991b1b; }
        </style>
        """,
        unsafe_allow_html=True,
    )
