"""QA Engineer agent — test suite generation and execution.

Generates comprehensive pytest test suites from code and acceptance
criteria, runs them, and retries if coverage is below threshold.
"""
from __future__ import annotations

import json
import logging
import os

from agents.base_agent import BaseAgent
from llm.prompts import SYSTEM_QA
from models.schemas import QAOutput
from models.state import Phase, PodState
from tools.code_executor import CodeExecutor
from tools.file_writer import FileWriter
from tools.git_manager import GitManager

logger = logging.getLogger(__name__)


class QAAgent(BaseAgent):
    """QA Engineer agent that generates and executes test suites."""

    agent_name: str = "QAEngineer"

    def run(self, state: PodState) -> PodState:
        """Generate test suites and execute them.

        Steps:
        1. Retrieve all generated code files from RAG.
        2. Retrieve user stories (acceptance criteria) from RAG.
        3. Generate QAOutput with pytest test files.
        4. Write test files to tests/ in project dir.
        5. Run tests via CodeExecutor.
        6. If coverage < 60%: generate additional tests (one retry).
        7. Store results in RAG and state.

        Args:
            state: Current pipeline state with code populated.

        Returns:
            State updated with tests, test_results, and logs.
        """
        state = self.log(state, "Starting test generation and execution")
        state["phase"] = Phase.QA.value
        state["phase_status"][Phase.QA.value] = "running"

        file_writer = FileWriter(
            state["project_name"], state["project_id"], self.config
        )
        executor = CodeExecutor()
        git_manager = GitManager(file_writer.get_project_dir())

        try:
            # Step 1: Retrieve code context from RAG
            code_context = self._get_code_summary(state)
            state = self.log(
                state,
                f"Collected {len(state.get('code', {}))} source files for test generation",
            )

            # Step 2: Retrieve acceptance criteria
            story_context = self._get_story_criteria(state)

            # Step 3: Generate test files
            state = self.log(state, "Generating test suites")
            user_prompt = self._build_prompt(
                code_context=code_context,
                story_context=story_context,
                architecture_summary=self._get_arch_summary(state),
            )

            response = self.router.call(
                system=SYSTEM_QA,
                user=user_prompt,
                budget_key="qa",
                model=self.config.MODEL_CHEAP,
                max_tokens=4096,
                expect_json=True,
            )

            qa_output: QAOutput = self.parse_json_response(response, QAOutput)
            state = self.log(
                state,
                f"Generated {len(qa_output.test_files)} test files, "
                f"strategy: {qa_output.test_strategy[:80]}...",
            )

            # Step 4: Write test files
            test_dict: dict[str, str] = {}
            for test_path, test_content in qa_output.test_files.items():
                # Ensure test files go in tests/ directory
                if not test_path.startswith("tests/"):
                    test_path = f"tests/{test_path}"
                file_writer.write_file(test_path, test_content)
                test_dict[test_path] = test_content

            state = self.log(
                state, f"Wrote {len(test_dict)} test files to project directory"
            )

            # Step 5: Run tests
            project_dir = file_writer.get_project_dir()
            test_dir = os.path.join(project_dir, "tests")

            state = self.log(state, "Executing test suite")
            test_results = executor.run_tests(project_dir, test_dir)

            state = self.log(
                state,
                f"Test results: {test_results['passed']} passed, "
                f"{test_results['failed']} failed, "
                f"{test_results['errors']} errors, "
                f"coverage: {test_results['coverage_pct']}%",
            )

            # Step 6: Retry if coverage < 60%
            if test_results["coverage_pct"] < 60 and test_results["errors"] == 0:
                state = self.log(
                    state,
                    f"Coverage {test_results['coverage_pct']}% < 60% — "
                    f"generating additional tests",
                )
                additional_tests = self._generate_additional_tests(
                    state, code_context, test_results
                )

                if additional_tests:
                    for test_path, test_content in additional_tests.items():
                        if not test_path.startswith("tests/"):
                            test_path = f"tests/{test_path}"
                        file_writer.write_file(test_path, test_content)
                        test_dict[test_path] = test_content

                    # Re-run tests
                    state = self.log(state, "Re-running tests after adding more coverage")
                    test_results = executor.run_tests(project_dir, test_dir)
                    state = self.log(
                        state,
                        f"Updated results: {test_results['passed']} passed, "
                        f"{test_results['failed']} failed, "
                        f"coverage: {test_results['coverage_pct']}%",
                    )

            # Git commit
            commit_msg = (
                f"add {len(test_dict)} test files — "
                f"{test_results['passed']} passing, "
                f"{test_results['coverage_pct']}% coverage"
            )
            git_manager.commit_phase("qa", commit_msg)

            # Store in RAG
            self.memory.store(
                phase="qa",
                artifact_type="test_results",
                content=json.dumps(test_results, indent=2),
                metadata={
                    "passed": str(test_results["passed"]),
                    "failed": str(test_results["failed"]),
                    "coverage": str(test_results["coverage_pct"]),
                },
            )

            # Update state
            state["tests"] = test_dict
            state["test_results"] = test_results
            state["token_usage"]["qa"] = self.router.usage.get("qa", 0)
            state["phase_status"][Phase.QA.value] = "done"
            state = self.log(state, "QA phase complete")

        except Exception as exc:
            error_msg = f"QA agent error: {exc}"
            state["errors"].append(error_msg)
            state["phase_status"][Phase.QA.value] = "failed"
            state = self.log(state, error_msg)
            logger.exception("QA agent failed")

        return state

    def _get_code_summary(self, state: PodState) -> str:
        """Get a summary of all generated code files for the prompt.

        Uses targeted RAG retrieval instead of passing the full code dict.
        """
        code = state.get("code", {})
        if not code:
            # Fall back to RAG
            results = self.memory.retrieve(
                query="source code implementation",
                collection="artifacts",
                phase_filter="dev",
                k=10,
            )
            return "\n\n---\n\n".join(results) if results else "[No code available]"

        # Build a summary of each file (first 60 lines or 2000 chars)
        summaries: list[str] = []
        for path, content in code.items():
            lines = content.split("\n")
            preview = "\n".join(lines[:60])
            if len(preview) > 2000:
                preview = preview[:2000]
            summaries.append(f"### {path}\n```python\n{preview}\n```")

        return "\n\n".join(summaries)

    def _get_story_criteria(self, state: PodState) -> str:
        """Extract acceptance criteria from user stories."""
        stories = state.get("user_stories", [])
        if not stories:
            results = self.memory.retrieve(
                query="acceptance criteria user story",
                collection="artifacts",
                phase_filter="ba",
                k=5,
            )
            return "\n\n".join(results) if results else "[No stories available]"

        criteria_lines: list[str] = []
        for story in stories:
            criteria_lines.append(
                f"**{story.get('id', '?')}: {story.get('title', '?')}**"
            )
            for criterion in story.get("acceptance_criteria", []):
                criteria_lines.append(f"  - {criterion}")

        return "\n".join(criteria_lines)

    def _get_arch_summary(self, state: PodState) -> str:
        """Get a truncated architecture summary for the QA prompt."""
        arch = state.get("architecture", {})
        if not arch:
            return "[No architecture available]"

        overview = arch.get("overview", "")[:500]
        tech_stack = str(arch.get("tech_stack", {}))[:200]

        return f"Overview: {overview}\nTech Stack: {tech_stack}"

    def _build_prompt(
        self,
        code_context: str,
        story_context: str,
        architecture_summary: str,
    ) -> str:
        """Build the user prompt for test generation."""
        return (
            f"## Source Code to Test\n\n{code_context}\n\n"
            f"## Acceptance Criteria\n\n{story_context}\n\n"
            f"## Architecture Summary\n\n{architecture_summary}\n\n"
            f"## Instructions\n\n"
            f"Generate comprehensive pytest test suites for the code above.\n"
            f"- One test file per source module.\n"
            f"- Include conftest.py with shared fixtures.\n"
            f"- Cover happy paths AND edge cases.\n"
            f"- Mock external dependencies.\n"
            f"- Use descriptive test names.\n"
            f"- Target at least 80% coverage.\n"
        )

    def _generate_additional_tests(
        self,
        state: PodState,
        code_context: str,
        test_results: dict,
    ) -> dict[str, str]:
        """Generate additional tests for uncovered code paths.

        Args:
            state: Current pipeline state.
            code_context: Source code summary.
            test_results: Previous test run results.

        Returns:
            Dict of additional test file paths -> content.
        """
        try:
            user_prompt = (
                f"## Source Code\n\n{code_context}\n\n"
                f"## Previous Test Results\n\n"
                f"Passed: {test_results['passed']}, "
                f"Failed: {test_results['failed']}, "
                f"Coverage: {test_results['coverage_pct']}%\n\n"
                f"Test output:\n{test_results.get('output', '')[:2000]}\n\n"
                f"## Instructions\n\n"
                f"Generate ADDITIONAL test files to improve coverage above 60%.\n"
                f"Focus on untested code paths and edge cases.\n"
                f"Do NOT duplicate existing tests — add new ones.\n"
                f"Prefix additional test files with 'test_extra_'.\n"
            )

            response = self.router.call(
                system=SYSTEM_QA,
                user=user_prompt,
                budget_key="qa",
                model=self.config.MODEL_CHEAP,
                max_tokens=3000,
                expect_json=True,
            )

            qa_output: QAOutput = self.parse_json_response(response, QAOutput)
            return qa_output.test_files

        except Exception as exc:
            logger.warning("Failed to generate additional tests: %s", exc)
            return {}
