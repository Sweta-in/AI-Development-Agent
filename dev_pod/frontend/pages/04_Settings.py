"""Page 04: Settings — API keys, model selection, budget config, and maintenance.

Provides configuration management for API keys, default models,
storage paths, and project cleanup utilities.
"""
from __future__ import annotations

import os
import sys

import streamlit as st

# Ensure project root is on path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from config import Config, get_config
from memory.rag import PodMemory


def _get_config() -> Config:
    """Get config from session state or environment."""
    if "config" not in st.session_state:
        st.session_state.config = get_config()
    return st.session_state.config


def main() -> None:
    """Render the Settings page."""
    st.markdown(
        """
        <h1 style="
            background: linear-gradient(135deg, #6366f1, #8b5cf6);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            font-size: 2.2rem;
            margin-bottom: 0.3rem;
        ">⚙️ Settings</h1>
        <p style="color: #94a3b8; font-size: 1rem; margin-bottom: 1.5rem;">
            Configure API keys, models, and system preferences.
        </p>
        """,
        unsafe_allow_html=True,
    )

    config = _get_config()

    # ── API Keys Section ─────────────────────────────────────────────────
    st.markdown("### 🔑 API Keys")

    col1, col2 = st.columns(2)

    with col1:
        anthropic_key = st.text_input(
            "Anthropic API Key",
            value=config.ANTHROPIC_API_KEY if config.ANTHROPIC_API_KEY else "",
            type="password",
            placeholder="sk-ant-...",
            help="Required for all LLM operations.",
            key="settings_anthropic_key",
        )

    with col2:
        openai_key = st.text_input(
            "OpenAI API Key (Optional)",
            value=config.OPENAI_API_KEY if config.OPENAI_API_KEY else "",
            type="password",
            placeholder="sk-...",
            help="Optional. Used for text-embedding-3-small embeddings. Falls back to local model if not set.",
            key="settings_openai_key",
        )

    # ── Model Selection ──────────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### 🤖 Default Models")

    model_options = [
        "claude-haiku-4-5-20251001",
        "claude-opus-4-6",
        "claude-sonnet-4-20250514",
    ]

    model_col1, model_col2 = st.columns(2)

    with model_col1:
        cheap_model = st.selectbox(
            "Cheap Model (BA, SA, QA, DevOps, Summaries)",
            model_options,
            index=model_options.index(config.MODEL_CHEAP) if config.MODEL_CHEAP in model_options else 0,
            help="Used for planning, analysis, and test generation. Lower cost.",
            key="settings_cheap_model",
        )

    with model_col2:
        full_model = st.selectbox(
            "Full Model (Code Generation)",
            model_options,
            index=model_options.index(config.MODEL_FULL) if config.MODEL_FULL in model_options else 1,
            help="Used for code generation (Dev Pass 2). Higher quality, higher cost.",
            key="settings_full_model",
        )

    embed_model = st.text_input(
        "Embedding Model",
        value=config.EMBED_MODEL,
        help="OpenAI embedding model name. Only used if OpenAI API key is set.",
        key="settings_embed_model",
    )

    # ── Storage Configuration ────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### 📁 Storage Configuration")

    storage_col1, storage_col2 = st.columns(2)

    with storage_col1:
        chroma_dir = st.text_input(
            "ChromaDB Persist Directory",
            value=config.CHROMA_PERSIST_DIR,
            help="Directory where ChromaDB stores vector data.",
            key="settings_chroma_dir",
        )

    with storage_col2:
        output_dir = st.text_input(
            "Output Directory",
            value=config.OUTPUT_DIR,
            help="Directory where generated projects are saved.",
            key="settings_output_dir",
        )

    # ── Default Token Budgets ────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### 💰 Default Token Budgets")

    budget_col1, budget_col2, budget_col3 = st.columns(3)

    with budget_col1:
        budget_ba = st.number_input(
            "🔍 BA Budget",
            min_value=500,
            max_value=50000,
            value=config.BUDGET_BA,
            step=500,
            key="settings_budget_ba",
        )
        budget_sa = st.number_input(
            "🏗️ SA Budget",
            min_value=500,
            max_value=50000,
            value=config.BUDGET_SA,
            step=500,
            key="settings_budget_sa",
        )

    with budget_col2:
        budget_dev_plan = st.number_input(
            "📝 Dev Plan Budget",
            min_value=500,
            max_value=10000,
            value=config.BUDGET_DEV_PLAN,
            step=250,
            key="settings_budget_dev_plan",
        )
        budget_dev_code = st.number_input(
            "💻 Dev Code Budget",
            min_value=5000,
            max_value=200000,
            value=config.BUDGET_DEV_CODE,
            step=5000,
            key="settings_budget_dev_code",
        )

    with budget_col3:
        budget_qa = st.number_input(
            "🧪 QA Budget",
            min_value=500,
            max_value=50000,
            value=config.BUDGET_QA,
            step=500,
            key="settings_budget_qa",
        )
        budget_devops = st.number_input(
            "🚀 DevOps Budget",
            min_value=500,
            max_value=30000,
            value=config.BUDGET_DEVOPS,
            step=500,
            key="settings_budget_devops",
        )

    # ── Save Settings ────────────────────────────────────────────────────
    st.markdown("---")

    save_col1, save_col2, save_col3 = st.columns([1, 1, 1])

    with save_col1:
        if st.button("💾 Save Settings", type="primary", key="save_settings"):
            # Update config in session state
            config.ANTHROPIC_API_KEY = anthropic_key
            config.OPENAI_API_KEY = openai_key
            config.MODEL_CHEAP = cheap_model
            config.MODEL_FULL = full_model
            config.EMBED_MODEL = embed_model
            config.CHROMA_PERSIST_DIR = chroma_dir
            config.OUTPUT_DIR = output_dir
            config.BUDGET_BA = budget_ba
            config.BUDGET_SA = budget_sa
            config.BUDGET_DEV_PLAN = budget_dev_plan
            config.BUDGET_DEV_CODE = budget_dev_code
            config.BUDGET_QA = budget_qa
            config.BUDGET_DEVOPS = budget_devops

            st.session_state.config = config
            st.success("✅ Settings saved to session!")

    with save_col2:
        # Export settings as .env
        env_content = _generate_env_file(
            anthropic_key=anthropic_key,
            openai_key=openai_key,
            cheap_model=cheap_model,
            full_model=full_model,
            embed_model=embed_model,
            chroma_dir=chroma_dir,
            output_dir=output_dir,
            budget_ba=budget_ba,
            budget_sa=budget_sa,
            budget_dev_plan=budget_dev_plan,
            budget_dev_code=budget_dev_code,
            budget_qa=budget_qa,
            budget_devops=budget_devops,
        )

        st.download_button(
            "📤 Export as .env",
            data=env_content,
            file_name=".env",
            mime="text/plain",
            key="export_env",
        )

    # ── Danger Zone ──────────────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### ⚠️ Danger Zone")

    with st.expander("🗑️ Clear All Projects", expanded=False):
        st.warning(
            "This will permanently delete all project data from ChromaDB. "
            "Generated files on disk will NOT be deleted."
        )

        confirm_text = st.text_input(
            'Type "DELETE ALL" to confirm',
            key="confirm_delete_all",
        )

        if st.button(
            "🗑️ Clear All Projects",
            type="secondary",
            key="clear_all_projects",
            disabled=confirm_text != "DELETE ALL",
        ):
            try:
                projects = PodMemory.list_projects(config)
                deleted = 0
                for pid in projects:
                    try:
                        mem = PodMemory(pid, config)
                        mem.delete_project()
                        deleted += 1
                    except Exception:
                        pass

                # Clear session state
                for key in ["pod_state", "pipeline_running", "uploaded_docs_info"]:
                    st.session_state.pop(key, None)

                st.success(f"✅ Cleared {deleted} project(s) from ChromaDB.")
                st.rerun()

            except Exception as exc:
                st.error(f"Failed to clear projects: {exc}")

    # ── System Info ──────────────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### ℹ️ System Information")

    info_col1, info_col2 = st.columns(2)

    with info_col1:
        st.markdown(f"**Python:** {sys.version.split()[0]}")
        st.markdown(f"**ChromaDB Path:** `{os.path.abspath(config.CHROMA_PERSIST_DIR)}`")
        st.markdown(f"**Output Path:** `{os.path.abspath(config.OUTPUT_DIR)}`")

    with info_col2:
        try:
            projects = PodMemory.list_projects(config)
            st.markdown(f"**Projects in DB:** {len(projects)}")
            if projects:
                for pid in projects[:5]:
                    st.markdown(f"  - `{pid}`")
                if len(projects) > 5:
                    st.caption(f"  ... and {len(projects) - 5} more")
        except Exception:
            st.markdown("**Projects in DB:** Unable to query")


def _generate_env_file(
    anthropic_key: str,
    openai_key: str,
    cheap_model: str,
    full_model: str,
    embed_model: str,
    chroma_dir: str,
    output_dir: str,
    budget_ba: int,
    budget_sa: int,
    budget_dev_plan: int,
    budget_dev_code: int,
    budget_qa: int,
    budget_devops: int,
) -> str:
    """Generate .env file content from current settings."""
    return (
        f"ANTHROPIC_API_KEY={anthropic_key}\n"
        f"OPENAI_API_KEY={openai_key}\n"
        f"CHROMA_PERSIST_DIR={chroma_dir}\n"
        f"OUTPUT_DIR={output_dir}\n"
        f"LOG_LEVEL=INFO\n"
        f"\n"
        f"# Token budgets per phase\n"
        f"BUDGET_BA={budget_ba}\n"
        f"BUDGET_SA={budget_sa}\n"
        f"BUDGET_DEV_PLAN={budget_dev_plan}\n"
        f"BUDGET_DEV_CODE={budget_dev_code}\n"
        f"BUDGET_QA={budget_qa}\n"
        f"BUDGET_DEVOPS={budget_devops}\n"
        f"\n"
        f"# Models\n"
        f"MODEL_CHEAP={cheap_model}\n"
        f"MODEL_FULL={full_model}\n"
        f"EMBED_MODEL={embed_model}\n"
    )


# Run the page
main()
