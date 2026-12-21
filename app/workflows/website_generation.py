
from langgraph.types import Send

from app.workflows.context_builder import (
    build_generation_contexts,
)


GENERATION_WORKERS = [
    "content",
    "design",
    "image",
]


def dispatch_generation_agents(state):
    """
    Dispatch Content, Design and Image Agents concurrently.
    """

    contexts = build_generation_contexts(state)

    return [
        Send(
            "generation_worker",
            {
                "generation_worker_name": worker_name,
                "generation_context": contexts[worker_name],
            },
        )
        for worker_name in GENERATION_WORKERS
    ]

from app.agents.execution_agents.content import content_agent
from app.agents.execution_agents.design import design_agent
from app.agents.execution_agents.image import image_agent


AGENT_REGISTRY = {
    "content": content_agent,
    "design": design_agent,
    "image": image_agent,
}


async def generation_worker(state):
    """
    Execute the requested specialized generation agent.
    """

    worker_name = state["generation_worker_name"]
    context = state["generation_context"]

    agent = AGENT_REGISTRY.get(worker_name)

    if agent is None:
        raise ValueError(
            f"Unknown generation agent: {worker_name}"
        )

    result = await agent(context)

    return {
        "generation_results": {
            worker_name: result
        }
    }
