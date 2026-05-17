"""Reusable phase status card component for the Streamlit frontend.

Renders a compact card showing phase name, status badge, token usage
progress bar, and elapsed time.
"""
from __future__ import annotations

import streamlit as st


# Phase icons mapping
PHASE_ICONS: dict[str, str] = {
    "ba": "🔍",
    "sa": "🏗️",
    "dev": "💻",
    "qa": "🧪",
    "devops": "🚀",
}

# Phase display names
PHASE_NAMES: dict[str, str] = {
    "ba": "Business Analyst",
    "sa": "System Architect",
    "dev": "Developer",
    "qa": "QA Engineer",
    "devops": "DevOps",
}

# Status colors
STATUS_COLORS: dict[str, str] = {
    "pending": "#6b7280",   # gray
    "running": "#f59e0b",   # amber/yellow
    "done": "#10b981",      # green
    "failed": "#ef4444",    # red
}

STATUS_LABELS: dict[str, str] = {
    "pending": "⏳ Pending",
    "running": "🔄 Running",
    "done": "✅ Done",
    "failed": "❌ Failed",
}


def render_phase_card(
    phase_name: str,
    status: str,
    token_used: int,
    token_budget: int,
) -> None:
    """Render a compact phase status card.

    Displays:
    - Phase icon and name
    - Status badge (color-coded)
    - Mini progress bar: token_used / token_budget
    - Usage percentage

    Args:
        phase_name: Phase key (e.g. "ba", "sa", "dev").
        status: Phase status ("pending", "running", "done", "failed").
        token_used: Tokens consumed so far.
        token_budget: Total token budget for this phase.
    """
    icon = PHASE_ICONS.get(phase_name, "⚙️")
    display_name = PHASE_NAMES.get(phase_name, phase_name.upper())
    color = STATUS_COLORS.get(status, "#6b7280")
    status_label = STATUS_LABELS.get(status, status)

    # Calculate usage percentage
    usage_pct = min(100, (token_used / token_budget * 100)) if token_budget > 0 else 0

    # Progress bar color
    bar_color = "#10b981" if usage_pct < 80 else "#f59e0b" if usage_pct < 95 else "#ef4444"

    # Render the card using HTML/CSS for rich styling
    card_html = f"""
    <div style="
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        border: 1px solid {color}40;
        border-radius: 12px;
        padding: 14px 16px;
        margin-bottom: 8px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.2);
        transition: all 0.3s ease;
    ">
        <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;">
            <span style="font-size: 1.1rem; font-weight: 600; color: #e2e8f0;">
                {icon} {display_name}
            </span>
            <span style="
                background: {color}25;
                color: {color};
                padding: 3px 10px;
                border-radius: 20px;
                font-size: 0.75rem;
                font-weight: 600;
                border: 1px solid {color}40;
            ">
                {status_label}
            </span>
        </div>
        <div style="
            background: #374151;
            border-radius: 6px;
            height: 6px;
            overflow: hidden;
            margin-bottom: 6px;
        ">
            <div style="
                background: {bar_color};
                width: {usage_pct:.1f}%;
                height: 100%;
                border-radius: 6px;
                transition: width 0.5s ease;
            "></div>
        </div>
        <div style="display: flex; justify-content: space-between; font-size: 0.72rem; color: #94a3b8;">
            <span>{token_used:,} / {token_budget:,} tokens</span>
            <span>{usage_pct:.0f}%</span>
        </div>
    </div>
    """

    st.markdown(card_html, unsafe_allow_html=True)


def render_phase_header(phase_statuses: dict[str, str], token_usage: dict[str, int], budgets: dict[str, int]) -> None:
    """Render a horizontal row of phase cards as a pipeline header.

    Args:
        phase_statuses: Dict of phase -> status.
        token_usage: Dict of phase -> tokens used.
        budgets: Dict of phase -> token budget.
    """
    phases = ["ba", "sa", "dev", "qa", "devops"]
    cols = st.columns(len(phases))

    for col, phase in zip(cols, phases):
        with col:
            status = phase_statuses.get(phase, "pending")
            used = token_usage.get(phase, 0)
            # For dev phase, combine dev_plan + dev_code usage
            if phase == "dev":
                used = token_usage.get("dev_plan", 0) + token_usage.get("dev_code", 0)
            budget = budgets.get(phase, 0)
            # For dev phase, combine budgets
            if phase == "dev":
                budget = budgets.get("dev_plan", 0) + budgets.get("dev_code", 0)
            render_phase_card(phase, status, used, budget)


def render_sidebar_status(phase_statuses: dict[str, str]) -> None:
    """Render compact phase status indicators in the sidebar.

    Uses colored circles: ● green=done, ● yellow=running, ● gray=pending, ● red=failed.

    Args:
        phase_statuses: Dict of phase -> status string.
    """
    phases = ["ba", "sa", "dev", "qa", "devops"]

    status_dots = {
        "pending": "⚪",
        "running": "🟡",
        "done": "🟢",
        "failed": "🔴",
    }

    for phase in phases:
        status = phase_statuses.get(phase, "pending")
        dot = status_dots.get(status, "⚪")
        display_name = PHASE_NAMES.get(phase, phase.upper())
        st.sidebar.markdown(
            f"{dot} **{display_name}**",
        )
