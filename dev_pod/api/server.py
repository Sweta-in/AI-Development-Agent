"""FastAPI server for the Virtual Dev Pod.

Provides REST API endpoints and WebSocket support for running the
SDLC pipeline programmatically. Can run standalone alongside or
instead of the Streamlit frontend.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import uuid
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# Ensure project root is on path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from config import Config, get_config
from memory.rag import PodMemory
from models.state import PodState, create_initial_state
from orchestrator.graph import run_pipeline

logger = logging.getLogger(__name__)

# ── FastAPI App ──────────────────────────────────────────────────────────

app = FastAPI(
    title="Virtual Dev Pod API",
    description="AI-Powered Autonomous Development System — REST & WebSocket API",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request/Response Models ──────────────────────────────────────────────


class ProjectCreateRequest(BaseModel):
    """Request to create a new project."""

    project_name: str = Field(..., description="Human-readable project name")
    requirement: str = Field(..., description="Plain-English requirement")
    budgets: Optional[dict[str, int]] = Field(
        None, description="Optional per-phase token budget overrides"
    )


class ProjectCreateResponse(BaseModel):
    """Response after creating a project."""

    project_id: str
    project_name: str
    status: str
    message: str


class ProjectStatusResponse(BaseModel):
    """Response with project status."""

    project_id: str
    phase: str
    phase_status: dict[str, str]
    token_usage: dict[str, int]
    errors: list[str]
    log_count: int


class ProjectArtifactsResponse(BaseModel):
    """Response with project artifacts."""

    project_id: str
    user_stories: list[dict]
    architecture: dict
    code_files: list[str]
    test_files: list[str]
    deployment: dict


# ── State Storage ────────────────────────────────────────────────────────

_active_projects: dict[str, PodState] = {}
_running_tasks: dict[str, asyncio.Task] = {}


# ── REST Endpoints ───────────────────────────────────────────────────────


@app.get("/", tags=["health"])
async def root() -> dict[str, str]:
    """Health check endpoint."""
    return {
        "service": "Virtual Dev Pod API",
        "status": "healthy",
        "version": "1.0.0",
    }


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    """Detailed health check."""
    config = get_config()
    return {
        "status": "healthy",
        "anthropic_key_set": bool(config.ANTHROPIC_API_KEY),
        "chroma_dir": config.CHROMA_PERSIST_DIR,
        "output_dir": config.OUTPUT_DIR,
    }


@app.post("/projects", response_model=ProjectCreateResponse, tags=["projects"])
async def create_project(request: ProjectCreateRequest) -> ProjectCreateResponse:
    """Create a new project and optionally start the pipeline."""
    project_id = uuid.uuid4().hex[:12]

    state = create_initial_state(
        project_id=project_id,
        project_name=request.project_name,
        requirement=request.requirement,
    )

    _active_projects[project_id] = state

    return ProjectCreateResponse(
        project_id=project_id,
        project_name=request.project_name,
        status="created",
        message=f"Project '{request.project_name}' created. Use POST /projects/{project_id}/run to start the pipeline.",
    )


@app.post("/projects/{project_id}/run", tags=["projects"])
async def run_project(project_id: str) -> dict[str, str]:
    """Start the pipeline for a project."""
    if project_id not in _active_projects:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    if project_id in _running_tasks:
        raise HTTPException(status_code=409, detail="Pipeline is already running")

    state = _active_projects[project_id]
    config = get_config()

    async def _run() -> None:
        async for updated_state in run_pipeline(state, config):
            _active_projects[project_id] = updated_state

    task = asyncio.create_task(_run())
    _running_tasks[project_id] = task

    return {"status": "started", "message": "Pipeline started. Use GET /projects/{project_id}/status to monitor."}


@app.get(
    "/projects/{project_id}/status",
    response_model=ProjectStatusResponse,
    tags=["projects"],
)
async def get_project_status(project_id: str) -> ProjectStatusResponse:
    """Get the current status of a project."""
    if project_id not in _active_projects:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    state = _active_projects[project_id]

    return ProjectStatusResponse(
        project_id=project_id,
        phase=state.get("phase", "unknown"),
        phase_status=state.get("phase_status", {}),
        token_usage=state.get("token_usage", {}),
        errors=state.get("errors", []),
        log_count=len(state.get("logs", [])),
    )


@app.get("/projects/{project_id}/logs", tags=["projects"])
async def get_project_logs(
    project_id: str, offset: int = 0, limit: int = 100
) -> dict[str, Any]:
    """Get project logs with pagination."""
    if project_id not in _active_projects:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    state = _active_projects[project_id]
    logs = state.get("logs", [])

    return {
        "project_id": project_id,
        "total": len(logs),
        "offset": offset,
        "logs": logs[offset : offset + limit],
    }


@app.get(
    "/projects/{project_id}/artifacts",
    response_model=ProjectArtifactsResponse,
    tags=["projects"],
)
async def get_project_artifacts(project_id: str) -> ProjectArtifactsResponse:
    """Get all artifacts for a project."""
    if project_id not in _active_projects:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    state = _active_projects[project_id]

    return ProjectArtifactsResponse(
        project_id=project_id,
        user_stories=state.get("user_stories", []),
        architecture=state.get("architecture", {}),
        code_files=list(state.get("code", {}).keys()),
        test_files=list(state.get("tests", {}).keys()),
        deployment=state.get("deployment", {}),
    )


@app.get("/projects", tags=["projects"])
async def list_projects() -> dict[str, Any]:
    """List all active projects."""
    projects: list[dict[str, str]] = []
    for pid, state in _active_projects.items():
        projects.append({
            "project_id": pid,
            "project_name": state.get("project_name", "unknown"),
            "phase": state.get("phase", "unknown"),
        })
    return {"projects": projects, "count": len(projects)}


# ── WebSocket Endpoint ───────────────────────────────────────────────────


@app.websocket("/ws/{project_id}")
async def websocket_pipeline(websocket: WebSocket, project_id: str) -> None:
    """WebSocket endpoint for real-time pipeline streaming.

    Streams log entries and state updates to the connected client
    as the pipeline executes.
    """
    await websocket.accept()

    try:
        # Wait for start message
        data = await websocket.receive_text()
        message = json.loads(data)

        if message.get("action") == "start":
            requirement = message.get("requirement", "")
            project_name = message.get("project_name", f"ws-project-{project_id}")

            if not requirement:
                await websocket.send_json(
                    {"type": "error", "message": "Requirement is required"}
                )
                return

            state = create_initial_state(
                project_id=project_id,
                project_name=project_name,
                requirement=requirement,
            )

            config = get_config()

            # Override budgets if provided
            if "budgets" in message:
                for key, value in message["budgets"].items():
                    if hasattr(config, f"BUDGET_{key.upper()}"):
                        setattr(config, f"BUDGET_{key.upper()}", value)

            await websocket.send_json(
                {"type": "status", "phase": "init", "message": "Pipeline starting"}
            )

            # Stream pipeline execution
            async for updated_state in run_pipeline(state, config):
                # Send state update
                await websocket.send_json({
                    "type": "state_update",
                    "phase": updated_state.get("phase", "unknown"),
                    "phase_status": updated_state.get("phase_status", {}),
                    "token_usage": updated_state.get("token_usage", {}),
                    "errors": updated_state.get("errors", []),
                    "log_count": len(updated_state.get("logs", [])),
                    "latest_logs": updated_state.get("logs", [])[-5:],
                })

            # Send completion
            final_phase = updated_state.get("phase", "unknown")
            await websocket.send_json({
                "type": "complete",
                "phase": final_phase,
                "success": final_phase == "complete",
                "message": (
                    "Pipeline completed successfully"
                    if final_phase == "complete"
                    else f"Pipeline ended with phase: {final_phase}"
                ),
            })

        else:
            await websocket.send_json(
                {"type": "error", "message": f"Unknown action: {message.get('action')}"}
            )

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: %s", project_id)
    except Exception as exc:
        logger.exception("WebSocket error for project %s", project_id)
        try:
            await websocket.send_json(
                {"type": "error", "message": str(exc)}
            )
        except Exception:
            pass


# ── Standalone Runner ────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "api.server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
