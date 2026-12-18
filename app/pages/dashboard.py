"""Page 1: FORGEAI Executive Dashboard."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.ui_helpers import discover_available_agents, get_repo


def render() -> None:
    st.markdown(
        '<div class="forge-header"><h1>FORGEAI Dashboard</h1>'
        "<p>Overview of autonomous agent builds, groundability checks, evaluations, and optimization runs.</p></div>",
        unsafe_allow_html=True,
    )

    repo = get_repo()
    metrics = repo.get_dashboard_metrics()
    agents = discover_available_agents(repo)
    runs = repo.list_evaluation_runs()
    projects = repo.list_projects()

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Generated Agents", len(agents))
    c2.metric("Workspace Projects", metrics["total_projects"])
    c3.metric("Evaluation Runs", metrics["total_eval_runs"])
    c4.metric("Avg Eval Score", f"{metrics['average_score']:.1%}")
    c5.metric(
        "Passed / Failed Cases",
        f"{metrics['passed_cases']} / {metrics['failed_cases']}",
    )

    st.divider()
    col_l, col_r = st.columns(2)

    with col_l:
        st.subheader("Recent Factory Projects")
        if projects:
            df_proj = pd.DataFrame(projects)[["project_id", "name", "status", "updated_at"]]
            st.dataframe(df_proj, use_container_width=True, hide_index=True)
        else:
            st.info("No workspace projects yet. Go to **2. Build an Agent** or explore pre-built Demo agents in the sidebar.")

    with col_r:
        st.subheader("Recent Evaluation Runs")
        if runs:
            df_runs = pd.DataFrame(runs)[
                ["project_id", "agent_version", "iteration", "provider_mode", "overall_score", "passed_cases", "total_cases"]
            ]
            st.dataframe(df_runs, use_container_width=True, hide_index=True)
        else:
            st.info("No evaluation runs recorded in SQLite yet.")

    st.subheader("Available Agents (Workspace + Committed Demos)")
    if agents:
        st.dataframe(
            pd.DataFrame(agents)[["label", "project_id", "docs_dir"]],
            use_container_width=True,
            hide_index=True,
        )
