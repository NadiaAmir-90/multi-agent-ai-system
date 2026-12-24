"""Bridge the web session to a single durable LangGraph thread per project."""

from contextlib import asynccontextmanager
from langgraph.types import Command
from app.graphs.execution_graphs.plan import track


@asynccontextmanager
async def repository():
    from app.database.agent_result_repository import agent_result_repository as repo

    await repo.open()
    try:
        await repo.initialize()
        yield repo
    finally:
        await repo.close()


@asynccontextmanager
async def saved_graph():
    """Use a fresh saver connection after an arbitrarily long human pause."""
    from app.graphs.execution_graphs.manager import create_website_builder

    graph, context = await create_website_builder()
    try:
        yield graph
    finally:
        await context.__aexit__(None, None, None)


@asynccontextmanager
async def connect(live):
    if not live:
        yield None
        return
    async with repository(), saved_graph() as graph:
        yield graph


PHASES = {
    "analysis": "Researching audience, competitors and SEO",
    "evaluate_workers": "Preparing brand guidelines",
    "brand_guidelines": "Preparing your review",
    "brand_approval": "Planning your pages",
    "wireframe": "Planning the shared design system",
    "global_design": "Creating page content, layouts and image plans",
    "website_generation": "Selecting photos and rendering pages",
    "render_site": "Checking pages and links",
}


def thread_id(pid):
    return "studio-" + pid


async def run_live(graph, project, brief, action, progress):
    pid = project["id"]
    config = {"configurable": {"thread_id": thread_id(pid)}, "recursion_limit": 75}
    value = {"business_information": brief.information(), "business_id": pid}
    if action == "resume":
        from app.graphs.execution_graphs.manager import resume_build

        snap = await graph.aget_state(config)
        if snap.values:
            return await resume_build(graph, config, pid)
    if action in ("approve", "revise"):
        value = Command(
            resume={
                "approved": action == "approve",
                "feedback": project.get("_feedback"),
            }
        )
    async for namespace, update in graph.astream(
        value, config=config, stream_mode="updates", subgraphs=True
    ):
        if namespace and "global_design" not in update:
            continue
        for node, delta in update.items():
            if node == "__interrupt__":
                continue
            track(project, node, delta or {})
            if node == "brand_approval" and not delta["brand_approved"]:
                await progress("Revising the brand")
            elif node == "evaluate_workers" and delta.get("pending_workers"):
                await progress("Retrying incomplete analysis")
            elif node in PHASES:
                await progress(PHASES[node])
            elif node == "analysis_worker":
                await progress("Researching audience, competitors and SEO")
    snapshot = await graph.aget_state(config)
    result = dict(snapshot.values)
    result["__interrupt__"] = [i for t in snapshot.tasks for i in t.interrupts]
    return result
