from collections.abc import Awaitable, Callable
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from pydantic import BaseModel

from app.agents.execution_agents.content import content_agent
from app.agents.execution_agents.design import design_agent
from app.agents.execution_agents.image import image_agent
from app.graphs.generation_graphs.context_builder import build_generation_contexts
from app.graphs.generation_graphs.generation_validation import MAX_ATTEMPTS
from app.agents.execution_agents.global_design import global_design
from app.graphs.generation_graphs.page_generation import (
    dispatch_pages,
    run_leaf,
    collect_pages,
    validate_site,
)
from app.graphs.state import WebsiteBuilderState

GENERATION_WORKERS = ("content", "design", "image")
GenerationAgent = Callable[[dict[str, Any]], Awaitable[BaseModel]]

AGENT_REGISTRY: dict[str, GenerationAgent] = {
    "content": content_agent,
    "design": design_agent,
    "image": image_agent,
}


def dispatch_generation_agents(state: WebsiteBuilderState) -> list[Send]:
    """An absent pending list starts all workers. An empty list starts none."""
    pending = state.get("pending_generation_workers", list(GENERATION_WORKERS))
    if not pending:
        return []
    if set(pending).difference(GENERATION_WORKERS) or len(set(pending)) != len(pending):
        raise ValueError("Pending generation workers must be known and unique.")
    if not state.get("business_id"):
        raise ValueError("Generation requires a business_id.")

    contexts = build_generation_contexts(state)
    attempts = state.get("generation_attempts", {})
    hashes = state.get("generation_input_hashes", {})
    tasks = []
    for name in pending:
        if attempts.get(name, 0) >= MAX_ATTEMPTS:
            continue
        error = state.get("generation_errors", {}).get(name)
        if error:
            contexts[name] = {**contexts[name], "previous_error": error}
        payload: WebsiteBuilderState = {
            "business_id": state["business_id"],
            "generation_worker_name": name,
            "generation_context": contexts[name],
            "generation_attempts": {name: attempts.get(name, 0)},
        }
        if name in hashes:
            payload["input_hash"] = hashes[name]
        tasks.append(Send("generation_worker", payload))
    return tasks


async def generation_worker(state: WebsiteBuilderState) -> WebsiteBuilderState:
    """Return only this worker's updates. Never put provider error bodies in state."""
    name = state["generation_worker_name"]
    attempt = state.get("generation_attempts", {}).get(name, 0) + 1
    update: WebsiteBuilderState = {"generation_attempts": {name: attempt}}
    agent = AGENT_REGISTRY.get(name)
    if agent is None:
        update["generation_errors"] = {name: "Generation agent is not registered."}
        return update

    try:
        result = await agent(state["generation_context"])
        if not isinstance(result, BaseModel):
            raise TypeError("Expected a structured Pydantic response.")
        data = result.model_dump(mode="json")
    except Exception as exc:
        update["generation_errors"] = {
            name: f"Generation failed ({type(exc).__name__})."
        }
        return update

    update["generation_results"] = {name: data}
    update["generation_errors"] = {name: None}
    return update


def collect_generation_results(state: WebsiteBuilderState) -> WebsiteBuilderState:
    """Run once after the parallel step. Only successful outputs count as ready."""
    results = state.get("generation_results", {})
    errors = state.get("generation_errors", {})
    pending = [
        name
        for name in GENERATION_WORKERS
        if name not in results or errors.get(name) is not None
    ]
    return {"pending_generation_workers": pending}


def _route_generation(state: WebsiteBuilderState) -> list[Send] | str:
    return dispatch_generation_agents(state) or "collect_generation_results"


def _generation_builder():
    """Compile one generation round. Inherit checkpointing from the parent graph."""
    graph = StateGraph(WebsiteBuilderState)
    graph.add_node("generation_worker", generation_worker)
    graph.add_node("collect_generation_results", collect_generation_results)
    graph.add_conditional_edges(
        START, _route_generation, ["generation_worker", "collect_generation_results"]
    )
    graph.add_edge("generation_worker", "collect_generation_results")
    return graph


def build_generation_round():
    """Single batch for isolated worker tests."""
    graph = _generation_builder()
    graph.add_edge("collect_generation_results", END)
    return graph.compile()


async def page_worker(state: WebsiteBuilderState):
    return await run_leaf(state, AGENT_REGISTRY)


def _after_validation(state: WebsiteBuilderState):
    return dispatch_pages(state) if state["pending_page_tasks"] else END


def build_generation_graph():
    """The manager's checkpointed generation subgraph. The parent owns render and QA."""
    graph = StateGraph(WebsiteBuilderState)
    graph.add_node("global_design", global_design)
    graph.add_node("page_worker", page_worker)
    graph.add_node("collect_pages", collect_pages)
    graph.add_node("validate_generation_outputs", validate_site)
    graph.add_edge(START, "global_design")
    graph.add_conditional_edges(
        "global_design", dispatch_pages, ["page_worker", "collect_pages"]
    )
    graph.add_edge("page_worker", "collect_pages")
    graph.add_edge("collect_pages", "validate_generation_outputs")
    graph.add_conditional_edges(
        "validate_generation_outputs", _after_validation, ["page_worker", END]
    )
    return graph.compile()
