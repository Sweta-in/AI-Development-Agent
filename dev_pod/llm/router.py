"""LLM Router with token-budget enforcement, streaming, and cost tracking.

Handles all interactions with the Anthropic API, enforcing per-phase
token budgets and providing usage reporting.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from typing import Callable, Optional

import anthropic

from config import Config

logger = logging.getLogger(__name__)


class BudgetExceededError(Exception):
    """Raised when a phase's token budget is exhausted."""

    def __init__(self, budget_key: str, used: int, limit: int) -> None:
        self.budget_key = budget_key
        self.used = used
        self.limit = limit
        super().__init__(
            f"Token budget exceeded for '{budget_key}': "
            f"used {used} / limit {limit}"
        )


class LLMRouter:
    """Routes LLM calls through the Anthropic API with budget tracking."""

    # Rough cost per 1K tokens (input/output blended) in USD
    _COST_PER_1K: dict[str, float] = {
        "claude-haiku-4-5-20251001": 0.001,
        "claude-opus-4-6": 0.015,
    }
    _DEFAULT_COST_PER_1K: float = 0.005

    def __init__(self, config: Config) -> None:
        if not config.ANTHROPIC_API_KEY:
            raise ValueError(
                "ANTHROPIC_API_KEY is required. Set it in your .env file."
            )
        self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.config = config
        self.usage: dict[str, int] = defaultdict(int)
        self.budgets: dict[str, int] = dict(config.PHASE_BUDGETS)

    def call(
        self,
        system: str,
        user: str,
        budget_key: str,
        model: Optional[str] = None,
        max_tokens: int = 4096,
        expect_json: bool = False,
        stream_callback: Optional[Callable[[str], None]] = None,
    ) -> str:
        """Make an LLM call with budget enforcement and optional streaming.

        Args:
            system: System prompt.
            user: User prompt.
            budget_key: Key for budget tracking (e.g. "ba", "dev_code").
            model: Model to use. Defaults to phase model from config.
            max_tokens: Maximum tokens in the response.
            expect_json: If True, append JSON reminder to system prompt.
            stream_callback: If provided, called per streaming chunk.

        Returns:
            Full response text.

        Raises:
            BudgetExceededError: If the phase budget is exceeded.
        """
        # Resolve model
        if model is None:
            model = self.config.PHASE_MODELS.get(budget_key, self.config.MODEL_CHEAP)

        # Check budget before calling
        budget_limit = self.budgets.get(budget_key, 999_999)
        if self.usage[budget_key] >= budget_limit:
            raise BudgetExceededError(budget_key, self.usage[budget_key], budget_limit)

        # Append JSON reminder if needed
        effective_system = system
        if expect_json:
            effective_system += (
                "\n\nREMINDER: Output ONLY valid JSON. "
                "No markdown fences (```), no preamble text, no trailing text. "
                "Start with { and end with }."
            )

        logger.info(
            "LLM call: model=%s, budget_key=%s, used=%d/%d, max_tokens=%d",
            model,
            budget_key,
            self.usage[budget_key],
            budget_limit,
            max_tokens,
        )

        # Calculate remaining budget for max_tokens cap
        remaining = budget_limit - self.usage[budget_key]
        effective_max_tokens = min(max_tokens, remaining)
        if effective_max_tokens <= 0:
            raise BudgetExceededError(budget_key, self.usage[budget_key], budget_limit)

        if stream_callback is not None:
            return self._call_streaming(
                effective_system, user, model, effective_max_tokens,
                budget_key, stream_callback,
            )
        else:
            return self._call_non_streaming(
                effective_system, user, model, effective_max_tokens, budget_key,
            )

    def _call_non_streaming(
        self,
        system: str,
        user: str,
        model: str,
        max_tokens: int,
        budget_key: str,
    ) -> str:
        """Make a non-streaming API call."""
        response = self.client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )

        # Track usage
        input_tokens = response.usage.input_tokens
        output_tokens = response.usage.output_tokens
        total_tokens = input_tokens + output_tokens
        self.usage[budget_key] += total_tokens

        logger.info(
            "LLM response: budget_key=%s, input=%d, output=%d, total=%d, cumulative=%d/%d",
            budget_key, input_tokens, output_tokens, total_tokens,
            self.usage[budget_key], self.budgets.get(budget_key, 999_999),
        )

        # Extract text
        result = ""
        for block in response.content:
            if hasattr(block, "text"):
                result += block.text
        return result

    def _call_streaming(
        self,
        system: str,
        user: str,
        model: str,
        max_tokens: int,
        budget_key: str,
        callback: Callable[[str], None],
    ) -> str:
        """Make a streaming API call, invoking callback per chunk."""
        full_response = ""
        input_tokens = 0
        output_tokens = 0

        with self.client.messages.stream(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        ) as stream:
            for text in stream.text_stream:
                full_response += text
                callback(text)

            # Get final message for token counts
            final_message = stream.get_final_message()
            input_tokens = final_message.usage.input_tokens
            output_tokens = final_message.usage.output_tokens

        total_tokens = input_tokens + output_tokens
        self.usage[budget_key] += total_tokens

        logger.info(
            "LLM streaming response: budget_key=%s, input=%d, output=%d, "
            "total=%d, cumulative=%d/%d",
            budget_key, input_tokens, output_tokens, total_tokens,
            self.usage[budget_key], self.budgets.get(budget_key, 999_999),
        )

        return full_response

    def remaining_budget(self, key: str) -> int:
        """Return remaining token budget for a given key."""
        limit = self.budgets.get(key, 999_999)
        return max(0, limit - self.usage[key])

    def total_cost_estimate(self) -> float:
        """Rough USD cost estimate based on usage and model pricing."""
        total = 0.0
        for key, tokens in self.usage.items():
            model = self.config.PHASE_MODELS.get(key, self.config.MODEL_CHEAP)
            cost_per_1k = self._COST_PER_1K.get(model, self._DEFAULT_COST_PER_1K)
            total += (tokens / 1000.0) * cost_per_1k
        return round(total, 4)

    def usage_report(self) -> dict:
        """Generate a full usage report with per-phase breakdown."""
        report: dict = {
            "phases": {},
            "total_tokens": 0,
            "total_cost_usd": self.total_cost_estimate(),
        }
        for key in self.budgets:
            used = self.usage.get(key, 0)
            limit = self.budgets[key]
            report["phases"][key] = {
                "used": used,
                "limit": limit,
                "remaining": max(0, limit - used),
                "utilisation_pct": round((used / limit) * 100, 1) if limit > 0 else 0,
            }
            report["total_tokens"] += used
        return report
