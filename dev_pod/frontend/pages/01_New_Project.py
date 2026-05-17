"""Page 01: New Project — Requirement input, document upload, and pipeline launch.

Provides the project setup form with requirement input, optional document
upload, budget configuration, and the pipeline launch button.
"""
from __future__ import annotations

import sys
import os
import uuid

import streamlit as st

# Ensure project root is on path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from config import Config, get_config
from memory.rag import PodMemory
from models.state import create_initial_state
from frontend.components.upload_handler import UploadHandler


def _get_config() -> Config:
    """Get or create config from session state."""
    if "config" not in st.session_state:
        st.session_state.config = get_config()
    return st.session_state.config


def _get_memory(project_id: str) -> PodMemory:
    """Get or create memory instance."""
    return PodMemory(project_id=project_id, config=_get_config())


def main() -> None:
    """Render the New Project page."""
    st.markdown(
        """
        <h1 style="
            background: linear-gradient(135deg, #6366f1, #8b5cf6, #a78bfa);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            font-size: 2.2rem;
            margin-bottom: 0.3rem;
        ">🚀 New Project</h1>
        <p style="color: #94a3b8; font-size: 1rem; margin-bottom: 2rem;">
            Define your requirements and let the AI Dev Pod build it for you.
        </p>
        """,
        unsafe_allow_html=True,
    )

    config = _get_config()

    # ── Project Setup Section ────────────────────────────────────────────
    st.markdown("### 📋 Project Setup")

    project_name = st.text_input(
        "Project Name",
        placeholder="my-awesome-project",
        help="A short name for your project (letters, numbers, hyphens)",
        key="new_project_name",
    )

    requirement = st.text_area(
        "Requirement / Problem Statement",
        placeholder=(
            "Build a REST API for a task management app with user "
            "authentication, CRUD operations for tasks and projects, "
            "role-based access control, and real-time notifications..."
        ),
        height=200,
        help="Describe what you want built in plain English. Be as detailed as possible.",
        key="new_project_requirement",
    )

    max_story_points = st.number_input(
        "Max Story Points per Story",
        min_value=1,
        max_value=21,
        value=8,
        help="Upper limit for story point estimation per user story.",
        key="new_project_max_sp",
    )

    # ── Document Upload Section ──────────────────────────────────────────
    st.markdown("---")
    st.markdown("### 📎 Document Upload (Optional Context)")
    st.markdown(
        "<p style='color: #94a3b8; font-size: 0.85rem;'>"
        "Upload requirement docs, wireframes, API specs, or any context "
        "that should inform the development process."
        "</p>",
        unsafe_allow_html=True,
    )

    uploaded_files = st.file_uploader(
        "Upload documents",
        type=["pdf", "docx", "txt", "md", "png", "jpg", "jpeg"],
        accept_multiple_files=True,
        help="Supported: PDF, DOCX, TXT, MD, PNG, JPG",
        key="new_project_uploads",
    )

    # Track uploaded docs in session state
    if "uploaded_docs_info" not in st.session_state:
        st.session_state.uploaded_docs_info = []

    if "temp_project_id" not in st.session_state:
        st.session_state.temp_project_id = uuid.uuid4().hex[:12]

    # Process new uploads
    if uploaded_files:
        temp_pid = st.session_state.temp_project_id
        memory = _get_memory(temp_pid)
        handler = UploadHandler(memory)

        for uploaded_file in uploaded_files:
            # Check if already processed
            already_processed = any(
                d["filename"] == uploaded_file.name
                for d in st.session_state.uploaded_docs_info
            )
            if not already_processed:
                with st.spinner(f"Processing {uploaded_file.name}..."):
                    result = handler.ingest_file(uploaded_file)
                    st.session_state.uploaded_docs_info.append(result)
                    st.success(
                        f"✅ **{result['filename']}** — "
                        f"{result['chunks_stored']} chunks stored"
                    )

    # Show uploaded documents table
    if st.session_state.uploaded_docs_info:
        st.markdown("**Uploaded Documents:**")

        for i, doc_info in enumerate(st.session_state.uploaded_docs_info):
            col1, col2, col3 = st.columns([3, 1, 1])
            with col1:
                st.markdown(f"📄 **{doc_info['filename']}**")
            with col2:
                st.markdown(f"📦 {doc_info['chunks_stored']} chunks")
            with col3:
                if st.button("🗑️", key=f"delete_doc_{i}", help="Remove this document"):
                    st.session_state.uploaded_docs_info.pop(i)
                    st.rerun()

        st.markdown(
            f"<p style='color: #64748b; font-size: 0.8rem;'>"
            f"Preview: {st.session_state.uploaded_docs_info[0].get('preview', '')[:100]}..."
            f"</p>",
            unsafe_allow_html=True,
        )

    # ── Budget Configuration Section ─────────────────────────────────────
    st.markdown("---")
    with st.expander("⚙️ Budget Configuration", expanded=False):
        st.markdown(
            "<p style='color: #94a3b8; font-size: 0.85rem;'>"
            "Adjust token budgets and model selection per phase."
            "</p>",
            unsafe_allow_html=True,
        )

        budget_col1, budget_col2 = st.columns(2)

        with budget_col1:
            st.markdown("**Token Budgets**")

            budget_ba = st.slider(
                "🔍 BA (Business Analyst)",
                min_value=1000,
                max_value=20000,
                value=config.BUDGET_BA,
                step=500,
                key="budget_ba",
            )

            budget_sa = st.slider(
                "🏗️ SA (System Architect)",
                min_value=2000,
                max_value=30000,
                value=config.BUDGET_SA,
                step=500,
                key="budget_sa",
            )

            budget_dev_plan = st.slider(
                "📝 Dev Planning",
                min_value=500,
                max_value=5000,
                value=config.BUDGET_DEV_PLAN,
                step=250,
                key="budget_dev_plan",
            )

            budget_dev_code = st.slider(
                "💻 Dev Coding",
                min_value=10000,
                max_value=100000,
                value=config.BUDGET_DEV_CODE,
                step=5000,
                key="budget_dev_code",
            )

            budget_qa = st.slider(
                "🧪 QA (Testing)",
                min_value=2000,
                max_value=30000,
                value=config.BUDGET_QA,
                step=500,
                key="budget_qa",
            )

            budget_devops = st.slider(
                "🚀 DevOps",
                min_value=1000,
                max_value=15000,
                value=config.BUDGET_DEVOPS,
                step=500,
                key="budget_devops",
            )

        with budget_col2:
            st.markdown("**Model Selection**")

            model_options = [
                "claude-haiku-4-5-20251001",
                "claude-opus-4-6",
                "claude-sonnet-4-20250514",
            ]

            model_cheap = st.selectbox(
                "Cheap Model (BA, SA, QA, DevOps)",
                model_options,
                index=0,
                key="model_cheap",
            )

            model_full = st.selectbox(
                "Full Model (Dev Code Generation)",
                model_options,
                index=1,
                key="model_full",
            )

    # ── Launch Button ────────────────────────────────────────────────────
    st.markdown("---")

    launch_col1, launch_col2, launch_col3 = st.columns([1, 2, 1])

    with launch_col2:
        launch_disabled = not project_name or not requirement

        if st.button(
            "🚀 Start Pipeline",
            type="primary",
            use_container_width=True,
            disabled=launch_disabled,
            key="launch_pipeline",
        ):
            # Validate inputs
            if not project_name.strip():
                st.error("Please enter a project name.")
                return
            if not requirement.strip():
                st.error("Please enter a requirement.")
                return
            if len(requirement.strip()) < 20:
                st.warning("Consider providing a more detailed requirement for better results.")

            # Generate project ID
            project_id = st.session_state.get("temp_project_id", uuid.uuid4().hex[:12])

            # Update config with custom budgets
            config.BUDGET_BA = st.session_state.get("budget_ba", config.BUDGET_BA)
            config.BUDGET_SA = st.session_state.get("budget_sa", config.BUDGET_SA)
            config.BUDGET_DEV_PLAN = st.session_state.get("budget_dev_plan", config.BUDGET_DEV_PLAN)
            config.BUDGET_DEV_CODE = st.session_state.get("budget_dev_code", config.BUDGET_DEV_CODE)
            config.BUDGET_QA = st.session_state.get("budget_qa", config.BUDGET_QA)
            config.BUDGET_DEVOPS = st.session_state.get("budget_devops", config.BUDGET_DEVOPS)
            config.MODEL_CHEAP = st.session_state.get("model_cheap", config.MODEL_CHEAP)
            config.MODEL_FULL = st.session_state.get("model_full", config.MODEL_FULL)

            # Create initial state
            initial_state = create_initial_state(
                project_id=project_id,
                project_name=project_name.strip(),
                requirement=requirement.strip(),
            )

            # Add uploaded doc IDs
            initial_state["uploaded_doc_ids"] = [
                d.get("filename", "")
                for d in st.session_state.get("uploaded_docs_info", [])
            ]

            # Store in session state
            st.session_state.pod_state = initial_state
            st.session_state.config = config
            st.session_state.pipeline_running = True

            # Clear temp data
            if "temp_project_id" in st.session_state:
                del st.session_state.temp_project_id

            st.success(
                f"✅ Project **{project_name}** initialized! "
                f"Navigate to **Live Pipeline** to watch it build."
            )
            st.balloons()

        if launch_disabled:
            st.caption("Fill in project name and requirement to enable launch.")


# Run the page
main()
