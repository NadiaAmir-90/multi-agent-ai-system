"""Bridge the web session to a single durable LangGraph thread per project."""

import asyncio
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


async def dispatch(job, action, *, graph=None, brief=None, progress=None, request=None, doc=None):
    """Select the workflow only after the service reserves the project revision."""
    if action == "edit":
        if job["status"] != "ready" or not doc or not request or request.revision != job["revision"]:
            raise ValueError("Editing requires a current checked revision.")
        from app.graphs.edit_graphs.edit import edit_graph

        return await edit_graph.ainvoke(dict(job=job, doc=doc, request=request))

    if action not in {"start", "clarify", "approve", "revise", "resume"} or brief is None:
        raise ValueError("Invalid build action.")
    if job["mode"] == "live":
        return await run_live(graph, job, brief, action, progress)

    from app.web import demo

    if action == "approve" or (action == "resume" and job.get("_approved")):
        return await asyncio.to_thread(demo.build, job["id"], brief, job["brand"])
    return {
        "__interrupt__": True,
        "brand_guidelines": demo.draft(brief, job.get("_feedback") or "", job.get("brand")),
    }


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
                "business_information": brief.information(),
            }
        )
    last_progress = 0.0
    async for namespace, update in graph.astream(
        value, config=config, stream_mode="updates", subgraphs=True
    ):
        if namespace and not {"global_design", "page_worker"}.intersection(update):
            continue
        for node, delta in update.items():
            if node == "__interrupt__":
                continue
            track(project, node, delta or {})
            if node == "brand_approval" and not delta["brand_approved"]:
                await progress("Revising the brand")
            elif node == "evaluate_workers" and delta.get("pending_workers"):
                await progress("Retrying incomplete analysis")
            elif node == "page_worker":
                rows = project["page_tasks"]
                completed = sum(r["status"] == "done" for r in rows.values())
                now = asyncio.get_running_loop().time()
                if now - last_progress >= 0.25 or completed == len(rows):
                    await progress(f"Page tasks completed: {completed}/{len(rows)}")
                    last_progress = now
            elif node in PHASES:
                await progress(PHASES[node])
            elif node == "analysis_worker":
                await progress("Researching audience, competitors and SEO")
    snapshot = await graph.aget_state(config)
    result = dict(snapshot.values)
    result["__interrupt__"] = [i for t in snapshot.tasks for i in t.interrupts]
    return result
