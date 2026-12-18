"""Page 7: Generic Generated Agent Chat Runner."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from app.ui_helpers import discover_available_agents, get_app_settings, get_repo
from forgeai.providers.factory import create_provider
from forgeai.runtime.runner import AgentRuntime


def render() -> None:
    st.markdown(
        '<div class="forge-header"><h1>Generated Agent Chat</h1>'
        "<p>Interact with any generated ForgeAI agent through the single generic runtime.</p></div>",
        unsafe_allow_html=True,
    )

    repo = get_repo()
    agents = discover_available_agents(repo)
    if not agents:
        st.info("No generated agents found. Build an agent on Page 2 or ensure demo_runs/ exists.")
        return

    labels = [a["label"] for a in agents]
    default_idx = 0
    active_pid = st.session_state.get("active_project_id")
    for i, a in enumerate(agents):
        if a["project_id"] == active_pid:
            default_idx = i
            break

    chosen_label = st.selectbox("Select Generated Agent", labels, index=default_idx)
    chosen = agents[labels.index(chosen_label)]

    settings = get_app_settings()
    cache_key = f"{chosen['agent_path']}|{settings.forgeai_provider}|{settings.forgeai_model}"

    if st.session_state.get("chat_runtime_key") != cache_key:
        with st.spinner("Loading generic AgentRuntime and knowledge index..."):
            llm = create_provider(settings, role="agent")
            runtime = AgentRuntime.from_definition_file(
                definition_path=Path(chosen["agent_path"]),
                docs_dir=Path(chosen["docs_dir"]),
                provider=llm,
                embedding_backend_pref=settings.forgeai_embedding_backend,
            )
            st.session_state["chat_runtime"] = runtime
            st.session_state["chat_runtime_key"] = cache_key
            st.session_state["chat_history"] = []

    runtime: AgentRuntime = st.session_state["chat_runtime"]

    c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
    c1.markdown(f"**Agent:** `{runtime.definition.identity.name}` (v{runtime.definition.identity.version})")
    c2.markdown(f"**Tools:** `{', '.join(runtime.definition.selected_tools) or 'None'}`")
    c3.markdown(f"**Mode:** `{settings.forgeai_provider}`")
    if c4.button("Clear Chat"):
        st.session_state["chat_history"] = []
        st.rerun()

    for msg in st.session_state.get("chat_history", []):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                meta = msg.get("meta") or {}
                if meta.get("refused"):
                    st.warning("Refusal boundary triggered (unsupported or out-of-scope request).")
                if meta.get("tool_calls"):
                    with st.expander("Tool Calls Executed"):
                        st.json(meta["tool_calls"])
                if meta.get("citations"):
                    with st.expander(f"Source Citations ({len(meta['citations'])})"):
                        for cit in meta["citations"]:
                            st.markdown(f"- **{cit['filename']} | {cit['page_or_section']}**: {cit['excerpt'][:240]}...")
                if meta.get("retrieved"):
                    with st.expander(f"Retrieved Document Chunks ({len(meta['retrieved'])})"):
                        for ref in meta["retrieved"]:
                            st.markdown(f"- `{ref['filename']} | {ref['page_or_section']}` (score={ref['score']}): {ref['excerpt'][:200]}...")

    if prompt := st.chat_input("Ask the selected agent a question..."):
        st.session_state["chat_history"].append({"role": "user", "content": prompt})
        llm_hist = [
            {"role": m["role"], "content": m["content"]}
            for m in st.session_state["chat_history"][:-1]
        ]
        with st.spinner("Retrieving evidence and generating grounded response..."):
            resp = runtime.ask(prompt, history=llm_hist)
        st.session_state["chat_history"].append(
            {
                "role": "assistant",
                "content": resp.answer,
                "meta": {
                    "refused": resp.refused,
                    "citations": [c.model_dump() for c in resp.citations],
                    "retrieved": [r.model_dump() for r in resp.retrieved_chunks],
                    "tool_calls": [t.model_dump() for t in resp.tool_calls],
                },
            }
        )
        st.rerun()
