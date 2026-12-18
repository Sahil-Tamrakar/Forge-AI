"""ForgeAI — The Agent That Builds Agents (Streamlit Multi-Page Platform)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from app.ui_helpers import (
    apply_custom_css,
    discover_available_agents,
    get_app_settings,
    get_repo,
)
from app.pages import (
    build_agent,
    chat,
    configuration,
    dashboard,
    evaluation,
    optimization,
    reports,
)

st.set_page_config(
    page_title="FORGEAI — Autonomous Agent Factory",
    page_icon="⚒️",
    layout="wide",
    initial_sidebar_state="expanded",
)

apply_custom_css()

PAGES = {
    "1. Dashboard": dashboard.render,
    "2. Build an Agent": build_agent.render,
    "3. Agent Configuration": configuration.render,
    "4. Evaluation": evaluation.render,
    "5. Optimization": optimization.render,
    "6. Reports": reports.render,
    "7. Generated Agent Chat": chat.render,
}

with st.sidebar:
    st.markdown("## ⚒️ FORGEAI")
    st.caption("The Agent That Builds Agents")
    st.divider()

    selected_page = st.radio(
        "Navigation",
        list(PAGES.keys()),
        label_visibility="collapsed",
    )
    st.divider()

    st.subheader("LLM Provider Settings")
    default_s = get_app_settings()
    norm_prov = (
        "openai_compatible"
        if default_s.forgeai_provider.lower() in {"openai", "openai_compatible"}
        else default_s.forgeai_provider.lower()
    )
    prov_choices = ["openai_compatible", "ollama", "mock"]
    prov = st.selectbox(
        "Provider",
        prov_choices,
        index=prov_choices.index(norm_prov) if norm_prov in prov_choices else 0,
        key="provider_override",
        help="Use 'openai_compatible' or 'ollama' for real runs; 'mock' is strictly for offline testing.",
    )
    st.text_input("Agent Model", value=default_s.forgeai_model, key="model_override")
    st.text_input(
        "Judge Model (optional)",
        value=default_s.forgeai_judge_model,
        key="judge_model_override",
        help="Leave blank to use the Agent Model, or set an independent judge model.",
    )
    if prov == "mock":
        st.warning("Mock mode active (offline testing only — not real LLM quality).")

    st.divider()
    repo = get_repo()
    agents = discover_available_agents(repo)
    if agents:
        labels = [a["label"] for a in agents]
        cur_idx = 0
        active_pid = st.session_state.get("active_project_id")
        for i, a in enumerate(agents):
            if a["project_id"] == active_pid:
                cur_idx = i
                break
        chosen_label = st.selectbox("Active Project / Agent", labels, index=cur_idx)
        chosen = agents[labels.index(chosen_label)]
        st.session_state["active_project_id"] = chosen["project_id"]
        st.session_state["active_project_dir"] = chosen["project_dir"]
        st.session_state["active_docs_dir"] = chosen["docs_dir"]
        st.session_state["active_agent_path"] = chosen["agent_path"]

PAGES[selected_page]()
