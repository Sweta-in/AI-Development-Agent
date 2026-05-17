"""Page 03: Artifacts — Browse stories, architecture, code, tests, and deployment.

Tabbed interface with one tab per phase, providing rich displays of all
generated artifacts with export and download capabilities.
"""
from __future__ import annotations

import csv
import io
import json
import os
import sys

import streamlit as st

# Ensure project root is on path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from frontend.components.code_viewer import render_code, render_file_tree


def main() -> None:
    """Render the Artifacts page."""
    st.markdown(
        """
        <h1 style="
            background: linear-gradient(135deg, #f59e0b, #ef4444, #ec4899);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            font-size: 2.2rem;
            margin-bottom: 0.3rem;
        ">📦 Artifacts</h1>
        <p style="color: #94a3b8; font-size: 1rem; margin-bottom: 1.5rem;">
            Browse all generated artifacts from the development pipeline.
        </p>
        """,
        unsafe_allow_html=True,
    )

    # Check for active project
    if "pod_state" not in st.session_state:
        st.info("👈 No project data available. Run a pipeline first from **New Project**.")
        return

    state = st.session_state.pod_state

    # ── Tabbed Interface ─────────────────────────────────────────────────
    tab_stories, tab_arch, tab_code, tab_tests, tab_devops = st.tabs([
        "🔍 User Stories",
        "🏗️ Architecture",
        "💻 Code",
        "🧪 Tests",
        "🚀 DevOps",
    ])

    # ── Tab: User Stories ────────────────────────────────────────────────
    with tab_stories:
        _render_stories_tab(state)

    # ── Tab: Architecture ────────────────────────────────────────────────
    with tab_arch:
        _render_architecture_tab(state)

    # ── Tab: Code ────────────────────────────────────────────────────────
    with tab_code:
        _render_code_tab(state)

    # ── Tab: Tests ───────────────────────────────────────────────────────
    with tab_tests:
        _render_tests_tab(state)

    # ── Tab: DevOps ──────────────────────────────────────────────────────
    with tab_devops:
        _render_devops_tab(state)


def _render_stories_tab(state: dict) -> None:
    """Render the User Stories tab."""
    stories = state.get("user_stories", [])

    if not stories:
        st.info("No user stories generated yet.")
        return

    # Summary metrics
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Stories", len(stories))
    col2.metric(
        "Must Have",
        sum(1 for s in stories if s.get("priority") == "must"),
    )
    col3.metric(
        "Total Points",
        sum(s.get("story_points", 0) for s in stories),
    )
    col4.metric(
        "Avg Points",
        f"{sum(s.get('story_points', 0) for s in stories) / len(stories):.1f}",
    )

    st.markdown("---")

    # Export to CSV button
    csv_buffer = io.StringIO()
    writer = csv.DictWriter(
        csv_buffer,
        fieldnames=[
            "id", "title", "as_a", "i_want", "so_that",
            "acceptance_criteria", "priority", "story_points",
        ],
    )
    writer.writeheader()
    for story in stories:
        row = dict(story)
        row["acceptance_criteria"] = "; ".join(row.get("acceptance_criteria", []))
        writer.writerow(row)

    st.download_button(
        "📥 Export to CSV",
        data=csv_buffer.getvalue(),
        file_name="user_stories.csv",
        mime="text/csv",
        key="export_stories_csv",
    )

    # Story cards
    for story in stories:
        priority = story.get("priority", "should")
        priority_colors = {"must": "#ef4444", "should": "#f59e0b", "could": "#10b981"}
        priority_color = priority_colors.get(priority, "#6b7280")

        with st.expander(
            f"**{story.get('id', '?')}** — {story.get('title', 'Untitled')} "
            f"({story.get('story_points', '?')} pts)",
            expanded=False,
        ):
            # Priority badge
            st.markdown(
                f"<span style='"
                f"background: {priority_color}25; "
                f"color: {priority_color}; "
                f"padding: 3px 12px; "
                f"border-radius: 12px; "
                f"font-size: 0.8rem; "
                f"font-weight: 600; "
                f"border: 1px solid {priority_color}40;'>"
                f"{priority.upper()}</span>"
                f"&nbsp;&nbsp;"
                f"<span style='color: #94a3b8; font-size: 0.85rem;'>"
                f"Story Points: {story.get('story_points', '?')}</span>",
                unsafe_allow_html=True,
            )

            st.markdown("")

            st.markdown(f"**As a** {story.get('as_a', '?')},")
            st.markdown(f"**I want** {story.get('i_want', '?')},")
            st.markdown(f"**So that** {story.get('so_that', '?')}")

            st.markdown("")
            st.markdown("**Acceptance Criteria:**")
            for criterion in story.get("acceptance_criteria", []):
                st.markdown(f"- ☐ {criterion}")


def _render_architecture_tab(state: dict) -> None:
    """Render the Architecture tab."""
    arch = state.get("architecture", {})

    if not arch:
        st.info("No architecture generated yet.")
        return

    # Overview
    if arch.get("overview"):
        st.markdown("### Overview")
        st.markdown(arch["overview"])

    st.markdown("---")

    # Tech Stack as badges
    tech_stack = arch.get("tech_stack", {})
    if tech_stack:
        st.markdown("### 🛠️ Technology Stack")
        badge_cols = st.columns(min(len(tech_stack), 4))
        for i, (layer, tech) in enumerate(tech_stack.items()):
            with badge_cols[i % len(badge_cols)]:
                st.markdown(
                    f"<div style='"
                    f"background: linear-gradient(135deg, #1e293b, #334155); "
                    f"border: 1px solid #475569; "
                    f"border-radius: 10px; "
                    f"padding: 12px; "
                    f"text-align: center; "
                    f"margin-bottom: 8px;'>"
                    f"<div style='color: #94a3b8; font-size: 0.75rem; text-transform: uppercase;'>"
                    f"{layer}</div>"
                    f"<div style='color: #e2e8f0; font-weight: 600; font-size: 1rem;'>"
                    f"{tech}</div></div>",
                    unsafe_allow_html=True,
                )

    # API Endpoints table
    endpoints = arch.get("api_endpoints", [])
    if endpoints:
        st.markdown("---")
        st.markdown("### 🌐 API Endpoints")

        endpoint_data: list[dict] = []
        for ep in endpoints:
            endpoint_data.append({
                "Method": ep.get("method", "?"),
                "Path": ep.get("path", "?"),
                "Description": ep.get("description", "?"),
            })
        st.dataframe(
            endpoint_data,
            use_container_width=True,
            hide_index=True,
        )

    # Data Models table
    data_models = arch.get("data_models", [])
    if data_models:
        st.markdown("---")
        st.markdown("### 📊 Data Models")

        for model in data_models:
            with st.expander(f"**{model.get('name', 'Unknown')}**"):
                fields = model.get("fields", [])
                if fields:
                    field_data: list[dict] = []
                    for field in fields:
                        field_data.append({
                            "Field": field.get("name", "?"),
                            "Type": field.get("type", "?"),
                            "Constraints": field.get("constraints", ""),
                        })
                    st.dataframe(field_data, use_container_width=True, hide_index=True)

                rels = model.get("relationships", [])
                if rels:
                    st.markdown(f"**Relationships:** {', '.join(rels)}")

    # Sequence Diagrams
    diagrams = arch.get("sequence_diagrams", [])
    if diagrams:
        st.markdown("---")
        st.markdown("### 📐 Sequence Diagrams")
        for i, diagram in enumerate(diagrams, 1):
            st.markdown(f"**Flow {i}:**")
            st.code(diagram, language="mermaid")

    # File Plan
    file_plan = state.get("file_plan", [])
    if file_plan:
        st.markdown("---")
        st.markdown("### 📁 File Plan")

        plan_data: list[dict] = []
        for fp in file_plan:
            plan_data.append({
                "Path": fp.get("path", "?"),
                "Purpose": fp.get("purpose", "?"),
                "Exports": ", ".join(fp.get("exports", [])),
            })
        st.dataframe(plan_data, use_container_width=True, hide_index=True)


def _render_code_tab(state: dict) -> None:
    """Render the Code tab."""
    code = state.get("code", {})

    if not code:
        st.info("No code generated yet.")
        return

    # Metrics
    total_files = len(code)
    total_lines = sum(c.count("\n") + 1 for c in code.values())
    total_chars = sum(len(c) for c in code.values())

    col1, col2, col3 = st.columns(3)
    col1.metric("Files", total_files)
    col2.metric("Lines of Code", f"{total_lines:,}")
    col3.metric("Total Size", f"{total_chars / 1024:.1f} KB")

    st.markdown("---")

    # File tree selector + code viewer
    selected = render_file_tree(code, key_prefix="code_tree")

    if selected and selected in code:
        st.markdown("---")
        render_code(code[selected], selected)

        # Download individual file
        st.download_button(
            f"⬇️ Download {os.path.basename(selected)}",
            data=code[selected],
            file_name=os.path.basename(selected),
            mime="text/plain",
            key=f"download_code_{hash(selected)}",
        )


def _render_tests_tab(state: dict) -> None:
    """Render the Tests tab."""
    tests = state.get("tests", {})
    test_results = state.get("test_results", {})

    if not tests:
        st.info("No tests generated yet.")
        return

    # Test results summary
    if test_results:
        st.markdown("### 📊 Test Results")

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("✅ Passed", test_results.get("passed", 0))
        col2.metric("❌ Failed", test_results.get("failed", 0))
        col3.metric("⚠️ Errors", test_results.get("errors", 0))

        coverage = test_results.get("coverage_pct", 0)
        coverage_color = (
            "normal" if coverage >= 80
            else "off" if coverage >= 60
            else "inverse"
        )
        col4.metric(
            "📈 Coverage",
            f"{coverage}%",
            delta="Good" if coverage >= 80 else "Needs improvement",
            delta_color=coverage_color,
        )

        # Coverage gauge
        gauge_color = "#10b981" if coverage >= 80 else "#f59e0b" if coverage >= 60 else "#ef4444"
        st.markdown(
            f"""
            <div style="margin: 10px 0 20px 0;">
                <div style="background: #374151; border-radius: 8px; height: 12px; overflow: hidden;">
                    <div style="
                        background: {gauge_color};
                        width: {min(coverage, 100)}%;
                        height: 100%;
                        border-radius: 8px;
                        transition: width 0.5s ease;
                    "></div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Pytest output
        output = test_results.get("output", "")
        if output:
            with st.expander("📝 Full pytest output", expanded=False):
                st.code(output, language="text")

        st.markdown("---")

    # Test file viewer
    st.markdown("### 📄 Test Files")

    selected = render_file_tree(tests, key_prefix="test_tree")

    if selected and selected in tests:
        st.markdown("---")
        render_code(tests[selected], selected)


def _render_devops_tab(state: dict) -> None:
    """Render the DevOps tab."""
    deployment = state.get("deployment", {})

    if not deployment:
        st.info("No deployment configs generated yet.")
        return

    # Dockerfile
    dockerfile = deployment.get("dockerfile", "")
    if dockerfile:
        st.markdown("### 🐳 Dockerfile")
        st.code(dockerfile, language="dockerfile")
        st.download_button(
            "⬇️ Download Dockerfile",
            data=dockerfile,
            file_name="Dockerfile",
            mime="text/plain",
            key="download_dockerfile",
        )

    # docker-compose.yml
    docker_compose = deployment.get("docker_compose", "")
    if docker_compose:
        st.markdown("---")
        st.markdown("### 🐙 docker-compose.yml")
        st.code(docker_compose, language="yaml")
        st.download_button(
            "⬇️ Download docker-compose.yml",
            data=docker_compose,
            file_name="docker-compose.yml",
            mime="text/yaml",
            key="download_docker_compose",
        )

    # CI YAML
    ci_yaml = deployment.get("ci_yaml", "")
    if ci_yaml:
        st.markdown("---")
        st.markdown("### ⚙️ GitHub Actions CI/CD")
        st.code(ci_yaml, language="yaml")
        st.download_button(
            "⬇️ Download ci.yml",
            data=ci_yaml,
            file_name="ci.yml",
            mime="text/yaml",
            key="download_ci_yaml",
        )

    # Environment Variables
    env_vars = deployment.get("env_vars", [])
    if env_vars:
        st.markdown("---")
        st.markdown("### 🔐 Environment Variables")
        env_data: list[dict] = []
        for var in env_vars:
            env_data.append({
                "Variable": var.get("name", "?"),
                "Description": var.get("description", "?"),
                "Required": "✅" if var.get("required", True) else "❌",
            })
        st.dataframe(env_data, use_container_width=True, hide_index=True)

    # Runbook
    runbook = deployment.get("runbook", "")
    if runbook:
        st.markdown("---")
        st.markdown("### 📖 Operations Runbook")
        st.markdown(runbook)


# Run the page
main()
