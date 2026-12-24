"""Workflow shared by Celery and the optional single-process launcher."""

import asyncio
import logging
from app.web import demo
from app.web.checks import snapshot
from app.web.store import save
from app.web.versions import remember
from app.utils.usage import project_scope
from app.web.runner import thread_id, run_live
from app.graphs.execution_graphs.plan import TASKS, DEMO
from app.graphs.execution_graphs.intake import Brief, understand
from app.graphs.execution_graphs.page_plan import read_pages
from app.graphs.generation_graphs.context_builder import to_dict

log = logging.getLogger(__name__)


def say(job, text, role="assistant"):
    job["messages"].append({"role": role, "text": text})


async def execute(job, action, graph, store):
    try:
        if job["mode"] == "live":
            async with project_scope(job["id"], thread_id(job["id"])):
                await _run(job, action, graph, store)
        else:
            await _run(job, action, graph, store)
    except Exception as exc:
        log.error("Project %s stopped (%s)", job["id"], type(exc).__name__)
        job.update(status="error", phase="Workflow or persistence error")
        say(job, "Check the database and worker, then resume.")
    finally:
        await asyncio.to_thread(save, store, job)


async def _run(job, action, graph, store):
    async def progress(phase):
        job["phase"] = phase
        await asyncio.to_thread(save, store, job)

    try:
        live = job["mode"] == "live"
        if not job.get("brief"):
            brief = await understand(job["_input"], live)
            missing = [k for k, v in brief.model_dump().items() if not v]
            if missing:
                job.update(status="clarify", phase="More information needed")
                say(
                    job,
                    "Please add "
                    + ", ".join(missing)
                    + ". Use labels such as Name: … | Niche: … | Description: …",
                )
                return
            try:
                read_pages(brief.description)
            except ValueError:
                job.update(status="clarify", phase="Check the page list")
                say(
                    job,
                    "Please resend Description with a matching page count and distinct names, for example “Description: Local restaurant. Pages: Home, Menu, Contact” (up to 20).",
                )
                return
            job["brief"] = brief.model_dump()
            say(
                job,
                f"I have {brief.name} in {brief.niche}. "
                + (
                    "I’ll run the analysis agents and prepare a brand draft."
                    if live
                    else "I’ll prepare a sample brand draft using a local template."
                ),
            )
        brief = Brief(**job["brief"])
        await progress(
            {
                "approve": "Planning your pages",
                "revise": "Revising the brand",
                "resume": "Checking saved progress",
            }.get(action, "Analyzing your business" if live else "Preparing a demo")
        )
        if live:
            result = await run_live(graph, job, brief, action, progress)
        elif action == "approve" or (action == "resume" and job.get("_approved")):
            result = await asyncio.to_thread(demo.build, job["id"], brief, job["brand"])
        else:
            result = {
                "__interrupt__": True,
                "brand_guidelines": demo.draft(
                    brief, job.get("_feedback") or "", job.get("brand")
                ),
            }
        job["_outputs"] = snapshot(result)
        job["page_tasks"] = {
            k: {
                field: row.get(field)
                for field in ("page_id", "agent_name", "attempt", "error", "errors")
            }
            for k, row in result.get("page_tasks", {}).items()
            if row.get("plan") == result.get("design_plan_key")
        }
        job["qa"] = result.get("qa_report")
        if result.get("__interrupt__"):
            brand = to_dict(result["brand_guidelines"])
            job["_done"] = [t.agent for t in TASKS[:5]] if live else ["brand"]
            same = job.get("brand") == brand
            job.update(
                status="review", phase="Brand review", brand=brand, _approved=False
            )
            say(
                job,
                ("The draft is unchanged. " if same else "")
                + "Review the brand below. Approve it to build the site or type your changes.",
            )
            return
        report = result.get("qa_report")
        if not report or not report.get("passed") or not result.get("brand_approved"):
            workers = result.get("failed_generation_workers") or result.get(
                "failed_workers"
            )
            job["_failed"] = workers or (["qa"] if report else [])
            reason = (
                "Workers failed: "
                + ", ".join(result.get("failed_page_tasks") or workers)
                if workers
                else (
                    "Website checks failed."
                    if report
                    else "The workflow stopped before rendering."
                )
            )
            job.update(status="error", phase=reason)
            say(
                job, reason + " Check your settings and the server log before retrying."
            )
            return
        job["_done"] = [t.agent for t in (TASKS if live else DEMO)]
        site = result["generated_website"]
        job["_document"] = {
            k: to_dict(result[k])
            for k in (
                "brand_guidelines",
                "wireframe",
                "generation_results",
                "global_design_system",
            )
            if k in result
        }
        job.update(
            status="ready",
            phase="Website ready",
            pages=site["pages"],
            _directory=site["directory"],
        )
        await asyncio.to_thread(remember, job, "build")
        photos = site.get("photos", {})
        count = len({photo["id"] for photo in photos.values()})
        summary = (
            f"Included {count} illustrative photo{'s' if count!=1 else ''}."
            if count
            else "No stock photos were included."
        )
        if any(photo["topic"] == "general" for photo in photos.values()):
            summary += (
                " Some photos are generic because a subject match was unavailable."
            )
        say(
            job,
            f"Your {len(site['pages'])} pages passed static checks. {summary} Explore the preview or download the site ZIP.",
        )
    except Exception as exc:
        log.error(
            "Project %s failed at %s (%s)", job["id"], job["phase"], type(exc).__name__
        )
        job.update(status="error", phase=job["phase"] + " failed")
        say(
            job,
            f"{job['phase']} ({type(exc).__name__}). Check the server configuration, model access and input length, then retry.",
        )
