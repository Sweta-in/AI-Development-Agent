"""Business Analyst agent — generates user stories from requirements.

Decomposes a plain-English requirement into well-structured user stories
using RAG context from uploaded documents and prior artifacts.
"""
from __future__ import annotations

import logging

from agents.base_agent import BaseAgent
from llm.prompts import SYSTEM_BA
from models.schemas import BAOutput
from models.state import Phase, PodState

logger = logging.getLogger(__name__)


class BAAgent(BaseAgent):
    """Business Analyst agent that generates user stories."""

    agent_name: str = "BusinessAnalyst"

    def run(self, state: PodState) -> PodState:
        """Generate user stories from the project requirement.

        Steps:
        1. Retrieve context from uploaded docs and prior artifacts.
        2. Build user prompt with requirement + context.
        3. Call LLM to generate structured user stories.
        4. Parse into BAOutput via Pydantic validation.
        5. Store each story in ChromaDB for downstream agents.
        6. Return updated state.

        Args:
            state: Current pipeline state with requirement.

        Returns:
            State updated with user_stories and logs.
        """
        state = self.log(state, "Starting user story generation")
        state["phase"] = Phase.BA.value
        state["phase_status"][Phase.BA.value] = "running"

        try:
            # Step 1: Retrieve context
            context = self.get_context(state["requirement"], k=5)
            state = self.log(state, f"Retrieved {len(context)} chars of context")

            # Step 2: Build user prompt
            user_prompt = self._build_prompt(state["requirement"], context)

            # Step 3: Call LLM
            state = self.log(state, "Calling LLM for story generation")
            response = self.router.call(
                system=SYSTEM_BA,
                user=user_prompt,
                budget_key="ba",
                model=self.config.MODEL_CHEAP,
                max_tokens=4096,
                expect_json=True,
            )

            # Step 4: Parse response
            ba_output: BAOutput = self.parse_json_response(response, BAOutput)
            state = self.log(
                state,
                f"Generated {len(ba_output.stories)} user stories",
            )

            # Step 5: Store in ChromaDB
            stories_as_dicts: list[dict] = []
            for story in ba_output.stories:
                story_dict = story.model_dump()
                stories_as_dicts.append(story_dict)

                # Store each story individually for fine-grained retrieval
                self.memory.store(
                    phase="ba",
                    artifact_type="user_story",
                    content=story.model_dump_json(),
                    metadata={
                        "story_id": story.id,
                        "title": story.title,
                        "priority": story.priority,
                        "story_points": str(story.story_points),
                    },
                )

            # Store epic summary
            self.memory.store(
                phase="ba",
                artifact_type="epic_summary",
                content=ba_output.epic_summary,
                metadata={"story_count": str(len(ba_output.stories))},
            )

            # Step 6: Update state
            state["user_stories"] = stories_as_dicts

            # Update token usage
            state["token_usage"]["ba"] = self.router.usage.get("ba", 0)
            state["phase_status"][Phase.BA.value] = "done"
            state = self.log(
                state,
                f"BA phase complete: {len(ba_output.stories)} stories, "
                f"epic: {ba_output.epic_summary[:100]}...",
            )

        except Exception as exc:
            error_msg = f"BA agent error: {exc}"
            state["errors"].append(error_msg)
            state["phase_status"][Phase.BA.value] = "failed"
            state = self.log(state, error_msg)
            logger.exception("BA agent failed")

        return state

    def _build_prompt(self, requirement: str, context: str) -> str:
        """Build the user prompt for the BA LLM call.

        Args:
            requirement: The project requirement text.
            context: Retrieved RAG context.

        Returns:
            Formatted user prompt string.
        """
        return (
            f"## Project Requirement\n\n"
            f"{requirement}\n\n"
            f"## Available Context\n\n"
            f"{context}\n\n"
            f"## Instructions\n\n"
            f"Analyze the requirement above and generate comprehensive user stories.\n"
            f"- Include stories for core functionality, edge cases, and error handling.\n"
            f"- Each story must be independently deployable and testable.\n"
            f"- Use the context to inform your understanding of the domain.\n"
            f"- Prioritize using MoSCoW (must/should/could).\n"
            f"- Estimate story points using modified Fibonacci (1, 2, 3, 5, 8, 13).\n"
            f"- Generate at least 5 stories.\n"
        )
