"""State and phase definitions for the Dev Pod pipeline."""
from __future__ import annotations

from enum import Enum
from typing import TypedDict


class Phase(str, Enum):
    """Phases of the SDLC pipeline."""

    INIT = "init"
    BA = "ba"
    SA = "sa"
    DEV = "dev"
    QA = "qa"
    DEVOPS = "devops"
    COMPLETE = "complete"
    FAILED = "failed"


class PodState(TypedDict):
    """Shared state flowing through the LangGraph pipeline.

    Every agent reads from and writes to this state dict.
    Streamlit reads it for UI updates — mutations happen only in the pipeline runner.
    """

    project_id: str
    project_name: str
    requirement: str
    uploaded_doc_ids: list[str]       # ChromaDB doc IDs ingested
    user_stories: list[dict]          # BA output
    architecture: dict                # SA output
    file_plan: list[dict]             # SA file tree: [{path, purpose, exports}]
    code: dict[str, str]              # path -> file content
    tests: dict[str, str]             # path -> test file content
    test_results: dict                # pytest output
    deployment: dict                  # Dockerfile, docker-compose, CI YAML
    phase: str                        # current Phase value
    phase_status: dict[str, str]      # phase -> "pending|running|done|failed"
    token_usage: dict[str, int]       # phase -> tokens used
    errors: list[str]
    logs: list[str]                   # human-readable progress log


def create_initial_state(
    project_id: str,
    project_name: str,
    requirement: str,
) -> PodState:
    """Create a fresh PodState with all fields initialised."""
    return PodState(
        project_id=project_id,
        project_name=project_name,
        requirement=requirement,
        uploaded_doc_ids=[],
        user_stories=[],
        architecture={},
        file_plan=[],
        code={},
        tests={},
        test_results={},
        deployment={},
        phase=Phase.INIT.value,
        phase_status={
            Phase.BA.value: "pending",
            Phase.SA.value: "pending",
            Phase.DEV.value: "pending",
            Phase.QA.value: "pending",
            Phase.DEVOPS.value: "pending",
        },
        token_usage={},
        errors=[],
        logs=[],
    )
