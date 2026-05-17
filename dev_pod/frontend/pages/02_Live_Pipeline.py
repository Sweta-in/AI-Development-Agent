"""Page 02: Live Pipeline — Real-time phase progress and streaming output.

Shows the pipeline executing with phase cards, streaming logs, and
live preview of current phase output.
"""
from __future__ import annotations

import asyncio
import io
import os
import sys
import time
import zipfile

import streamlit as st

# Ensure project root is on path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from config import Config, get_config
from frontend.components.phase_card import render_phase_header
from orchestrator.graph import run_pipeline


def _get_config() -> Config:
    """Get config from session state or create new."""
    if "config" not in st.session_state:
        st.session_state.config = get_config()
    return st.session_state.config


def _create_zip_archive(state: dict) -> bytes:
    """Create a zip archive of all project artifacts.

    Args:
        state: PodState dict with code, tests, and deployment.

    Returns:
        Bytes of the zip archive.
    """
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        # Source code files
        for path, content in state.get("code", {}).items():
            zf.writestr(path, content)

        # Test files
        for path, content in state.get("tests", {}).items():
            zf.writestr(path, content)

        # Deployment files
        deployment = state.get("deployment", {})
        if deployment.get("dockerfile"):
            zf.writestr("Dockerfile", deployment["dockerfile"])
        if deployment.get("docker_compose"):
            zf.writestr("docker-compose.yml", deployment["docker_compose"])
        if deployment.get("ci_yaml"):
            zf.writestr(".github/workflows/ci.yml", deployment["ci_yaml"])
        if deployment.get("runbook"):
            zf.writestr("RUNBOOK.md", deployment["runbook"])

        # Architecture doc
        arch = state.get("architecture", {})
        if arch.get("overview"):
            zf.writestr("ARCHITECTURE.md", f"# Architecture\n\n{arch['overview']}")

    buffer.seek(0)
    return buffer.getvalue()


def _render_preview(state: dict) -> None:
    """Render a live preview of the current phase output.

    Args:
        state: Current PodState dict.
    """
    phase = state.get("phase", "init")
    phase_statuses = state.get("phase_status", {})

    # Show preview based on what's been completed
    if phase_statuses.get("ba") == "done" and state.get("user_stories"):
        with st.expander("🔍 User Stories", expanded=(phase == "ba")):
            stories = state["user_stories"]
            st.metric("Stories Generated", len(stories))
            for story in stories[:5]:
                st.markdown(
                    f"**{story.get('id', '?')}**: {story.get('title', '?')} "
                    f"— _{story.get('priority', '?')}_ "
                    f"({story.get('story_points', '?')} pts)"
                )
            if len(stories) > 5:
                st.caption(f"... and {len(stories) - 5} more stories")

    if phase_statuses.get("sa") == "done" and state.get("architecture"):
        with st.expander("🏗️ Architecture", expanded=(phase == "sa")):
            arch = state["architecture"]
            st.markdown(f"**Overview:** {arch.get('overview', 'N/A')[:300]}...")
            if arch.get("tech_stack"):
                st.markdown("**Tech Stack:**")
                for layer, tech in arch["tech_stack"].items():
                    st.markdown(f"  - `{layer}`: {tech}")
            file_plan = state.get("file_plan", [])
            st.metric("Files Planned", len(file_plan))

    if phase_statuses.get("dev") == "done" and state.get("code"):
        with st.expander("💻 Code", expanded=(phase == "dev")):
            code = state["code"]
            st.metric("Files Generated", len(code))
            total_lines = sum(c.count("\n") + 1 for c in code.values())
            st.metric("Total Lines of Code", f"{total_lines:,}")
            st.markdown("**Files:**")
            for path in sorted(code.keys())[:10]:
                lines = code[path].count("\n") + 1
                st.markdown(f"  - `{path}` ({lines} lines)")
            if len(code) > 10:
                st.caption(f"... and {len(code) - 10} more files")

    if phase_statuses.get("qa") == "done" and state.get("test_results"):
        with st.expander("🧪 Tests", expanded=(phase == "qa")):
            results = state["test_results"]
            col1, col2, col3 = st.columns(3)
            col1.metric("Passed", results.get("passed", 0))
            col2.metric("Failed", results.get("failed", 0))
            col3.metric("Coverage", f"{results.get('coverage_pct', 0)}%")

    if phase_statuses.get("devops") == "done" and state.get("deployment"):
        with st.expander("🚀 DevOps", expanded=(phase == "devops")):
            deploy = state["deployment"]
            files_list: list[str] = []
            if deploy.get("dockerfile"):
                files_list.append("Dockerfile")
            if deploy.get("docker_compose"):
                files_list.append("docker-compose.yml")
            if deploy.get("ci_yaml"):
                files_list.append("ci.yml")
            if deploy.get("runbook"):
                files_list.append("RUNBOOK.md")
            st.metric("Deployment Files", len(files_list))
            for f in files_list:
                st.markdown(f"  - ✅ `{f}`")


def main() -> None:
    """Render the Live Pipeline page."""
    st.markdown(
        """
        <h1 style="
            background: linear-gradient(135deg, #10b981, #06b6d4, #3b82f6);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            font-size: 2.2rem;
            margin-bottom: 0.3rem;
        ">⚡ Live Pipeline</h1>
        <p style="color: #94a3b8; font-size: 1rem; margin-bottom: 1.5rem;">
            Watch your project being built in real time.
        </p>
        """,
        unsafe_allow_html=True,
    )

    config = _get_config()

    # Check if we have a project to run
    if "pod_state" not in st.session_state:
        st.info(
            "👈 No active project. Go to **New Project** to create one and start the pipeline."
        )
        return

    state = st.session_state.pod_state

    # ── Phase Header ─────────────────────────────────────────────────────
    render_phase_header(
        phase_statuses=state.get("phase_status", {}),
        token_usage=state.get("token_usage", {}),
        budgets=config.PHASE_BUDGETS,
    )

    st.markdown("---")

    # ── Pipeline Controls ────────────────────────────────────────────────
    control_col1, control_col2, control_col3, control_col4 = st.columns([1, 1, 1, 1])

    with control_col1:
        should_run = st.button(
            "▶️ Run Pipeline",
            type="primary",
            disabled=state.get("phase") in ("complete", "running"),
            key="run_pipeline_btn",
        )

    with control_col2:
        if "paused" not in st.session_state:
            st.session_state.paused = False

        if st.session_state.get("pipeline_active", False):
            if st.button(
                "⏸️ Pause" if not st.session_state.paused else "▶️ Continue",
                key="pause_btn",
            ):
                st.session_state.paused = not st.session_state.paused

    with control_col3:
        if state.get("phase") == "complete":
            zip_data = _create_zip_archive(state)
            st.download_button(
                "⬇️ Download All",
                data=zip_data,
                file_name=f"{state.get('project_name', 'project')}_artifacts.zip",
                mime="application/zip",
                key="download_all_btn",
            )

    with control_col4:
        if state.get("phase") in ("complete", "failed"):
            if st.button("🔄 Reset", key="reset_btn"):
                st.session_state.pop("pod_state", None)
                st.session_state.pop("pipeline_running", None)
                st.session_state.pop("pipeline_active", None)
                st.rerun()

    st.markdown("---")

    # ── Main Content: Logs + Preview ─────────────────────────────────────
    log_col, preview_col = st.columns([3, 2])

    with log_col:
        st.markdown("### 📋 Pipeline Logs")
        log_container = st.container(height=500)
        with log_container:
            logs = state.get("logs", [])
            if logs:
                for log_entry in logs:
                    # Color-code log entries
                    if "[ERROR" in log_entry:
                        st.markdown(
                            f"<p style='color: #ef4444; font-size: 0.82rem; "
                            f"font-family: monospace; margin: 2px 0;'>{log_entry}</p>",
                            unsafe_allow_html=True,
                        )
                    elif "WARNING" in log_entry:
                        st.markdown(
                            f"<p style='color: #f59e0b; font-size: 0.82rem; "
                            f"font-family: monospace; margin: 2px 0;'>{log_entry}</p>",
                            unsafe_allow_html=True,
                        )
                    elif "complete" in log_entry.lower() or "done" in log_entry.lower():
                        st.markdown(
                            f"<p style='color: #10b981; font-size: 0.82rem; "
                            f"font-family: monospace; margin: 2px 0;'>{log_entry}</p>",
                            unsafe_allow_html=True,
                        )
                    else:
                        st.markdown(
                            f"<p style='color: #cbd5e1; font-size: 0.82rem; "
                            f"font-family: monospace; margin: 2px 0;'>{log_entry}</p>",
                            unsafe_allow_html=True,
                        )
            else:
                st.markdown(
                    "<p style='color: #64748b; font-style: italic;'>"
                    "Waiting for pipeline to start...</p>",
                    unsafe_allow_html=True,
                )

    with preview_col:
        st.markdown("### 👁️ Live Preview")
        _render_preview(state)

    # ── Run Pipeline Logic ───────────────────────────────────────────────
    if should_run and state.get("phase") not in ("complete", "failed"):
        st.session_state.pipeline_active = True
        st.session_state.paused = False

        progress_bar = st.progress(0, text="Initializing pipeline...")
        status_placeholder = st.empty()

        phase_progress = {
            "init": 0,
            "ba": 20,
            "sa": 40,
            "dev": 60,
            "qa": 80,
            "devops": 95,
            "complete": 100,
            "failed": 100,
        }

        try:
            # Run pipeline using asyncio
            async def _execute_pipeline() -> None:
                async for updated_state in run_pipeline(state, config):
                    # Update session state
                    st.session_state.pod_state = updated_state

                    # Update progress
                    current_phase = updated_state.get("phase", "init")
                    progress = phase_progress.get(current_phase, 0)
                    progress_bar.progress(
                        progress / 100,
                        text=f"Phase: {current_phase.upper()}",
                    )

                    # Check for pause
                    if st.session_state.get("paused", False):
                        status_placeholder.warning("⏸️ Pipeline paused. Click Continue to resume.")
                        while st.session_state.get("paused", False):
                            await asyncio.sleep(0.5)

            # Run the async pipeline
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(_execute_pipeline())
            finally:
                loop.close()

            # Pipeline finished
            final_state = st.session_state.pod_state
            if final_state.get("phase") == "complete":
                progress_bar.progress(1.0, text="✅ Pipeline Complete!")
                status_placeholder.success(
                    "🎉 Pipeline completed successfully! "
                    "Check the Artifacts page to browse generated files."
                )
                st.balloons()
            elif final_state.get("phase") == "failed":
                progress_bar.progress(1.0, text="❌ Pipeline Failed")
                errors = final_state.get("errors", [])
                status_placeholder.error(
                    f"Pipeline failed with {len(errors)} error(s). "
                    f"Check logs for details."
                )

        except Exception as exc:
            progress_bar.progress(1.0, text="❌ Error")
            status_placeholder.error(f"Pipeline execution error: {exc}")
            state["errors"].append(f"Execution error: {exc}")
            state["phase"] = "failed"
            st.session_state.pod_state = state

        finally:
            st.session_state.pipeline_active = False

        # Rerun to update UI
        st.rerun()

    # ── Error Display ────────────────────────────────────────────────────
    errors = state.get("errors", [])
    if errors:
        with st.expander(f"⚠️ Errors ({len(errors)})", expanded=False):
            for i, error in enumerate(errors, 1):
                st.error(f"**Error {i}:** {error}")

    # ── Token Usage Summary ──────────────────────────────────────────────
    token_usage = state.get("token_usage", {})
    if token_usage:
        st.markdown("---")
        st.markdown("### 📊 Token Usage Summary")

        usage_cols = st.columns(len(token_usage) if token_usage else 1)
        for col, (phase_key, tokens) in zip(usage_cols, token_usage.items()):
            budget = config.PHASE_BUDGETS.get(phase_key, 0)
            with col:
                pct = (tokens / budget * 100) if budget > 0 else 0
                st.metric(
                    phase_key.upper(),
                    f"{tokens:,}",
                    delta=f"{pct:.0f}% of budget",
                    delta_color="normal" if pct < 90 else "inverse",
                )


# Run the page
main()
