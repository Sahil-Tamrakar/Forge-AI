"""SQLite persistence and project workspace artifact management."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from forgeai.schemas import (
    AgentDefinition,
    EvaluationScorecard,
    GroundabilityReport,
    IterationLog,
    RequirementsSpec,
    RunManifest,
)


class ForgeRepository:
    """SQLite-backed store for projects, agent versions, scorecards, and iteration logs."""

    def __init__(self, db_path: Path, workspace_dir: Path) -> None:
        self.db_path = Path(db_path)
        self.workspace_dir = Path(workspace_dir)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    brief TEXT NOT NULL,
                    docs_dir TEXT NOT NULL,
                    project_dir TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'created',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agent_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    definition_json TEXT NOT NULL,
                    approved INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    UNIQUE(project_id, version)
                );

                CREATE TABLE IF NOT EXISTS evaluation_runs (
                    run_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    agent_version INTEGER NOT NULL,
                    iteration INTEGER NOT NULL,
                    provider_mode TEXT NOT NULL,
                    agent_model TEXT NOT NULL,
                    judge_model TEXT NOT NULL,
                    overall_score REAL NOT NULL,
                    passed_cases INTEGER NOT NULL,
                    total_cases INTEGER NOT NULL,
                    scorecard_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS optimization_iterations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    iteration INTEGER NOT NULL,
                    score_before REAL NOT NULL,
                    score_after REAL NOT NULL,
                    accepted INTEGER NOT NULL,
                    rollback_occurred INTEGER NOT NULL,
                    log_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def get_project_dir(self, project_id: str) -> Path:
        pdir = self.workspace_dir / "projects" / project_id
        pdir.mkdir(parents=True, exist_ok=True)
        return pdir

    def upsert_project(
        self,
        project_id: str,
        name: str,
        brief: str,
        docs_dir: str,
        status: str = "created",
    ) -> Path:
        now = datetime.now(timezone.utc).isoformat()
        pdir = self.get_project_dir(project_id)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (project_id, name, brief, docs_dir, project_dir, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    name=excluded.name,
                    brief=excluded.brief,
                    docs_dir=excluded.docs_dir,
                    status=excluded.status,
                    updated_at=excluded.updated_at
                """,
                (project_id, name, brief, docs_dir, str(pdir), status, now, now),
            )
        return pdir

    def update_project_status(self, project_id: str, status: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE projects SET status=?, updated_at=? WHERE project_id=?",
                (status, now, project_id),
            )

    def save_agent_version(self, agent_def: AgentDefinition, approved: bool = False) -> None:
        now = datetime.now(timezone.utc).isoformat()
        pdir = self.get_project_dir(agent_def.project_id)
        payload = agent_def.model_dump_json(indent=2)
        (pdir / f"agent_definition_v{agent_def.identity.version}.json").write_text(
            payload, encoding="utf-8"
        )
        (pdir / "agent_definition.json").write_text(payload, encoding="utf-8")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_versions (project_id, agent_id, version, definition_json, approved, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id, version) DO UPDATE SET
                    definition_json=excluded.definition_json,
                    approved=excluded.approved
                """,
                (
                    agent_def.project_id,
                    agent_def.identity.agent_id,
                    agent_def.identity.version,
                    payload,
                    1 if approved else 0,
                    now,
                ),
            )

    def approve_agent_version(self, project_id: str, version: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE agent_versions SET approved=1 WHERE project_id=? AND version=?",
                (project_id, version),
            )

    def get_latest_agent(self, project_id: str) -> AgentDefinition | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT definition_json FROM agent_versions WHERE project_id=? ORDER BY version DESC LIMIT 1",
                (project_id,),
            ).fetchone()
        if not row:
            return None
        return AgentDefinition.model_validate_json(row["definition_json"])

    def save_evaluation_run(self, scorecard: EvaluationScorecard) -> None:
        payload = scorecard.model_dump_json(indent=2)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO evaluation_runs
                (run_id, project_id, agent_version, iteration, provider_mode, agent_model, judge_model,
                 overall_score, passed_cases, total_cases, scorecard_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scorecard.run_id,
                    scorecard.project_id,
                    scorecard.agent_version,
                    scorecard.iteration,
                    scorecard.provider_mode,
                    scorecard.agent_model,
                    scorecard.judge_model,
                    scorecard.overall_score,
                    scorecard.passed_cases,
                    scorecard.total_cases,
                    payload,
                    scorecard.created_at,
                ),
            )

    def save_iteration_log(self, project_id: str, log: IterationLog) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO optimization_iterations
                (project_id, iteration, score_before, score_after, accepted, rollback_occurred, log_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project_id,
                    log.iteration,
                    log.score_before,
                    log.score_after,
                    1 if log.accepted else 0,
                    1 if log.rollback_occurred else 0,
                    log.model_dump_json(),
                    log.timestamp,
                ),
            )

    def list_projects(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM projects ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def list_agents(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT a.project_id, a.agent_id, a.version, a.approved, a.created_at, p.name AS project_name, p.docs_dir
                FROM agent_versions a
                JOIN projects p ON p.project_id = a.project_id
                WHERE a.version = (
                    SELECT MAX(version) FROM agent_versions b WHERE b.project_id = a.project_id
                )
                ORDER BY a.created_at DESC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def list_evaluation_runs(self, project_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if project_id:
                rows = conn.execute(
                    "SELECT * FROM evaluation_runs WHERE project_id=? ORDER BY iteration ASC, created_at ASC",
                    (project_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM evaluation_runs ORDER BY created_at DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    def get_dashboard_metrics(self) -> dict[str, Any]:
        with self._connect() as conn:
            total_projects = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            total_agents = conn.execute(
                "SELECT COUNT(DISTINCT project_id) FROM agent_versions"
            ).fetchone()[0]
            runs = conn.execute(
                "SELECT overall_score, passed_cases, total_cases FROM evaluation_runs"
            ).fetchall()
        total_runs = len(runs)
        avg_score = (
            sum(float(r["overall_score"]) for r in runs) / total_runs if total_runs else 0.0
        )
        total_passed_evals = sum(int(r["passed_cases"]) for r in runs)
        total_eval_cases = sum(int(r["total_cases"]) for r in runs)
        return {
            "total_projects": total_projects,
            "total_agents": total_agents,
            "total_eval_runs": total_runs,
            "average_score": round(avg_score, 4),
            "passed_cases": total_passed_evals,
            "failed_cases": max(0, total_eval_cases - total_passed_evals),
        }

    def save_json_artifact(self, project_id: str, filename: str, data: Any) -> Path:
        pdir = self.get_project_dir(project_id)
        target = pdir / filename
        if hasattr(data, "model_dump_json"):
            target.write_text(data.model_dump_json(indent=2), encoding="utf-8")
        else:
            target.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return target
