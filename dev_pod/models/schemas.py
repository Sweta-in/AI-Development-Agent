"""Pydantic models for structured LLM output across all agents.

Every agent parses LLM JSON into these models before use, ensuring
type-safe, validated data flows through the pipeline.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# ── Business Analyst Output ──────────────────────────────────────────────────


class UserStory(BaseModel):
    """A single user story produced by the BA agent."""

    id: str = Field(..., description="Unique story identifier, e.g. US-001")
    title: str = Field(..., description="Short descriptive title")
    as_a: str = Field(..., description="The user role")
    i_want: str = Field(..., description="The desired capability")
    so_that: str = Field(..., description="The business value")
    acceptance_criteria: list[str] = Field(
        default_factory=list,
        description="List of testable acceptance criteria",
    )
    priority: Literal["must", "should", "could"] = Field(
        "must", description="MoSCoW priority"
    )
    story_points: int = Field(3, description="Estimated complexity (1-13)")


class BAOutput(BaseModel):
    """Complete output from the Business Analyst agent."""

    stories: list[UserStory] = Field(
        default_factory=list, description="Generated user stories"
    )
    epic_summary: str = Field(
        "", description="High-level summary of the epic / project scope"
    )


# ── System Architect Output ──────────────────────────────────────────────────


class FileSpec(BaseModel):
    """Specification for a single source file in the project."""

    path: str = Field(..., description="Relative file path, e.g. src/models/user.py")
    purpose: str = Field(..., description="What this file does")
    exports: list[str] = Field(
        default_factory=list,
        description="Public classes/functions exported",
    )
    depends_on: list[str] = Field(
        default_factory=list,
        description="Paths of files this depends on",
    )


class ArchitectureOutput(BaseModel):
    """Complete output from the System Architect agent."""

    overview: str = Field("", description="High-level architecture narrative")
    tech_stack: dict[str, str] = Field(
        default_factory=dict,
        description="Layer -> technology mapping, e.g. {'backend': 'FastAPI'}",
    )
    components: list[dict] = Field(
        default_factory=list,
        description="Component descriptions with responsibilities",
    )
    data_models: list[dict] = Field(
        default_factory=list,
        description="Entity definitions: name, fields, relationships",
    )
    api_endpoints: list[dict] = Field(
        default_factory=list,
        description="API endpoint specs: method, path, description, request, response",
    )
    file_plan: list[FileSpec] = Field(
        default_factory=list,
        description="Complete file tree with purposes and dependencies",
    )
    sequence_diagrams: list[str] = Field(
        default_factory=list,
        description="Mermaid sequence diagram strings",
    )


# ── QA Engineer Output ───────────────────────────────────────────────────────


class QAOutput(BaseModel):
    """Complete output from the QA agent."""

    test_files: dict[str, str] = Field(
        default_factory=dict,
        description="Mapping of test file path -> pytest file content",
    )
    coverage_target: int = Field(
        80, description="Target coverage percentage"
    )
    test_strategy: str = Field(
        "", description="Overall testing strategy description"
    )


# ── DevOps Engineer Output ───────────────────────────────────────────────────


class DeploymentOutput(BaseModel):
    """Complete output from the DevOps agent."""

    dockerfile: str = Field("", description="Multi-stage Dockerfile content")
    docker_compose: str = Field("", description="docker-compose.yml content")
    ci_yaml: str = Field(
        "", description="GitHub Actions CI/CD workflow YAML"
    )
    env_vars: list[dict] = Field(
        default_factory=list,
        description="Required env vars: name, description, required",
    )
    runbook: str = Field(
        "", description="Operations runbook in Markdown"
    )
