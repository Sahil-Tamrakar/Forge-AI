"""Page 4: Evaluation Dataset Generation & Automated Judge Results."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from app.ui_helpers import get_app_settings, get_pipeline, get_repo, load_project_artifacts
from forgeai.evaluation.runner import EvaluationRunner
from forgeai.ingestion.loader import DocumentIngestor
from forgeai.judge.automated_judge import AutomatedJudge
from forgeai.providers.factory import create_provider
from forgeai.retrieval.embeddings import create_embedding_backend
from forgeai.retrieval.engine import HybridRetrievalEngine
from forgeai.runtime.runner import AgentRuntime
from forgeai.evaluation.dataset_generator import EvaluationDatasetGenerator


def render() -> None:
    st.markdown(
        '<div class="forge-header"><h1>Evaluation</h1>'
        "<p>Automatically generate >= 20 multi-category evaluation cases and evaluate the agent with deterministic checks + LLM-as-a-judge.</p></div>",
        unsafe_allow_html=True,
    )

    pdir_str = st.session_state.get("active_project_dir")
    docs_str = st.session_state.get("active_docs_dir")
    if not pdir_str or not docs_str:
        st.info("Select an active project/demo in the sidebar or build an agent first.")
        return

    pdir = Path(pdir_str)
    docs_dir = Path(docs_str)
    arts = load_project_artifacts(pdir)
    agent = arts.get("agent_definition")
    if agent is None:
        st.warning("Generate an agent definition first before evaluating.")
        return

    col_btn1, col_btn2 = st.columns(2)
    with col_btn1:
        if st.button("Generate Evaluation Dataset (>= 20 cases)", type="primary"):
            with st.spinner("Analyzing documents and generating validated evaluation dataset..."):
                try:
                    settings = get_app_settings()
                    provider = create_provider(settings, role="agent")
                    corpus, chunks, _ = DocumentIngestor().ingest_folder(docs_dir)
                    emb = create_embedding_backend(
                        settings.forgeai_embedding_backend, model_name=settings.forgeai_embedding_model
                    )
                    engine = HybridRetrievalEngine(f"{agent.project_id}_evalgen", embedding_backend=emb)
                    engine.index_chunks(chunks)
                    eval_gen = EvaluationDatasetGenerator(provider=provider, min_cases=settings.effective_min_eval_cases)
                    cases, meta = eval_gen.generate(
                        project_id=agent.project_id,
                        brief=arts.get("brief") or agent.identity.description,
                        corpus=corpus,
                        chunks=chunks,
                        retrieval_engine=engine,
                    )
                    EvaluationDatasetGenerator.save_dataset(cases, meta, pdir)
                    st.success(f"Generated {len(cases)} evaluation cases (SHA-256: {meta.dataset_sha256[:12]}...).")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Dataset generation failed: {exc}")

    eval_cases = arts.get("eval_cases")
    dataset_meta = arts.get("dataset_meta")

    with col_btn2:
        if st.button("Run Automated Evaluation", disabled=not bool(eval_cases)):
            with st.spinner("Running agent and automated judge across all evaluation cases..."):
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
                    runner = EvaluationRunner(judge=AutomatedJudge(provider=judge_llm))
                    scorecard = runner.run(runtime, eval_cases, iteration=0)
                    (pdir / "baseline_scorecard.json").write_text(scorecard.model_dump_json(indent=2), encoding="utf-8")
                    get_repo().save_evaluation_run(scorecard)
                    st.success(f"Evaluation complete: {scorecard.overall_score:.2%} ({scorecard.passed_cases}/{scorecard.total_cases} passed).")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Evaluation failed: {exc}")

    if eval_cases and dataset_meta:
        st.subheader(f"Generated Evaluation Dataset ({len(eval_cases)} cases)")
        c1, c2 = st.columns([1, 2])
        with c1:
            cat_df = pd.DataFrame(
                [{"Category": k, "Count": v} for k, v in dataset_meta.category_counts.items()]
            )
            fig = px.pie(cat_df, names="Category", values="Count", title="Test Case Distribution")
            st.plotly_chart(fig, use_container_width=True)
        with c2:
            ds_rows = [
                {
                    "ID": c.id,
                    "Category": c.category,
                    "Question": c.question,
                    "Expected Sources": ", ".join(c.expected_sources),
                    "Must Refuse": c.must_refuse,
                }
                for c in eval_cases
            ]
            st.dataframe(pd.DataFrame(ds_rows), use_container_width=True, hide_index=True)

    scorecard = arts.get("final_scorecard") or arts.get("baseline_scorecard")
    if scorecard is not None:
        st.divider()
        st.subheader(f"Evaluation Scorecard (v{scorecard.agent_version} | Mode: {scorecard.provider_mode.upper()})")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Overall Score", f"{scorecard.overall_score:.2%}")
        m2.metric("Passed / Total", f"{scorecard.passed_cases} / {scorecard.total_cases}")
        m3.metric("Agent Model", scorecard.agent_model)
        m4.metric("Judge Model", scorecard.judge_model)

        res_df = pd.DataFrame(
            [
                {
                    "ID": r.case_id,
                    "Category": r.category,
                    "Score": r.score,
                    "Passed": r.passed,
                    "Failure": r.failure_category or "-",
                    "Question": r.question,
                }
                for r in scorecard.results
            ]
        )
        st.dataframe(res_df, use_container_width=True, hide_index=True)

        st.subheader("Inspect Individual Evaluation Case")
        selected_id = st.selectbox("Select Case ID", [r.case_id for r in scorecard.results])
        chosen_res = next(r for r in scorecard.results if r.case_id == selected_id)
        matching_case = next((c for c in (eval_cases or []) if c.id == selected_id), None)

        col_l, col_r = st.columns(2)
        with col_l:
            st.markdown("**Question:** " + chosen_res.question)
            if matching_case:
                st.markdown("**Expected Key Facts:**")
                for f in matching_case.expected_key_facts:
                    st.markdown(f"- {f}")
                st.markdown("**Reference Answer:** " + matching_case.reference_answer)
            st.markdown("**Agent Answer:**")
            st.info(chosen_res.agent_answer)
        with col_r:
            st.markdown(f"**Score:** `{chosen_res.score:.3f}` | **Passed:** `{chosen_res.passed}`")
            st.markdown("**Judge Reason:** " + chosen_res.reason)
            st.json(chosen_res.dimensions.model_dump())
            st.json(chosen_res.deterministic_checks)
            with st.expander("Retrieved Evidence & Citations"):
                for ev in chosen_res.retrieved_chunks:
                    st.markdown(f"- `{ev.filename} | {ev.page_or_section}` (score={ev.score}): {ev.excerpt[:250]}...")
