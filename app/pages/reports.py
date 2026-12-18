"""Page 6: Honest Quality Reports & Downloadable Artifacts."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from app.ui_helpers import load_project_artifacts


def render() -> None:
    st.markdown(
        '<div class="forge-header"><h1>Honest Quality Reports</h1>'
        "<p>Inspect baseline vs. final scorecards, remaining failures, limitations, and download JSON/Markdown artifacts.</p></div>",
        unsafe_allow_html=True,
    )

    pdir_str = st.session_state.get("active_project_dir")
    if not pdir_str:
        st.info("Select an active project or demo in the sidebar.")
        return

    pdir = Path(pdir_str)
    arts = load_project_artifacts(pdir)
    manifest = arts.get("manifest")
    baseline = arts.get("baseline_scorecard")
    final = arts.get("final_scorecard")
    agent = arts.get("agent_definition")

    if manifest:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Provider Mode", manifest.provider_mode.upper())
        c2.metric("Baseline Score", f"{manifest.baseline_score:.2%}")
        c3.metric("Final Score", f"{manifest.final_score:.2%}", delta=f"{manifest.score_improvement:+.2%}")
        c4.metric("Iterations", f"{manifest.total_iterations} / 3")

    dl1, dl2, dl3, dl4 = st.columns(4)
    if arts.get("final_report_md"):
        dl1.download_button(
            "Download final_report.md",
            data=arts["final_report_md"],
            file_name="final_report.md",
            mime="text/markdown",
        )
    if arts.get("final_report_json"):
        dl2.download_button(
            "Download final_report.json",
            data=arts["final_report_json"],
            file_name="final_report.json",
            mime="application/json",
        )
    if agent:
        dl3.download_button(
            "Download agent_definition.json",
            data=agent.model_dump_json(indent=2),
            file_name="agent_definition.json",
            mime="application/json",
        )
    if manifest:
        dl4.download_button(
            "Download run_manifest.json",
            data=manifest.model_dump_json(indent=2),
            file_name="run_manifest.json",
            mime="application/json",
        )

    if final:
        rem = [r for r in final.results if not r.passed]
        st.subheader(f"Remaining Failures ({len(rem)})")
        if rem:
            for r in rem:
                st.warning(f"`{r.case_id}` ({r.category}) [{r.failure_category}]: {r.question} — {r.reason}")
        else:
            st.success("Zero remaining failures on the fixed evaluation dataset.")

    if arts.get("final_report_md"):
        st.divider()
        st.markdown(arts["final_report_md"])
    else:
        st.info("Run the full optimization pipeline first to generate `final_report.md`.")
