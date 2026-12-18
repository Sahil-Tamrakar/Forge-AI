"""Page 3: Agent Configuration Inspection & Approval."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from app.ui_helpers import get_repo, load_project_artifacts


def render() -> None:
    st.markdown(
        '<div class="forge-header"><h1>Agent Configuration</h1>'
        "<p>Inspect the declarative agent definition, retrieval settings, selected tools, output contract, and document coverage.</p></div>",
        unsafe_allow_html=True,
    )

    pdir_str = st.session_state.get("active_project_dir")
    if not pdir_str:
        st.info("Select an existing project/demo in the sidebar or build a new agent on Page 2.")
        return

    arts = load_project_artifacts(Path(pdir_str))
    agent = arts.get("agent_definition")
    ground = arts.get("groundability")
    if agent is None:
        st.warning("No agent_definition.json found for the active project yet.")
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Agent Name", agent.identity.name)
    c2.metric("Version", f"v{agent.identity.version}")
    c3.metric("Selected Tools", len(agent.selected_tools))
    c4.metric("Top-K / Strategy", f"{agent.retrieval_config.top_k} / {agent.retrieval_config.strategy}")

    if st.button("Approve Agent Definition for Evaluation", type="primary"):
        repo = get_repo()
        repo.approve_agent_version(agent.project_id, agent.identity.version)
        st.success(f"Approved {agent.identity.name} v{agent.identity.version}.")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("System Prompt")
        st.text_area("Generated System Prompt", value=agent.system_prompt, height=340, disabled=True)
        st.subheader("Output Contract")
        st.json(agent.output_contract.model_dump())

    with col2:
        st.subheader("Retrieval Configuration")
        st.json(agent.retrieval_config.model_dump())
        st.subheader("Selected Tools & Rationale")
        if agent.selected_tools:
            for tid in agent.selected_tools:
                st.success(f"**{tid}** — {agent.tool_selection_rationale.get(tid, 'Required by brief.')}")
        else:
            st.info("No external tools selected (purely document-grounded Q&A).")

    if ground is not None:
        st.subheader("Document Coverage & Refusal Boundaries")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Topic": t.topic,
                        "Status": t.status,
                        "Support Score": t.support_score,
                        "Supporting Docs": ", ".join(t.supporting_documents),
                        "Gap": t.gap_description,
                    }
                    for t in ground.topics
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
