"""LangGraph state machine wiring all SDLC agents.

Builds a compiled graph with nodes for each agent, error handling,
and phase transition logic. Exports build_graph() and run_pipeline().
"""
from __future__ import annotations

import asyncio
import logging
import traceback
from typing import Any, AsyncIterator, Optional

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from agents.ba_agent import BAAgent
from agents.dev_agent import DevAgent
from agents.devops_agent import DevOpsAgent
from agents.qa_agent import QAAgent
from agents.sa_agent import SAAgent
from config import Config
from llm.router import LLMRouter
from memory.rag import PodMemory
from models.state import Phase, PodState

logger = logging.getLogger(__name__)


def _make_ba_node(memory: PodMemory, router: LLMRouter, config: Config):
    """Create the BA agent node function."""
    agent = BAAgent(memory=memory, router=router, config=config)

    def ba_node(state: PodState) -> PodState:
        try:
            return agent.run(state)
        except Exception as exc:
            logger.exception("BA node failed")
            state["errors"].append(f"BA node exception: {exc}")
            state["phase_status"][Phase.BA.value] = "failed"
            state["logs"].append(f"[ERROR] BA node: {traceback.format_exc()}")
            return state

    return ba_node


def _make_sa_node(memory: PodMemory, router: LLMRouter, config: Config):
    """Create the SA agent node function."""
    agent = SAAgent(memory=memory, router=router, config=config)

    def sa_node(state: PodState) -> PodState:
        try:
            return agent.run(state)
        except Exception as exc:
            logger.exception("SA node failed")
            state["errors"].append(f"SA node exception: {exc}")
            state["phase_status"][Phase.SA.value] = "failed"
            state["logs"].append(f"[ERROR] SA node: {traceback.format_exc()}")
            return state

    return sa_node


def _make_dev_node(memory: PodMemory, router: LLMRouter, config: Config):
    """Create the Dev agent node function."""
    agent = DevAgent(memory=memory, router=router, config=config)

    def dev_node(state: PodState) -> PodState:
        try:
            return agent.run(state)
        except Exception as exc:
            logger.exception("Dev node failed")
            state["errors"].append(f"Dev node exception: {exc}")
            state["phase_status"][Phase.DEV.value] = "failed"
            state["logs"].append(f"[ERROR] Dev node: {traceback.format_exc()}")
            return state

    return dev_node


def _make_qa_node(memory: PodMemory, router: LLMRouter, config: Config):
    """Create the QA agent node function."""
    agent = QAAgent(memory=memory, router=router, config=config)

    def qa_node(state: PodState) -> PodState:
        try:
            return agent.run(state)
        except Exception as exc:
            logger.exception("QA node failed")
            state["errors"].append(f"QA node exception: {exc}")
            state["phase_status"][Phase.QA.value] = "failed"
            state["logs"].append(f"[ERROR] QA node: {traceback.format_exc()}")
            return state

    return qa_node


def _make_devops_node(memory: PodMemory, router: LLMRouter, config: Config):
    """Create the DevOps agent node function."""
    agent = DevOpsAgent(memory=memory, router=router, config=config)

    def devops_node(state: PodState) -> PodState:
        try:
            return agent.run(state)
        except Exception as exc:
            logger.exception("DevOps node failed")
            state["errors"].append(f"DevOps node exception: {exc}")
            state["phase_status"][Phase.DEVOPS.value] = "failed"
            state["logs"].append(f"[ERROR] DevOps node: {traceback.format_exc()}")
            return state

    return devops_node


def _error_handler(state: PodState) -> PodState:
    """Handle errors by setting the phase to FAILED."""
    state["phase"] = Phase.FAILED.value
    error_count = len(state.get("errors", []))
    state["logs"].append(
        f"[ERROR_HANDLER] Pipeline failed with {error_count} error(s). "
        f"Last error: {state['errors'][-1] if state['errors'] else 'unknown'}"
    )
    logger.error(
        "Pipeline error handler invoked: %d errors", error_count
    )
    return state


def _should_continue_after(phase: str):
    """Create a conditional edge function that checks if a phase succeeded."""

    def check(state: PodState) -> str:
        status = state.get("phase_status", {}).get(phase, "pending")
        if status == "failed":
            logger.warning("Phase '%s' failed — routing to error_handler", phase)
            return "error_handler"
        return "continue"

    return check


def build_graph(
    memory: PodMemory,
    router: LLMRouter,
    config: Config,
) -> Any:
    """Build and compile the LangGraph state machine.

    Nodes: ba -> sa -> dev -> qa -> devops
    Each node transitions to error_handler on failure.
    Uses MemorySaver checkpointer for state persistence across Streamlit reruns.

    Args:
        memory: ChromaDB RAG memory instance.
        router: LLM router instance.
        config: Application configuration.

    Returns:
        Compiled LangGraph StateGraph.
    """
    # Create the state graph
    workflow = StateGraph(dict)

    # Add nodes
    workflow.add_node("ba", _make_ba_node(memory, router, config))
    workflow.add_node("sa", _make_sa_node(memory, router, config))
    workflow.add_node("dev", _make_dev_node(memory, router, config))
    workflow.add_node("qa", _make_qa_node(memory, router, config))
    workflow.add_node("devops", _make_devops_node(memory, router, config))
    workflow.add_node("error_handler", _error_handler)

    # Set entry point
    workflow.set_entry_point("ba")

    # Add conditional edges: each phase checks for failure before proceeding
    workflow.add_conditional_edges(
        "ba",
        _should_continue_after(Phase.BA.value),
        {
            "continue": "sa",
            "error_handler": "error_handler",
        },
    )

    workflow.add_conditional_edges(
        "sa",
        _should_continue_after(Phase.SA.value),
        {
            "continue": "dev",
            "error_handler": "error_handler",
        },
    )

    workflow.add_conditional_edges(
        "dev",
        _should_continue_after(Phase.DEV.value),
        {
            "continue": "qa",
            "error_handler": "error_handler",
        },
    )

    workflow.add_conditional_edges(
        "qa",
        _should_continue_after(Phase.QA.value),
        {
            "continue": "devops",
            "error_handler": "error_handler",
        },
    )

    # DevOps is the last phase — go to END or error_handler
    workflow.add_conditional_edges(
        "devops",
        _should_continue_after(Phase.DEVOPS.value),
        {
            "continue": END,
            "error_handler": "error_handler",
        },
    )

    # Error handler always ends
    workflow.add_edge("error_handler", END)

    # Compile with checkpointer
    checkpointer = MemorySaver()
    compiled = workflow.compile(checkpointer=checkpointer)

    logger.info("LangGraph pipeline compiled successfully")
    return compiled


async def run_pipeline(
    state: PodState,
    config: Optional[Config] = None,
) -> AsyncIterator[PodState]:
    """Run the full SDLC pipeline as an async generator.

    Yields the updated state after each node completes, allowing
    Streamlit to update the UI incrementally.

    Args:
        state: Initial PodState with requirement populated.
        config: Optional Config instance.

    Yields:
        Updated PodState after each pipeline node completes.
    """
    if config is None:
        config = Config()

    # Initialise shared dependencies
    memory = PodMemory(project_id=state["project_id"], config=config)
    router = LLMRouter(config=config)

    # Build the graph
    graph = build_graph(memory=memory, router=router, config=config)

    # Configuration for the graph invocation
    graph_config = {
        "configurable": {
            "thread_id": state["project_id"],
        }
    }

    # Set initial phase
    state["phase"] = Phase.INIT.value
    state["logs"].append("[ORCHESTRATOR] Pipeline starting")

    # Track which phases to watch
    phases_in_order = [
        Phase.BA.value,
        Phase.SA.value,
        Phase.DEV.value,
        Phase.QA.value,
        Phase.DEVOPS.value,
    ]

    # Run the graph and yield after each step
    logger.info("Starting pipeline for project: %s", state["project_id"])

    try:
        # Use stream to get updates after each node
        last_state = dict(state)

        for event in graph.stream(dict(state), config=graph_config):
            # event is a dict with the node name as key and output as value
            for node_name, node_output in event.items():
                if isinstance(node_output, dict):
                    # Merge node output into the running state
                    last_state.update(node_output)

                    logger.info(
                        "Node '%s' completed. Phase: %s",
                        node_name,
                        last_state.get("phase", "unknown"),
                    )

                    # Yield the updated state
                    yield dict(last_state)

        # Mark pipeline as complete if not failed
        if last_state.get("phase") != Phase.FAILED.value:
            last_state["phase"] = Phase.COMPLETE.value
            last_state["logs"].append("[ORCHESTRATOR] Pipeline completed successfully")

            # Generate final usage report
            usage = router.usage_report()
            last_state["logs"].append(
                f"[ORCHESTRATOR] Total tokens: {usage['total_tokens']}, "
                f"Estimated cost: ${usage['total_cost_usd']:.4f}"
            )

        yield dict(last_state)

    except Exception as exc:
        logger.exception("Pipeline execution error")
        state["phase"] = Phase.FAILED.value
        state["errors"].append(f"Pipeline execution error: {exc}")
        state["logs"].append(f"[ORCHESTRATOR] Fatal error: {exc}")
        yield dict(state)


def run_pipeline_sync(state: PodState, config: Optional[Config] = None) -> list[PodState]:
    """Synchronous wrapper for run_pipeline.

    Collects all yielded states into a list.

    Args:
        state: Initial PodState.
        config: Optional Config instance.

    Returns:
        List of all intermediate + final PodState snapshots.
    """
    async def _collect() -> list[PodState]:
        results: list[PodState] = []
        async for updated_state in run_pipeline(state, config):
            results.append(updated_state)
        return results

    return asyncio.run(_collect())
