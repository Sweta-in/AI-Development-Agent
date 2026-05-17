"""System Architect agent — generates technical architecture and file plan.

Produces a complete technical design including tech stack, components,
data models, API endpoints, file plan, and sequence diagrams.
"""
from __future__ import annotations

import logging

from agents.base_agent import BaseAgent
from llm.prompts import SYSTEM_SA
from models.schemas import ArchitectureOutput
from models.state import Phase, PodState
from tools.file_writer import FileWriter

logger = logging.getLogger(__name__)


class SAAgent(BaseAgent):
    """System Architect agent that generates technical architecture."""

    agent_name: str = "SystemArchitect"

    def run(self, state: PodState) -> PodState:
        """Generate technical architecture from user stories.

        Steps:
        1. Retrieve stories from RAG + uploaded architecture docs.
        2. Generate ArchitectureOutput using LLM.
        3. Validate file_plan is non-empty.
        4. Store architecture overview + components in RAG.
        5. Write ARCHITECTURE.md to the project output dir.
        6. Return state with architecture and file_plan populated.

        Args:
            state: Current pipeline state with user_stories.

        Returns:
            State updated with architecture, file_plan, and logs.
        """
        state = self.log(state, "Starting architecture design")
        state["phase"] = Phase.SA.value
        state["phase_status"][Phase.SA.value] = "running"

        try:
            # Step 1: Retrieve context
            context = self.get_context("software architecture design patterns", k=5)

            # Format stories for the prompt (include full details for SA)
            stories_text = self._format_stories(state["user_stories"])

            state = self.log(
                state,
                f"Retrieved context + {len(state['user_stories'])} stories",
            )

            # Step 2: Build prompt and call LLM
            user_prompt = self._build_prompt(
                requirement=state["requirement"],
                stories=stories_text,
                context=context,
            )

            state = self.log(state, "Calling LLM for architecture generation")
            response = self.router.call(
                system=SYSTEM_SA,
                user=user_prompt,
                budget_key="sa",
                model=self.config.MODEL_CHEAP,
                max_tokens=4096,
                expect_json=True,
            )

            # Step 3: Parse and validate
            arch_output: ArchitectureOutput = self.parse_json_response(
                response, ArchitectureOutput
            )

            if not arch_output.file_plan:
                state = self.log(
                    state,
                    "WARNING: Empty file plan — requesting regeneration",
                )
                # Retry with explicit instruction
                retry_prompt = (
                    user_prompt
                    + "\n\nIMPORTANT: The file_plan MUST contain at least 3 files. "
                    "Include all source files, config files, and test stubs."
                )
                response = self.router.call(
                    system=SYSTEM_SA,
                    user=retry_prompt,
                    budget_key="sa",
                    model=self.config.MODEL_CHEAP,
                    max_tokens=4096,
                    expect_json=True,
                )
                arch_output = self.parse_json_response(response, ArchitectureOutput)

            state = self.log(
                state,
                f"Architecture generated: {len(arch_output.file_plan)} files planned, "
                f"{len(arch_output.components)} components, "
                f"{len(arch_output.data_models)} data models",
            )

            # Step 4: Store in RAG
            self.memory.store(
                phase="sa",
                artifact_type="architecture_overview",
                content=arch_output.overview,
                metadata={
                    "file_count": str(len(arch_output.file_plan)),
                    "component_count": str(len(arch_output.components)),
                },
            )

            for component in arch_output.components:
                self.memory.store(
                    phase="sa",
                    artifact_type="component",
                    content=str(component),
                    metadata={"component_name": component.get("name", "unknown")},
                )

            for endpoint in arch_output.api_endpoints:
                self.memory.store(
                    phase="sa",
                    artifact_type="api_endpoint",
                    content=str(endpoint),
                    metadata={
                        "method": endpoint.get("method", ""),
                        "path": endpoint.get("path", ""),
                    },
                )

            # Step 5: Write ARCHITECTURE.md
            arch_md = self._generate_architecture_md(arch_output)
            file_writer = FileWriter(
                state["project_name"], state["project_id"], self.config
            )
            file_writer.write_file("ARCHITECTURE.md", arch_md)
            state = self.log(state, "Wrote ARCHITECTURE.md to project directory")

            # Step 6: Update state
            state["architecture"] = arch_output.model_dump()
            state["file_plan"] = [
                fp.model_dump() for fp in arch_output.file_plan
            ]

            state["token_usage"]["sa"] = self.router.usage.get("sa", 0)
            state["phase_status"][Phase.SA.value] = "done"
            state = self.log(state, "SA phase complete")

        except Exception as exc:
            error_msg = f"SA agent error: {exc}"
            state["errors"].append(error_msg)
            state["phase_status"][Phase.SA.value] = "failed"
            state = self.log(state, error_msg)
            logger.exception("SA agent failed")

        return state

    def _format_stories(self, stories: list[dict]) -> str:
        """Format user stories for the architecture prompt."""
        if not stories:
            return "[No user stories available]"

        lines: list[str] = []
        for story in stories:
            lines.append(
                f"- **{story.get('id', '?')}**: {story.get('title', '?')} "
                f"(Priority: {story.get('priority', '?')}, "
                f"Points: {story.get('story_points', '?')})\n"
                f"  As a {story.get('as_a', '?')}, "
                f"I want {story.get('i_want', '?')}, "
                f"so that {story.get('so_that', '?')}\n"
                f"  Criteria: {', '.join(story.get('acceptance_criteria', []))}"
            )
        return "\n".join(lines)

    def _build_prompt(
        self, requirement: str, stories: str, context: str
    ) -> str:
        """Build the user prompt for the SA LLM call."""
        return (
            f"## Original Requirement\n\n{requirement}\n\n"
            f"## User Stories\n\n{stories}\n\n"
            f"## Available Context\n\n{context}\n\n"
            f"## Instructions\n\n"
            f"Design a complete technical architecture for this project.\n"
            f"- Choose appropriate technologies for each layer.\n"
            f"- Define all data models with fields and relationships.\n"
            f"- Specify all API endpoints with request/response schemas.\n"
            f"- Create a comprehensive file plan with every file needed.\n"
            f"- Include configuration files (requirements.txt, etc.).\n"
            f"- Generate at least one Mermaid sequence diagram.\n"
            f"- Ensure the file plan covers ALL user stories.\n"
        )

    def _generate_architecture_md(self, arch: ArchitectureOutput) -> str:
        """Generate a Markdown architecture document."""
        sections: list[str] = ["# Architecture Document\n"]

        # Overview
        sections.append(f"## Overview\n\n{arch.overview}\n")

        # Tech Stack
        sections.append("## Technology Stack\n")
        for layer, tech in arch.tech_stack.items():
            sections.append(f"- **{layer}**: {tech}")
        sections.append("")

        # Components
        sections.append("## Components\n")
        for comp in arch.components:
            sections.append(f"### {comp.get('name', 'Unknown')}\n")
            sections.append(f"{comp.get('responsibility', '')}\n")
            interfaces = comp.get("interfaces", [])
            if interfaces:
                sections.append("**Interfaces:**")
                for iface in interfaces:
                    sections.append(f"- {iface}")
            sections.append("")

        # Data Models
        sections.append("## Data Models\n")
        for model in arch.data_models:
            sections.append(f"### {model.get('name', 'Unknown')}\n")
            fields = model.get("fields", [])
            if fields:
                sections.append("| Field | Type | Constraints |")
                sections.append("|-------|------|-------------|")
                for field in fields:
                    sections.append(
                        f"| {field.get('name', '')} | "
                        f"{field.get('type', '')} | "
                        f"{field.get('constraints', '')} |"
                    )
            rels = model.get("relationships", [])
            if rels:
                sections.append(f"\n**Relationships:** {', '.join(rels)}")
            sections.append("")

        # API Endpoints
        if arch.api_endpoints:
            sections.append("## API Endpoints\n")
            sections.append("| Method | Path | Description |")
            sections.append("|--------|------|-------------|")
            for ep in arch.api_endpoints:
                sections.append(
                    f"| {ep.get('method', '')} | "
                    f"`{ep.get('path', '')}` | "
                    f"{ep.get('description', '')} |"
                )
            sections.append("")

        # File Plan
        sections.append("## File Plan\n")
        sections.append("| Path | Purpose |")
        sections.append("|------|---------|")
        for fp in arch.file_plan:
            sections.append(f"| `{fp.path}` | {fp.purpose} |")
        sections.append("")

        # Sequence Diagrams
        if arch.sequence_diagrams:
            sections.append("## Sequence Diagrams\n")
            for i, diagram in enumerate(arch.sequence_diagrams, 1):
                sections.append(f"### Flow {i}\n")
                sections.append(f"```mermaid\n{diagram}\n```\n")

        return "\n".join(sections)
