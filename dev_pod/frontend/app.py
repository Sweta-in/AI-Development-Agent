"""Main Streamlit application entry point for the Virtual Dev Pod.

Configures the page, sidebar navigation, and home/welcome screen.
Pages are loaded automatically from the frontend/pages/ directory.
"""
from __future__ import annotations

import logging
import os
import sys

import streamlit as st

# Ensure project root is on path for all imports
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from config import Config, get_config
from memory.rag import PodMemory
from frontend.components.phase_card import render_sidebar_status

# ── Configure logging ────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("dev_pod")

# ── Page Configuration ───────────────────────────────────────────────────
st.set_page_config(
    page_title="Virtual Dev Pod",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ───────────────────────────────────────────────────────────
st.markdown(
    """
    <style>
        /* Global dark theme enhancements */
        .stApp {
            background: linear-gradient(180deg, #0f172a 0%, #1e293b 50%, #0f172a 100%);
        }

        /* Sidebar styling */
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #1e293b 0%, #0f172a 100%);
            border-right: 1px solid #334155;
        }

        /* Header styling */
        h1, h2, h3 {
            font-family: 'Inter', 'Segoe UI', sans-serif;
        }

        /* Tab styling */
        .stTabs [data-baseweb="tab-list"] {
            gap: 8px;
        }

        .stTabs [data-baseweb="tab"] {
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 8px;
            padding: 8px 16px;
            color: #94a3b8;
        }

        .stTabs [aria-selected="true"] {
            background: linear-gradient(135deg, #6366f1, #8b5cf6) !important;
            color: white !important;
            border: none !important;
        }

        /* Button enhancements */
        .stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #6366f1, #8b5cf6);
            border: none;
            border-radius: 10px;
            font-weight: 600;
            padding: 10px 24px;
            transition: all 0.3s ease;
        }

        .stButton > button[kind="primary"]:hover {
            background: linear-gradient(135deg, #4f46e5, #7c3aed);
            transform: translateY(-1px);
            box-shadow: 0 4px 12px rgba(99, 102, 241, 0.4);
        }

        /* Metric cards */
        [data-testid="stMetricValue"] {
            font-size: 1.8rem;
            font-weight: 700;
            background: linear-gradient(135deg, #e2e8f0, #cbd5e1);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        /* Expander styling */
        .streamlit-expanderHeader {
            background: #1e293b;
            border-radius: 8px;
        }

        /* Code block styling */
        .stCodeBlock {
            border-radius: 10px;
            border: 1px solid #334155;
        }

        /* Dataframe styling */
        .stDataFrame {
            border-radius: 8px;
            overflow: hidden;
        }

        /* Progress bar */
        .stProgress > div > div {
            background: linear-gradient(90deg, #6366f1, #8b5cf6, #a78bfa);
            border-radius: 6px;
        }

        /* Download button */
        .stDownloadButton > button {
            background: #1e293b;
            border: 1px solid #475569;
            border-radius: 8px;
            color: #e2e8f0;
        }

        .stDownloadButton > button:hover {
            background: #334155;
            border-color: #6366f1;
        }

        /* File uploader */
        [data-testid="stFileUploader"] {
            border: 2px dashed #475569;
            border-radius: 12px;
            padding: 20px;
        }

        /* Toast notifications */
        .stToast {
            border-radius: 10px;
        }

        /* Hide default Streamlit branding */
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
    </style>
    """,
    unsafe_allow_html=True,
)


# ── Sidebar ──────────────────────────────────────────────────────────────
def _render_sidebar() -> None:
    """Render the sidebar with project info and phase status."""
    with st.sidebar:
        # Logo and title
        st.markdown(
            """
            <div style="text-align: center; margin-bottom: 24px;">
                <span style="font-size: 3rem;">🤖</span>
                <h2 style="
                    background: linear-gradient(135deg, #6366f1, #8b5cf6, #a78bfa);
                    -webkit-background-clip: text;
                    -webkit-text-fill-color: transparent;
                    margin: 8px 0 4px 0;
                    font-size: 1.5rem;
                ">Virtual Dev Pod</h2>
                <p style="color: #64748b; font-size: 0.8rem; margin: 0;">
                    AI-Powered Development System
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("---")

        # Active project selector
        config = _get_config()
        try:
            projects = PodMemory.list_projects(config)
        except Exception:
            projects = []

        if projects:
            st.markdown("**📂 Projects**")
            selected_project = st.selectbox(
                "Select Project",
                ["(current)"] + projects,
                key="sidebar_project_select",
                label_visibility="collapsed",
            )

        # Phase status indicators
        if "pod_state" in st.session_state:
            state = st.session_state.pod_state
            st.markdown("---")
            st.markdown("**📊 Pipeline Status**")
            render_sidebar_status(state.get("phase_status", {}))

            # Current phase
            current_phase = state.get("phase", "init")
            phase_display = {
                "init": "🔄 Initialized",
                "ba": "🔍 Business Analysis",
                "sa": "🏗️ Architecture Design",
                "dev": "💻 Code Generation",
                "qa": "🧪 Testing",
                "devops": "🚀 Deployment Config",
                "complete": "✅ Complete",
                "failed": "❌ Failed",
            }
            st.markdown(
                f"**Current:** {phase_display.get(current_phase, current_phase)}"
            )

            # Token usage summary
            token_usage = state.get("token_usage", {})
            if token_usage:
                st.markdown("---")
                st.markdown("**💰 Token Usage**")
                total_tokens = sum(token_usage.values())
                st.markdown(f"Total: **{total_tokens:,}** tokens")

                # Mini bar chart
                budgets = config.PHASE_BUDGETS
                for phase_key, used in token_usage.items():
                    budget = budgets.get(phase_key, 1)
                    pct = min(100, (used / budget * 100)) if budget > 0 else 0
                    bar_color = (
                        "#10b981" if pct < 80
                        else "#f59e0b" if pct < 95
                        else "#ef4444"
                    )
                    st.markdown(
                        f"<div style='margin: 4px 0;'>"
                        f"<span style='color: #94a3b8; font-size: 0.75rem;'>"
                        f"{phase_key}: {used:,}</span>"
                        f"<div style='background: #374151; border-radius: 4px; "
                        f"height: 4px; margin-top: 2px;'>"
                        f"<div style='background: {bar_color}; width: {pct:.0f}%; "
                        f"height: 100%; border-radius: 4px;'></div></div></div>",
                        unsafe_allow_html=True,
                    )

                # Cost estimate
                try:
                    from llm.router import LLMRouter
                    temp_router = LLMRouter(config)
                    temp_router.usage = dict(token_usage)
                    cost = temp_router.total_cost_estimate()
                    st.markdown(f"**Est. Cost:** ${cost:.4f}")
                except Exception:
                    pass

        st.markdown("---")
        st.markdown(
            "<p style='color: #475569; font-size: 0.7rem; text-align: center;'>"
            "Built with ❤️ using LangGraph + Claude</p>",
            unsafe_allow_html=True,
        )


def _get_config() -> Config:
    """Get config from session state or environment."""
    if "config" not in st.session_state:
        st.session_state.config = get_config()
    return st.session_state.config


# ── Render Sidebar ───────────────────────────────────────────────────────
_render_sidebar()

# ── Home Page Content ────────────────────────────────────────────────────
st.markdown(
    """
    <div style="text-align: center; padding: 40px 20px;">
        <span style="font-size: 5rem;">🤖</span>
        <h1 style="
            background: linear-gradient(135deg, #6366f1, #8b5cf6, #a78bfa, #c4b5fd);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            font-size: 3rem;
            margin: 16px 0 8px 0;
            font-weight: 800;
        ">Virtual Dev Pod</h1>
        <p style="
            color: #94a3b8;
            font-size: 1.2rem;
            max-width: 600px;
            margin: 0 auto 32px auto;
            line-height: 1.6;
        ">
            An autonomous AI-powered development system that builds complete
            software projects from plain-English requirements.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

# Quick-start guide
st.markdown("## 🚀 Quick Start Guide")

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown(
        """
        <div style="
            background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
            border: 1px solid #334155;
            border-radius: 16px;
            padding: 24px;
            text-align: center;
            min-height: 200px;
        ">
            <span style="font-size: 2.5rem;">📝</span>
            <h3 style="color: #e2e8f0; margin: 12px 0 8px;">1. Define</h3>
            <p style="color: #94a3b8; font-size: 0.9rem;">
                Write your requirements in plain English.
                Upload any context documents (specs, wireframes, APIs).
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

with col2:
    st.markdown(
        """
        <div style="
            background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
            border: 1px solid #334155;
            border-radius: 16px;
            padding: 24px;
            text-align: center;
            min-height: 200px;
        ">
            <span style="font-size: 2.5rem;">⚡</span>
            <h3 style="color: #e2e8f0; margin: 12px 0 8px;">2. Build</h3>
            <p style="color: #94a3b8; font-size: 0.9rem;">
                Watch 5 AI agents collaborate: BA → Architect →
                Developer → QA → DevOps. All in real time.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

with col3:
    st.markdown(
        """
        <div style="
            background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
            border: 1px solid #334155;
            border-radius: 16px;
            padding: 24px;
            text-align: center;
            min-height: 200px;
        ">
            <span style="font-size: 2.5rem;">📦</span>
            <h3 style="color: #e2e8f0; margin: 12px 0 8px;">3. Ship</h3>
            <p style="color: #94a3b8; font-size: 0.9rem;">
                Get production-ready code, tests, Dockerfile,
                CI/CD pipeline, and deployment runbook.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown("")
st.markdown("---")

# Pipeline overview
st.markdown("## 🔄 Pipeline Overview")

st.markdown(
    """
    <div style="
        background: #1e293b;
        border: 1px solid #334155;
        border-radius: 16px;
        padding: 24px;
        margin: 16px 0;
    ">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
            <div style="text-align: center; flex: 1; min-width: 120px;">
                <span style="font-size: 2rem;">🔍</span>
                <div style="color: #e2e8f0; font-weight: 600; margin-top: 4px;">Business Analyst</div>
                <div style="color: #64748b; font-size: 0.75rem;">User Stories</div>
            </div>
            <div style="color: #475569; font-size: 1.5rem;">→</div>
            <div style="text-align: center; flex: 1; min-width: 120px;">
                <span style="font-size: 2rem;">🏗️</span>
                <div style="color: #e2e8f0; font-weight: 600; margin-top: 4px;">Architect</div>
                <div style="color: #64748b; font-size: 0.75rem;">Design + File Plan</div>
            </div>
            <div style="color: #475569; font-size: 1.5rem;">→</div>
            <div style="text-align: center; flex: 1; min-width: 120px;">
                <span style="font-size: 2rem;">💻</span>
                <div style="color: #e2e8f0; font-weight: 600; margin-top: 4px;">Developer</div>
                <div style="color: #64748b; font-size: 0.75rem;">Code Generation</div>
            </div>
            <div style="color: #475569; font-size: 1.5rem;">→</div>
            <div style="text-align: center; flex: 1; min-width: 120px;">
                <span style="font-size: 2rem;">🧪</span>
                <div style="color: #e2e8f0; font-weight: 600; margin-top: 4px;">QA Engineer</div>
                <div style="color: #64748b; font-size: 0.75rem;">Test Suites</div>
            </div>
            <div style="color: #475569; font-size: 1.5rem;">→</div>
            <div style="text-align: center; flex: 1; min-width: 120px;">
                <span style="font-size: 2rem;">🚀</span>
                <div style="color: #e2e8f0; font-weight: 600; margin-top: 4px;">DevOps</div>
                <div style="color: #64748b; font-size: 0.75rem;">Docker + CI/CD</div>
            </div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Features grid
st.markdown("## ✨ Features")

feat_col1, feat_col2 = st.columns(2)

with feat_col1:
    st.markdown(
        """
        - 🧠 **RAG Memory** — Every agent builds on prior phases via ChromaDB
        - 📊 **Token Budgets** — Per-phase cost control with real-time tracking
        - 🔄 **Two-Pass Dev** — Plan first, then code with dependency ordering
        - 🧪 **Auto-Testing** — Generated pytest suites with coverage tracking
        """
    )

with feat_col2:
    st.markdown(
        """
        - 📎 **Doc Upload** — Feed requirements docs, specs, and wireframes
        - 🔀 **Git Tracking** — Every phase auto-committed with conventional commits
        - ⏸️ **Pause & Review** — Inspect output between phases
        - 📦 **One-Click Export** — Download complete project as ZIP
        """
    )

st.markdown("")
st.markdown(
    "<p style='text-align: center; color: #475569; margin-top: 40px;'>"
    "Ready to build? Navigate to <b>New Project</b> in the sidebar. →"
    "</p>",
    unsafe_allow_html=True,
)
