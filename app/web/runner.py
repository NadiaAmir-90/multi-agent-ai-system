"""Bridge the web session to a single durable LangGraph thread per project."""

from contextlib import asynccontextmanager
from langgraph.types import Command
from app.workflows.plan import track


@asynccontextmanager
async def connect(live):
    if not live:
        yield None
        return
    from app.database.agent_result_repository import agent_result_repository as repo
    from app.workflows.manager import create_website_builder

    await repo.open()
    try:
        await repo.initialize()
        graph, context = await create_website_builder()
        try:
            yield graph
        finally:
            await context.__aexit__(None, None, None)
    finally:
        await repo.close()


PHASES = {
    "analysis": "Researching audience, competitors and SEO",
    "evaluate_workers": "Preparing brand guidelines",
    "brand_guidelines": "Preparing your review",
    "brand_approval": "Planning your pages",
    "wireframe": "Creating content, layouts and image plans",
    "website_generation": "Selecting photos and rendering pages",
    "render_site": "Checking pages and links",
}


async def run_live(graph, project, brief, action, progress):
    pid = project["id"]
    config = {"configurable": {"thread_id": "studio-" + pid}, "recursion_limit": 75}
    value = {"business_information": brief.information(), "business_id": pid}
    if action == "resume":
        from app.workflows.manager import resume_build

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
    async for update in graph.astream(value, config=config, stream_mode="updates"):
        for node, delta in update.items():
            if node == "__interrupt__":
                continue
            track(project, node, delta or {})
            if node == "brand_approval" and not delta["brand_approved"]:
                progress("Revising the brand")
            elif node == "evaluate_workers" and delta.get("pending_workers"):
                progress("Retrying incomplete analysis")
            elif node in PHASES:
                progress(PHASES[node])
            elif node == "analysis_worker":
                progress("Researching audience, competitors and SEO")
    snapshot = await graph.aget_state(config)
    result = dict(snapshot.values)
    result["__interrupt__"] = [i for t in snapshot.tasks for i in t.interrupts]
    return result
