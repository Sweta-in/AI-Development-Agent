"""DevOps Engineer agent — deployment configuration generation.

Generates Dockerfile, docker-compose.yml, GitHub Actions CI/CD pipeline,
environment variable documentation, and an operations runbook.
"""
from __future__ import annotations

import json
import logging

from agents.base_agent import BaseAgent
from llm.prompts import SYSTEM_DEVOPS
from models.schemas import DeploymentOutput
from models.state import Phase, PodState
from tools.file_writer import FileWriter
from tools.git_manager import GitManager

logger = logging.getLogger(__name__)


class DevOpsAgent(BaseAgent):
    """DevOps Engineer agent that generates deployment configurations."""

    agent_name: str = "DevOpsEngineer"

    def run(self, state: PodState) -> PodState:
        """Generate all deployment configurations.

        Steps:
        1. Read tech stack from architecture in state.
        2. Generate DeploymentOutput with Dockerfile, compose, CI, runbook.
        3. Write all files to project directory.
        4. Git commit.
        5. Log estimated monthly cloud cost.

        Args:
            state: Current pipeline state with architecture and code.

        Returns:
            State updated with deployment dict and logs.
        """
        state = self.log(state, "Starting deployment configuration generation")
        state["phase"] = Phase.DEVOPS.value
        state["phase_status"][Phase.DEVOPS.value] = "running"

        file_writer = FileWriter(
            state["project_name"], state["project_id"], self.config
        )
        git_manager = GitManager(file_writer.get_project_dir())

        try:
            # Step 1: Gather context
            arch = state.get("architecture", {})
            tech_stack = arch.get("tech_stack", {})
            components = arch.get("components", [])
            data_models = arch.get("data_models", [])

            code_files = list(state.get("code", {}).keys())
            test_results = state.get("test_results", {})

            state = self.log(
                state,
                f"Context: {len(tech_stack)} tech stack entries, "
                f"{len(code_files)} code files, "
                f"{len(components)} components",
            )

            # Step 2: Generate deployment configs
            user_prompt = self._build_prompt(
                requirement=state["requirement"],
                tech_stack=tech_stack,
                components=components,
                data_models=data_models,
                code_files=code_files,
                test_results=test_results,
                project_name=state["project_name"],
            )

            state = self.log(state, "Calling LLM for deployment config generation")
            response = self.router.call(
                system=SYSTEM_DEVOPS,
                user=user_prompt,
                budget_key="devops",
                model=self.config.MODEL_CHEAP,
                max_tokens=4096,
                expect_json=True,
            )

            deploy_output: DeploymentOutput = self.parse_json_response(
                response, DeploymentOutput
            )

            state = self.log(
                state,
                f"Generated: Dockerfile ({len(deploy_output.dockerfile)} chars), "
                f"docker-compose ({len(deploy_output.docker_compose)} chars), "
                f"CI YAML ({len(deploy_output.ci_yaml)} chars)",
            )

            # Step 3: Write files
            files_written: list[str] = []

            if deploy_output.dockerfile:
                file_writer.write_file("Dockerfile", deploy_output.dockerfile)
                files_written.append("Dockerfile")

            if deploy_output.docker_compose:
                file_writer.write_file(
                    "docker-compose.yml", deploy_output.docker_compose
                )
                files_written.append("docker-compose.yml")

            if deploy_output.ci_yaml:
                file_writer.write_file(
                    ".github/workflows/ci.yml", deploy_output.ci_yaml
                )
                files_written.append(".github/workflows/ci.yml")

            if deploy_output.env_vars:
                env_content = self._generate_env_production(deploy_output.env_vars)
                file_writer.write_file(".env.production.example", env_content)
                files_written.append(".env.production.example")

            if deploy_output.runbook:
                file_writer.write_file("RUNBOOK.md", deploy_output.runbook)
                files_written.append("RUNBOOK.md")

            state = self.log(
                state, f"Wrote {len(files_written)} deployment files"
            )

            # Step 4: Git commit
            commit_msg = (
                f"add deployment configs: "
                f"{', '.join(files_written)}"
            )
            git_manager.commit_phase("devops", commit_msg)

            # Step 5: Estimate cloud costs
            cost_estimate = self._estimate_cloud_cost(tech_stack, components)
            state = self.log(
                state,
                f"Estimated monthly cloud cost: ${cost_estimate['total']:.2f}/month "
                f"(compute: ${cost_estimate['compute']:.2f}, "
                f"database: ${cost_estimate['database']:.2f}, "
                f"other: ${cost_estimate['other']:.2f})",
            )

            # Store in RAG
            self.memory.store(
                phase="devops",
                artifact_type="deployment_config",
                content=json.dumps(deploy_output.model_dump(), indent=2)[:8000],
                metadata={
                    "files_written": str(len(files_written)),
                    "estimated_cost": f"${cost_estimate['total']:.2f}/month",
                },
            )

            # Update state
            state["deployment"] = deploy_output.model_dump()
            state["token_usage"]["devops"] = self.router.usage.get("devops", 0)
            state["phase_status"][Phase.DEVOPS.value] = "done"
            state = self.log(state, "DevOps phase complete")

        except Exception as exc:
            error_msg = f"DevOps agent error: {exc}"
            state["errors"].append(error_msg)
            state["phase_status"][Phase.DEVOPS.value] = "failed"
            state = self.log(state, error_msg)
            logger.exception("DevOps agent failed")

        return state

    def _build_prompt(
        self,
        requirement: str,
        tech_stack: dict,
        components: list[dict],
        data_models: list[dict],
        code_files: list[str],
        test_results: dict,
        project_name: str,
    ) -> str:
        """Build the user prompt for deployment config generation."""
        tech_stack_text = "\n".join(
            f"- **{k}**: {v}" for k, v in tech_stack.items()
        ) if tech_stack else "[No tech stack specified]"

        components_text = "\n".join(
            f"- {c.get('name', '?')}: {c.get('responsibility', '?')}"
            for c in components
        ) if components else "[No components]"

        # Check for database in tech stack
        has_db = any(
            keyword in str(tech_stack).lower()
            for keyword in ["postgres", "mysql", "mongo", "redis", "sqlite", "database"]
        )
        db_info = ""
        if has_db:
            db_info = (
                "\nNote: The architecture includes a database. "
                "Include the appropriate database service in docker-compose.yml."
            )

        files_text = "\n".join(f"- {f}" for f in code_files[:20])
        if len(code_files) > 20:
            files_text += f"\n- ... and {len(code_files) - 20} more files"

        return (
            f"## Project: {project_name}\n\n"
            f"**Requirement:** {requirement[:500]}\n\n"
            f"## Technology Stack\n\n{tech_stack_text}\n{db_info}\n\n"
            f"## Components\n\n{components_text}\n\n"
            f"## Source Files\n\n{files_text}\n\n"
            f"## Test Results\n\n"
            f"Passed: {test_results.get('passed', 0)}, "
            f"Failed: {test_results.get('failed', 0)}, "
            f"Coverage: {test_results.get('coverage_pct', 0)}%\n\n"
            f"## Instructions\n\n"
            f"Generate production-ready deployment configurations.\n"
            f"- Multi-stage Dockerfile with non-root user and HEALTHCHECK.\n"
            f"- docker-compose.yml with app and any detected DB services.\n"
            f"- GitHub Actions CI/CD: lint → test → build → push to GHCR.\n"
            f"- Complete .env.production.example with all required variables.\n"
            f"- Operations runbook covering deployment, rollback, monitoring.\n"
        )

    def _generate_env_production(self, env_vars: list[dict]) -> str:
        """Generate .env.production.example content."""
        lines: list[str] = [
            "# Production Environment Variables",
            "# Copy this file to .env.production and fill in values",
            "",
        ]

        for var in env_vars:
            name = var.get("name", "UNKNOWN")
            description = var.get("description", "")
            required = var.get("required", True)

            lines.append(f"# {description}")
            if required:
                lines.append(f"# REQUIRED")
            else:
                lines.append(f"# OPTIONAL")
            lines.append(f"{name}=")
            lines.append("")

        return "\n".join(lines)

    def _estimate_cloud_cost(
        self, tech_stack: dict, components: list[dict]
    ) -> dict[str, float]:
        """Rough monthly cloud cost estimate based on architecture.

        This is a simplified estimation for logging purposes.
        """
        compute = 0.0
        database = 0.0
        other = 0.0

        # Base compute cost (1 small container)
        compute = 10.0  # ~$10/month for a small cloud instance

        # Additional compute for each major component
        compute += len(components) * 2.0

        # Database costs
        stack_str = str(tech_stack).lower()
        if "postgres" in stack_str or "mysql" in stack_str:
            database = 15.0  # Managed DB instance
        elif "mongo" in stack_str:
            database = 10.0
        elif "redis" in stack_str:
            database += 5.0

        if "redis" in stack_str and database > 5.0:
            other += 5.0  # Redis as cache alongside primary DB

        # Storage and networking estimate
        other += 3.0

        total = compute + database + other

        return {
            "compute": round(compute, 2),
            "database": round(database, 2),
            "other": round(other, 2),
            "total": round(total, 2),
        }
