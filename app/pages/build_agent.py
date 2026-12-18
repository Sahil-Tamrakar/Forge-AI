"""Page 2: Build an Agent (Upload, Intake Interview <=5 Qs, Requirements, Groundability, Generation)."""

from __future__ import annotations

import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

from app.ui_helpers import get_app_settings, get_pipeline, get_repo


def render() -> None:
    st.markdown(
        '<div class="forge-header"><h1>Build an Agent</h1>'
        "<p>Provide a brief and knowledge documents. ForgeAI inspects the corpus, asks up to 5 clarification questions, checks groundability, and generates a declarative agent.</p></div>",
        unsafe_allow_html=True,
    )

    brief = st.text_area(
        "Assistant Brief (one paragraph)",
        value=st.session_state.get("build_brief", ""),
        height=110,
        placeholder="Describe who the assistant serves, what topics it should answer, what tools/calculations it needs, and what it must refuse...",
    )
    uploaded_files = st.file_uploader(
        "Upload Knowledge Documents (PDF, DOCX, CSV, MD, TXT)",
        type=["pdf", "docx", "csv", "md", "txt", "json"],
        accept_multiple_files=True,
    )

    col_a, col_b = st.columns([2, 1])
    with col_a:
        custom_docs_dir = st.text_input(
            "Or specify an existing local documents folder path (optional)",
            value=st.session_state.get("build_custom_docs_dir", ""),
        )
    with col_b:
        project_id_input = st.text_input(
            "Project ID (optional)",
            value=st.session_state.get("build_project_id", ""),
            placeholder="auto-generated",
        )

    if uploaded_files:
        st.caption(f"Uploaded {len(uploaded_files)} file(s): " + ", ".join(f.name for f in uploaded_files))

    if st.button("1. Inspect Documents & Start Intake Interview", type="primary"):
        if not brief.strip():
            st.error("Please enter a brief describing the assistant.")
            return
        settings = get_app_settings()
        pid = project_id_input.strip() or f"proj_{uuid.uuid4().hex[:8]}"
        repo = get_repo()
        pdir = repo.get_project_dir(pid)

        if uploaded_files:
            docs_dir = pdir / "uploaded_docs"
            docs_dir.mkdir(parents=True, exist_ok=True)
            for uf in uploaded_files:
                (docs_dir / Path(uf.name).name).write_bytes(uf.getbuffer())
        elif custom_docs_dir.strip() and Path(custom_docs_dir.strip()).is_dir():
            docs_dir = Path(custom_docs_dir.strip()).resolve()
        else:
            st.error("Please upload at least one document or provide a valid folder path.")
            return

        with st.spinner("Ingesting documents, indexing hybrid retrieval, and generating intake questions..."):
            try:
                pipeline = get_pipeline()
                corpus, chunks, engine, intake, emb_name = pipeline.inspect_and_intake(
                    project_id=pid,
                    brief=brief.strip(),
                    docs_dir=docs_dir,
                )
                st.session_state["build_brief"] = brief.strip()
                st.session_state["build_project_id"] = pid
                st.session_state["build_docs_dir"] = str(docs_dir)
                st.session_state["build_corpus"] = corpus
                st.session_state["build_chunks"] = chunks
                st.session_state["build_engine"] = engine
                st.session_state["build_intake"] = intake
                st.session_state["build_emb_name"] = emb_name
                st.session_state["active_project_id"] = pid
                st.session_state["active_project_dir"] = str(pdir)
                st.session_state["active_docs_dir"] = str(docs_dir)
                st.success(
                    f"Inspected {corpus.total_documents} document(s) ({corpus.total_chunks} chunks). "
                    f"Generated {len(intake.questions)} clarification question(s)."
                )
            except Exception as exc:
                st.error(f"Document inspection failed: {exc}")
                return

    intake = st.session_state.get("build_intake")
    corpus = st.session_state.get("build_corpus")
    if corpus is not None:
        with st.expander("Inspected Document Collection", expanded=False):
            st.dataframe(
                pd.DataFrame([d.model_dump() for d in corpus.documents])[
                    ["filename", "file_type", "num_pages", "num_chars", "title"]
                ],
                use_container_width=True,
                hide_index=True,
            )

    if intake is not None:
        st.subheader("Clarification Interview (Max 5 Questions)")
        answers_map: dict[str, str] = {}
        if not intake.questions:
            st.info(intake.skipped_reason or "Brief and documents are already clear; no extra questions needed.")
        else:
            for idx, q in enumerate(intake.questions, start=1):
                st.markdown(f"**Q{idx}. {q.question}**")
                st.caption(f"Reason: {q.reason}")
                hint = f"Suggested: {', '.join(q.suggested_options)}" if q.suggested_options else ""
                answers_map[q.id] = st.text_input(
                    f"Answer for {q.id}",
                    key=f"ans_{q.id}",
                    placeholder=hint,
                )

        if st.button("2. Run Groundability Guard & Generate Agent", type="primary"):
            with st.spinner("Checking topic groundability, building requirements, and generating agent..."):
                try:
                    from forgeai.schemas import ClarificationAnswer, IntakeSession

                    answered = [
                        ClarificationAnswer(question_id=q.id, question=q.question, answer=answers_map.get(q.id, "").strip())
                        for q in intake.questions
                        if answers_map.get(q.id, "").strip()
                    ]
                    updated_intake = IntakeSession(
                        brief=intake.brief,
                        questions=intake.questions,
                        answers=answered,
                        skipped_reason=intake.skipped_reason,
                    )
                    pipeline = get_pipeline()
                    design = pipeline.design_agent(
                        project_id=st.session_state["build_project_id"],
                        brief=st.session_state["build_brief"],
                        docs_dir=Path(st.session_state["build_docs_dir"]),
                        corpus=st.session_state["build_corpus"],
                        chunks=st.session_state["build_chunks"],
                        retrieval_engine=st.session_state["build_engine"],
                        intake=updated_intake,
                        embedding_backend_name=st.session_state["build_emb_name"],
                    )
                    st.session_state["build_design"] = design
                    st.session_state["active_agent_path"] = str(design.project_dir / "agent_definition.json")
                    st.success(
                        f"Generated Agent **{design.agent_definition.identity.name}** "
                        f"(`{design.agent_definition.identity.agent_id}` v{design.agent_definition.identity.version})!"
                    )
                except Exception as exc:
                    st.error(f"Agent generation failed: {exc}")

    design = st.session_state.get("build_design")
    if design is not None:
        st.divider()
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Groundability Guard Results")
            st.metric("Overall Groundability", f"{design.groundability.overall_groundability_score:.0%}")
            rows = [
                {
                    "Topic": t.topic,
                    "Status": t.status,
                    "Score": t.support_score,
                    "Docs": ", ".join(t.supporting_documents),
                    "Gap": t.gap_description,
                }
                for t in design.groundability.topics
            ]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            if design.groundability.warnings:
                for w in design.groundability.warnings:
                    st.warning(w)
        with c2:
            st.subheader("Generated Requirements Preview")
            st.markdown(f"**Assistant:** {design.requirements.assistant_name}")
            st.markdown(f"**Audience:** {design.requirements.intended_audience}")
            st.markdown(f"**Tone:** {design.requirements.tone}")
            st.markdown(f"**Tools Selected:** `{design.agent_definition.selected_tools}`")
            with st.expander("Full requirements.md"):
                from forgeai.requirements.generator import RequirementsGenerator

                st.markdown(RequirementsGenerator.render_markdown(design.requirements))
