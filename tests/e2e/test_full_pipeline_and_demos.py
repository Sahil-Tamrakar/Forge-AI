"""End-to-end tests for the complete ForgeAI pipeline and both committed demonstrations."""

from __future__ import annotations

from pathlib import Path

from forgeai.config import ForgeSettings
from forgeai.pipeline import ForgePipeline
from forgeai.providers.mock_provider import DeterministicMockProvider
from forgeai.runtime.runner import AgentRuntime
from forgeai.schemas import AgentDefinition, EvaluationCase


def test_full_pipeline_end_to_end_on_unseen_corpus(
    tmp_path: Path, sample_docs_dir: Path, test_settings: ForgeSettings
) -> None:
    export_dir = tmp_path / "exported_bundle"
    pipeline = ForgePipeline(settings=test_settings)
    brief = (
        "Build an assistant for vessel engineers that answers safety manual and "
        "bilge pump spare parts questions, checks stock CSV, and calculates purchase totals."
    )
    design, cases, meta, opt = pipeline.run_full_pipeline(
        brief=brief,
        docs_dir=sample_docs_dir,
        project_id="e2e_unseen",
        export_dir=export_dir,
    )

    assert len(cases) >= 20
    assert opt.total_iterations_run <= 3
    assert opt.dataset_sha256_verified is True

    expected_files = [
        "requirements.json",
        "requirements.md",
        "groundability_report.json",
        "agent_definition.json",
        "evaluation_dataset.jsonl",
        "evaluation_generation_metadata.json",
        "baseline_scorecard.json",
        "final_scorecard.json",
        "final_report.md",
        "final_report.json",
        "run_manifest.json",
        "iteration_logs.jsonl",
    ]
    for fname in expected_files:
        assert (export_dir / fname).exists(), f"Missing artifact: {fname}"

    # Verify generic runtime loads exported definition cleanly
    rt = AgentRuntime.from_definition_file(
        export_dir / "agent_definition.json",
        sample_docs_dir,
        DeterministicMockProvider(),
        embedding_backend_pref="tfidf",
        use_chroma=False,
    )
    ans = rt.ask("What is the stock and price of PX-200 Bilge Pump?")
    assert not ans.refused
    assert any(t.tool_id == "csv_lookup" and t.success for t in ans.tool_calls)


def test_committed_demo_artifacts_present_and_valid() -> None:
    root = Path(__file__).resolve().parents[2]
    for demo in ["hr_policy_assistant", "ship_spares_procurement"]:
        ddir = root / "demo_runs" / demo
        assert ddir.exists(), f"Missing demo directory: {ddir}"
        for req_file in [
            "brief.md",
            "requirements.json",
            "requirements.md",
            "groundability_report.json",
            "agent_definition.json",
            "evaluation_dataset.jsonl",
            "evaluation_generation_metadata.json",
            "iteration_logs.jsonl",
            "baseline_scorecard.json",
            "final_scorecard.json",
            "final_report.md",
            "run_manifest.json",
            "chat_examples.json",
        ]:
            assert (ddir / req_file).exists(), f"Missing {demo}/{req_file}"

        agent_def = AgentDefinition.model_validate_json(
            (ddir / "agent_definition.json").read_text(encoding="utf-8")
        )
        ds_lines = [
            EvaluationCase.model_validate_json(ln)
            for ln in (ddir / "evaluation_dataset.jsonl").read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        assert len(ds_lines) >= 20
        if demo == "hr_policy_assistant":
            assert "public_http_api" not in agent_def.selected_tools
            assert "csv_lookup" not in agent_def.selected_tools
        if demo == "ship_spares_procurement":
            assert "csv_lookup" in agent_def.selected_tools
            assert "calculator" in agent_def.selected_tools
