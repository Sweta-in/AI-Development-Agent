"""Developer agent — two-pass code generation with syntax validation.

Pass 1 (Planning): Produces a dependency-ordered implementation plan.
Pass 2 (Coding): Generates each file in order with RAG context, validates
syntax, retries on error, writes to disk, and commits to git.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from agents.base_agent import BaseAgent
from llm.prompts import SYSTEM_DEV_CODE, SYSTEM_DEV_PLAN
from models.state import Phase, PodState
from tools.code_executor import CodeExecutor
from tools.file_writer import FileWriter
from tools.git_manager import GitManager

logger = logging.getLogger(__name__)


class DevAgent(BaseAgent):
    """Developer agent implementing the two-pass code generation strategy."""

    agent_name: str = "Developer"

    def run(self, state: PodState) -> PodState:
        """Execute two-pass code generation.

        Pass 1 — Planning (MODEL_CHEAP, budget_key="dev_plan"):
          Input: file_plan from SA, story titles only.
          Output: refined file list with dependency order.

        Pass 2 — Code generation (MODEL_FULL, budget_key="dev_code"):
          Iterate files in dependency order, generate code, validate,
          retry if needed, write to disk, commit to git, store in RAG.

        Args:
            state: Current pipeline state with file_plan populated.

        Returns:
            State updated with code dict and logs.
        """
        state = self.log(state, "Starting code generation (two-pass strategy)")
        state["phase"] = Phase.DEV.value
        state["phase_status"][Phase.DEV.value] = "running"

        file_writer = FileWriter(
            state["project_name"], state["project_id"], self.config
        )
        executor = CodeExecutor()
        git_manager = GitManager(file_writer.get_project_dir())

        try:
            # ── Pass 1: Planning ─────────────────────────────────────────
            state = self.log(state, "Pass 1: Generating implementation plan")
            implementation_order = self._pass1_planning(state)
            state = self.log(
                state,
                f"Implementation plan: {len(implementation_order)} files ordered",
            )

            # Store plan in RAG
            self.memory.store(
                phase="dev",
                artifact_type="implementation_plan",
                content=json.dumps(implementation_order, indent=2)[:8000],
                metadata={"file_count": str(len(implementation_order))},
            )

            # ── Pass 2: Code Generation ──────────────────────────────────
            state = self.log(state, "Pass 2: Generating code files")
            code_dict: dict[str, str] = {}
            generated_count = 0
            failed_files: list[str] = []

            for i, file_spec in enumerate(implementation_order, 1):
                file_path = file_spec.get("path", "")
                if not file_path:
                    continue

                state = self.log(
                    state,
                    f"Generating file {i}/{len(implementation_order)}: {file_path}",
                )

                try:
                    code = self._generate_file(
                        state=state,
                        file_spec=file_spec,
                        code_dict=code_dict,
                        executor=executor,
                    )

                    if code:
                        # Write to disk
                        file_writer.write_file(file_path, code)
                        code_dict[file_path] = code
                        generated_count += 1

                        # Store in RAG (summarised for token efficiency)
                        store_content = self.memory.summarise_for_storage(
                            f"File: {file_path}\n\n{code}", max_chars=4000
                        )
                        self.memory.store(
                            phase="dev",
                            artifact_type="source_code",
                            content=store_content,
                            metadata={
                                "file_path": file_path,
                                "purpose": file_spec.get("purpose", ""),
                                "lines": str(code.count("\n") + 1),
                            },
                        )
                    else:
                        failed_files.append(file_path)

                except Exception as exc:
                    error_msg = f"Failed to generate {file_path}: {exc}"
                    state["errors"].append(error_msg)
                    state = self.log(state, error_msg)
                    failed_files.append(file_path)

            # Git commit all generated code
            commit_msg = (
                f"generate {generated_count} source files for "
                f"{state['project_name']}"
            )
            git_manager.commit_phase("dev", commit_msg)

            # Update state
            state["code"] = code_dict
            state["token_usage"]["dev_plan"] = self.router.usage.get("dev_plan", 0)
            state["token_usage"]["dev_code"] = self.router.usage.get("dev_code", 0)

            if failed_files:
                state = self.log(
                    state,
                    f"WARNING: {len(failed_files)} files failed: "
                    f"{', '.join(failed_files[:5])}",
                )

            state["phase_status"][Phase.DEV.value] = "done"
            state = self.log(
                state,
                f"Dev phase complete: {generated_count}/{len(implementation_order)} "
                f"files generated successfully",
            )

        except Exception as exc:
            error_msg = f"Dev agent error: {exc}"
            state["errors"].append(error_msg)
            state["phase_status"][Phase.DEV.value] = "failed"
            state = self.log(state, error_msg)
            logger.exception("Dev agent failed")

        return state

    def _pass1_planning(self, state: PodState) -> list[dict]:
        """Execute Pass 1: Generate dependency-ordered implementation plan.

        Uses MODEL_CHEAP with only story titles (not full stories) for
        token efficiency.

        Returns:
            List of file specs in implementation order.
        """
        # Extract story titles only (not full story JSON) for token efficiency
        story_titles: list[str] = []
        for story in state.get("user_stories", []):
            title = story.get("title", story.get("id", "?"))
            story_titles.append(f"- {story.get('id', '?')}: {title}")
        stories_summary = "\n".join(story_titles) if story_titles else "[No stories]"

        # Format file plan from SA
        file_plan_text = self._format_file_plan(state.get("file_plan", []))

        user_prompt = (
            f"## File Plan from Architect\n\n{file_plan_text}\n\n"
            f"## Story Titles\n\n{stories_summary}\n\n"
            f"## Instructions\n\n"
            f"Refine the file plan into a dependency-ordered implementation list.\n"
            f"- Files with no dependencies should come first.\n"
            f"- Config and __init__.py files come before source files.\n"
            f"- Data models come before service logic.\n"
            f"- Service logic comes before API controllers.\n"
            f"- Tests come last.\n"
            f"- Add any missing utility or config files.\n"
        )

        response = self.router.call(
            system=SYSTEM_DEV_PLAN,
            user=user_prompt,
            budget_key="dev_plan",
            model=self.config.MODEL_CHEAP,
            max_tokens=1500,
            expect_json=True,
        )

        # Parse the planning response
        try:
            data = json.loads(response.strip())
        except json.JSONDecodeError:
            # Try extracting JSON from fences
            import re

            match = re.search(r"\{.*\}", response, re.DOTALL)
            if match:
                data = json.loads(match.group())
            else:
                # Fall back to the original file plan
                logger.warning("Could not parse dev plan — using original file plan")
                return state.get("file_plan", [])

        return data.get("implementation_order", state.get("file_plan", []))

    def _generate_file(
        self,
        state: PodState,
        file_spec: dict,
        code_dict: dict[str, str],
        executor: CodeExecutor,
    ) -> str:
        """Generate a single file with RAG context and syntax validation.

        Retrieves relevant context, generates the code, validates syntax,
        and retries once if validation fails.

        Args:
            state: Current pipeline state.
            file_spec: File specification dict.
            code_dict: Already-generated files for context.
            executor: CodeExecutor for syntax validation.

        Returns:
            Generated code string, or empty string on failure.
        """
        file_path = file_spec["path"]
        purpose = file_spec.get("purpose", "")
        exports = file_spec.get("exports", [])
        depends_on = file_spec.get("depends_on", [])

        # Retrieve 3 most relevant context chunks
        context_query = f"implementation of {file_path}: {purpose}"
        context_results = self.memory.retrieve(
            query=context_query, collection="artifacts", k=3
        )

        # Include dependency file contents (from already generated)
        dep_context: list[str] = []
        for dep_path in depends_on:
            if dep_path in code_dict:
                dep_content = code_dict[dep_path][:2000]
                dep_context.append(f"### {dep_path}\n```\n{dep_content}\n```")

        # Build context string
        rag_context = "\n\n---\n\n".join(context_results) if context_results else ""
        deps_text = "\n\n".join(dep_context) if dep_context else "[No dependencies yet]"

        user_prompt = (
            f"## File to Generate\n\n"
            f"**Path:** {file_path}\n"
            f"**Purpose:** {purpose}\n"
            f"**Exports:** {', '.join(exports) if exports else 'None specified'}\n"
            f"**Dependencies:** {', '.join(depends_on) if depends_on else 'None'}\n\n"
            f"## Dependency Files (already generated)\n\n{deps_text}\n\n"
            f"## Project Context\n\n{rag_context}\n\n"
            f"## Original Requirement\n\n{state['requirement'][:1000]}\n\n"
            f"Generate the COMPLETE, WORKING source code for this file. "
            f"No placeholders, no TODOs, no '...' — every line must be real code."
        )

        # Generate code
        code = self.router.call(
            system=SYSTEM_DEV_CODE,
            user=user_prompt,
            budget_key="dev_code",
            model=self.config.MODEL_FULL,
            max_tokens=4096,
        )

        # Clean code — remove markdown fences if present
        code = self._clean_code_response(code)

        # Validate syntax
        validation = executor.validate_syntax(code, file_path)

        if not validation["valid"]:
            logger.warning(
                "Syntax error in %s: %s — retrying",
                file_path,
                validation["error"],
            )
            # Retry once with error feedback
            retry_prompt = (
                f"{user_prompt}\n\n"
                f"## SYNTAX ERROR IN PREVIOUS ATTEMPT\n\n"
                f"The previous version had this error:\n"
                f"{validation['error']}\n\n"
                f"Fix the error and generate the COMPLETE corrected file."
            )

            code = self.router.call(
                system=SYSTEM_DEV_CODE,
                user=retry_prompt,
                budget_key="dev_code",
                model=self.config.MODEL_FULL,
                max_tokens=4096,
            )
            code = self._clean_code_response(code)

            # Validate again
            validation2 = executor.validate_syntax(code, file_path)
            if not validation2["valid"]:
                logger.warning(
                    "Syntax error persists in %s after retry: %s",
                    file_path,
                    validation2["error"],
                )
                # Still return the code — it may be partially useful

        return code

    def _format_file_plan(self, file_plan: list[dict]) -> str:
        """Format the file plan for the planning prompt."""
        if not file_plan:
            return "[No file plan available]"

        lines: list[str] = []
        for fp in file_plan:
            deps = ", ".join(fp.get("depends_on", [])) or "none"
            exports = ", ".join(fp.get("exports", [])) or "none"
            lines.append(
                f"- **{fp.get('path', '?')}**: {fp.get('purpose', '?')} "
                f"(exports: {exports}, depends_on: {deps})"
            )
        return "\n".join(lines)

    def _clean_code_response(self, response: str) -> str:
        """Remove markdown fences and preamble from code response."""
        cleaned = response.strip()

        # Remove ```python ... ``` or ```...``` fences
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            # Remove first line (```python or ```)
            lines = lines[1:]
            # Remove last ``` if present
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines)

        return cleaned
