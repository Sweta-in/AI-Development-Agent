"""Configuration module for Virtual Dev Pod.

Loads all environment variables with sensible defaults via python-dotenv.
Exports a Config dataclass, PHASE_BUDGETS, PHASE_MODELS, and CHROMA_COLLECTIONS.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root
_env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=_env_path)


@dataclass
class Config:
    """Central configuration loaded from environment variables."""

    # API Keys
    ANTHROPIC_API_KEY: str = field(
        default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", "")
    )
    OPENAI_API_KEY: str = field(
        default_factory=lambda: os.getenv("OPENAI_API_KEY", "")
    )

    # Paths
    CHROMA_PERSIST_DIR: str = field(
        default_factory=lambda: os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")
    )
    OUTPUT_DIR: str = field(
        default_factory=lambda: os.getenv("OUTPUT_DIR", "./output_projects")
    )

    # Logging
    LOG_LEVEL: str = field(
        default_factory=lambda: os.getenv("LOG_LEVEL", "INFO")
    )

    # Token budgets per phase
    BUDGET_BA: int = field(
        default_factory=lambda: int(os.getenv("BUDGET_BA", "4000"))
    )
    BUDGET_SA: int = field(
        default_factory=lambda: int(os.getenv("BUDGET_SA", "6000"))
    )
    BUDGET_DEV_PLAN: int = field(
        default_factory=lambda: int(os.getenv("BUDGET_DEV_PLAN", "1500"))
    )
    BUDGET_DEV_CODE: int = field(
        default_factory=lambda: int(os.getenv("BUDGET_DEV_CODE", "40000"))
    )
    BUDGET_QA: int = field(
        default_factory=lambda: int(os.getenv("BUDGET_QA", "10000"))
    )
    BUDGET_DEVOPS: int = field(
        default_factory=lambda: int(os.getenv("BUDGET_DEVOPS", "4000"))
    )

    # Models
    MODEL_CHEAP: str = field(
        default_factory=lambda: os.getenv("MODEL_CHEAP", "claude-haiku-4-5-20251001")
    )
    MODEL_FULL: str = field(
        default_factory=lambda: os.getenv("MODEL_FULL", "claude-opus-4-6")
    )
    EMBED_MODEL: str = field(
        default_factory=lambda: os.getenv("EMBED_MODEL", "text-embedding-3-small")
    )

    @property
    def PHASE_BUDGETS(self) -> dict[str, int]:
        """Token budgets keyed by phase/budget key."""
        return {
            "ba": self.BUDGET_BA,
            "sa": self.BUDGET_SA,
            "dev_plan": self.BUDGET_DEV_PLAN,
            "dev_code": self.BUDGET_DEV_CODE,
            "qa": self.BUDGET_QA,
            "devops": self.BUDGET_DEVOPS,
        }

    @property
    def PHASE_MODELS(self) -> dict[str, str]:
        """Default model per phase."""
        return {
            "ba": self.MODEL_CHEAP,
            "sa": self.MODEL_CHEAP,
            "dev_plan": self.MODEL_CHEAP,
            "dev_code": self.MODEL_FULL,
            "qa": self.MODEL_CHEAP,
            "devops": self.MODEL_CHEAP,
        }


# Shared ChromaDB collection names
CHROMA_COLLECTIONS: list[str] = ["sdlc_artifacts", "uploaded_docs"]


def get_config() -> Config:
    """Factory to create a Config instance (useful for dependency injection)."""
    return Config()
