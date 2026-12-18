"""Page 5: Bounded Critic-Optimizer (Hard Max 3 Iterations)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from app.ui_helpers import get_app_settings, get_repo, load_project_artifacts
from forgeai.evaluation.runner import EvaluationRunner
from forgeai.judge.automated_judge import AutomatedJudge
from forgeai.optimizer.critic_optimizer import CriticOptimizer
from forgeai.providers.factory import create_provider
from forgeai.reporting.report_builder import ReportBuilder
from forgeai.runtime.runner import AgentRuntime


def render() -> None:
    st.markdown(
        '<div class="forge-header"><h1>Critic–Optimizer</h1>'
        "<p>Classifies failures into 4 categories, applies targeted mutations, rolls back regressions, and enforces a hard limit of 3 iterations.</p></div>",
        unsafe_allow_html=True,
    )

    pdir_str = st.session_state.get("active_project_dir")
    docs_str = st.session_state.get("active_docs_dir")
    if not pdir_str or not docs_str:
        st.info("Select an active project/demo in the sidebar first.")
        return

    pdir = Path(pdir_str)
    docs_dir = Path(docs_str)
    arts = load_project_artifacts(pdir)
    agent = arts.get("agent_definition")
    eval_cases = arts.get("eval_cases")
    dataset_meta = arts.get("dataset_meta")

    if st.button(
        "Run Bounded Critic–Optimizer (Max 3 Iterations)",
        type="primary",
        disabled=not (agent and eval_cases and dataset_meta),
    ):
        with st.spinner("Running Baseline + up to 3 targeted optimization iterations..."):
            try:
                settings = get_app_settings()
                agent_llm = create_provider(settings, role="agent")
                judge_llm = create_provider(settings, role="judge")
                runtime = AgentRuntime(
                    definition=agent,
                    docs_dir=docs_dir,
                    provider=agent_llm,
                    persist_index_dir=pdir / "chroma_runtime",
                    embedding_backend_pref=settings.forgeai_embedding_backend,
                )
                opt = CriticOptimizer(
                    critic_provider=agent_llm,
                    eval_runner=EvaluationRunner(AutomatedJudge(provider=judge_llm)),
                    max_iterations=settings.effective_max_optimization_iterations,
                )
                res = opt.optimize(
                    initial_definition=agent,
                    runtime=runtime,
                    cases=eval_cases,
                    expected_dataset_sha256=dataset_meta.dataset_sha256,
                )
                CriticOptimizer.save_iteration_logs(res.iterations, pdir)
                repo = get_repo()
                repo.save_agent_version(res.best_agent_definition, approved=True)
                repo.save_evaluation_run(res.baseline_scorecard)
                repo.save_evaluation_run(res.final_scorecard)
                for it in res.iterations:
                    repo.save_iteration_log(agent.project_id, it)

                from forgeai.ingestion.loader import DocumentIngestor

                corpus, _, _ = DocumentIngestor().ingest_folder(docs_dir)
                ReportBuilder.save_all(
                    output_dir=pdir,
                    brief=arts.get("brief") or agent.identity.description,
                    corpus=corpus,
                    requirements=arts["requirements"],
                    groundability=arts["groundability"],
                    final_agent=res.best_agent_definition,
                    dataset_meta=dataset_meta,
                    opt_result=res,
                    embedding_backend=settings.forgeai_embedding_backend,
                )
                st.success(
                    f"Optimization finished ({res.total_iterations_run}/3 iterations): "
                    f"{res.baseline_scorecard.overall_score:.2%} -> {res.final_scorecard.overall_score:.2%}"
                )
                st.rerun()
            except Exception as exc:
                st.error(f"Optimization failed: {exc}")

    baseline = arts.get("baseline_scorecard")
    final = arts.get("final_scorecard") or baseline
    iterations = arts.get("iterations") or []

    if baseline is None:
        st.info("Run Evaluation or Critic–Optimizer to view baseline and iteration metrics.")
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Baseline Score", f"{baseline.overall_score:.2%}")
    c2.metric(
        "Final Score",
        f"{final.overall_score:.2%}",
        delta=f"{(final.overall_score - baseline.overall_score):+.2%}",
    )
    c3.metric("Iterations Executed", f"{len(iterations)} / 3 (Hard Max)")
    c4.metric("Rollbacks", sum(1 for it in iterations if it.rollback_occurred))

    if iterations:
        chart_rows = [{"Step": "Baseline", "Score": baseline.overall_score}]
        for it in iterations:
            chart_rows.append({"Step": f"Iteration {it.iteration}", "Score": it.score_after})
        fig = px.line(
            pd.DataFrame(chart_rows),
            x="Step",
            y="Score",
            markers=True,
            range_y=[0, 1.05],
            title="Score Trajectory Across Bounded Iterations",
        )
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Iteration Change Log & Rollback History")
        for it in iterations:
            status_tag = "ACCEPTED" if it.accepted else "ROLLED BACK"
            with st.expander(
                f"Iteration {it.iteration} [{status_tag}] — {it.score_before:.3f} -> {it.score_after:.3f} ({it.score_delta:+.3f})",
                expanded=True,
            ):
                st.markdown(f"**Failure Categories:** `{it.failure_categories}`")
                st.markdown(f"**What Changed:** {it.what_changed}")
                st.markdown(f"**Why Changed:** {it.why_changed}")
                st.markdown(f"**Target Failed Cases:** `{it.target_failures}`")
                c_prev, c_new = st.columns(2)
                with c_prev:
                    st.caption("Previous Config")
                    st.json(it.previous_config)
                with c_new:
                    st.caption("New Config")
                    st.json(it.new_config)
    else:
        st.info("No optimization mutations were needed or run yet (baseline already satisfied criteria or optimization hasn't been triggered).")
