"""Base agent class with RAG injection, budget hooks, and JSON parsing.

All pipeline agents inherit from BaseAgent to get shared functionality
for context retrieval, logging, and structured output parsing.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Optional, Type

from pydantic import BaseModel

from config import Config
from llm.router import LLMRouter
from memory.rag import PodMemory
from models.state import PodState

logger = logging.getLogger(__name__)


class AgentOutputError(Exception):
    """Raised when an agent's LLM response cannot be parsed."""

    def __init__(self, agent_name: str, raw_response: str, parse_error: str) -> None:
        self.agent_name = agent_name
        self.raw_response = raw_response
        self.parse_error = parse_error
        super().__init__(
            f"[{agent_name}] Failed to parse LLM output: {parse_error}\n"
            f"Raw response (first 500 chars): {raw_response[:500]}"
        )


class BaseAgent:
    """Base class for all Dev Pod pipeline agents.

    Provides RAG context retrieval, structured logging, and JSON parsing
    with fallback strategies for robust LLM output handling.
    """

    agent_name: str = "BaseAgent"

    def __init__(
        self,
        memory: PodMemory,
        router: LLMRouter,
        config: Config,
    ) -> None:
        """Initialize the agent with shared dependencies.

        Args:
            memory: ChromaDB RAG memory instance.
            router: LLM router for API calls.
            config: Application configuration.
        """
        self.memory = memory
        self.router = router
        self.config = config

    def get_context(self, query: str, k: int = 5) -> str:
        """Retrieve relevant context from both ChromaDB collections.

        Queries both sdlc_artifacts and uploaded_docs collections,
        formats results as numbered context blocks.

        Args:
            query: Search query for semantic retrieval.
            k: Number of results per collection.

        Returns:
            Formatted context string with numbered blocks.
        """
        context_parts: list[str] = []

        # Retrieve from artifacts
        artifact_results = self.memory.retrieve(
            query=query,
            collection="artifacts",
            k=k,
        )
        for i, doc in enumerate(artifact_results, 1):
            # Truncate each chunk to 3000 chars for token efficiency
            truncated = doc[:3000]
            context_parts.append(f"[Context {i} - Artifact]\n{truncated}")

        # Retrieve from uploaded docs
        doc_results = self.memory.retrieve(
            query=query,
            collection="docs",
            k=k,
        )
        offset = len(artifact_results)
        for i, doc in enumerate(doc_results, offset + 1):
            truncated = doc[:3000]
            context_parts.append(f"[Context {i} - Uploaded Document]\n{truncated}")

        if not context_parts:
            return "[No relevant context found]"

        return "\n\n---\n\n".join(context_parts)

    def log(self, state: PodState, message: str) -> PodState:
        """Append a timestamped log message to the state.

        Args:
            state: Current pipeline state.
            message: Log message to append.

        Returns:
            Updated state with the new log entry.
        """
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        log_entry = f"[{timestamp}] [{self.agent_name}] {message}"

        state["logs"].append(log_entry)
        logger.info("[%s] %s", self.agent_name, message)

        return state

    def parse_json_response(
        self,
        response: str,
        schema_class: Type[BaseModel],
    ) -> BaseModel:
        """Parse an LLM response into a Pydantic model.

        Attempts multiple strategies:
        1. Direct json.loads
        2. Extract from ```json ... ``` fences
        3. Extract from ``` ... ``` fences (no language specifier)
        4. Find first { ... } block

        Args:
            response: Raw LLM response string.
            schema_class: Pydantic model class to validate against.

        Returns:
            Validated Pydantic model instance.

        Raises:
            AgentOutputError: If parsing fails after all strategies.
        """
        # Clean the response
        cleaned = response.strip()

        # Strategy 1: Direct JSON parse
        try:
            data = json.loads(cleaned)
            return schema_class.model_validate(data)
        except (json.JSONDecodeError, Exception):
            pass

        # Strategy 2: Extract from ```json ... ``` fences
        json_fence_pattern = r"```json\s*\n(.*?)\n\s*```"
        matches = re.findall(json_fence_pattern, cleaned, re.DOTALL)
        for match in matches:
            try:
                data = json.loads(match.strip())
                return schema_class.model_validate(data)
            except (json.JSONDecodeError, Exception):
                continue

        # Strategy 3: Extract from ``` ... ``` fences (no language)
        fence_pattern = r"```\s*\n(.*?)\n\s*```"
        matches = re.findall(fence_pattern, cleaned, re.DOTALL)
        for match in matches:
            try:
                data = json.loads(match.strip())
                return schema_class.model_validate(data)
            except (json.JSONDecodeError, Exception):
                continue

        # Strategy 4: Find first { ... } block (greedy)
        brace_pattern = r"\{.*\}"
        match = re.search(brace_pattern, cleaned, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group())
                return schema_class.model_validate(data)
            except (json.JSONDecodeError, Exception):
                pass

        # All strategies failed
        raise AgentOutputError(
            agent_name=self.agent_name,
            raw_response=response,
            parse_error=f"Could not parse response as {schema_class.__name__}",
        )

    def run(self, state: PodState) -> PodState:
        """Execute the agent's logic on the pipeline state.

        Must be overridden by subclasses.

        Args:
            state: Current pipeline state.

        Returns:
            Updated pipeline state.

        Raises:
            NotImplementedError: Always, unless overridden.
        """
        raise NotImplementedError(
            f"{self.agent_name}.run() must be implemented by subclass"
        )
