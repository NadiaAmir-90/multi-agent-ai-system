"""A public progress view of the manager's dependency graph.

The LangGraph checkpoint remains the authority for what may execute.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    agent: str
    label: str
    depends_on: tuple[str, ...] = ()


TASKS = (
    Task("niche", "Niche research"),
    Task("audience", "Audience", ("niche",)),
    Task("competitor", "Competitors", ("niche",)),
    Task("seo", "SEO", ("niche",)),
    Task("brand", "Brand guidelines", ("audience", "competitor", "seo")),
    Task("human", "Your approval", ("brand",)),
    Task("wireframe", "Page wireframes", ("human",)),
    Task("global_design", "Shared design system", ("wireframe",)),
    Task("content", "Website copy", ("global_design",)),
    Task("design", "Design", ("global_design",)),
    Task("image", "Image plan", ("global_design",)),
    Task("render", "Source photos and render HTML", ("content", "design", "image")),
    Task("qa", "Quality checks", ("render",)),
)
DEMO = (
    Task("brand", "Template brand"),
    Task("human", "Your approval", ("brand",)),
    Task("render", "Template pages", ("human",)),
    Task("qa", "Quality checks", ("render",)),
)


def plan(job):
    tasks = TASKS if job["mode"] == "live" else DEMO
    done = set(job.get("_done", []))
    rows = []
    for task in tasks:
        status = "pending"
        if task.agent in done:
            status = "done"
        elif task.agent in job.get("_failed", []):
            status = "failed"
        elif done.issuperset(task.depends_on):
            if job["status"] == "error":
                status = "blocked"
            else:
                status = "waiting" if task.agent == "human" else "active"
        rows.append(
            dict(
                agent=task.agent,
                label=task.label,
                depends_on=task.depends_on,
                status=status,
            )
        )
    return rows


def track(job, node, update):
    done = set(job.get("_done", []))
    if node == "analysis":
        done.add("niche")
    if node in ("analysis", "analysis_worker"):
        done.update(
            k
            for k, v in update.get("worker_results", {}).items()
            if v["status"] == "success"
        )
    if node == "brand_guidelines":
        done.add("brand")
    if node == "brand_approval":
        if update["brand_approved"]:
            done.add("human")
        else:
            done.discard("brand")
    if node == "wireframe":
        done.add("wireframe")
    if node == "global_design" or update.get("global_design_system"):
        done.add("global_design")
    if node == "website_generation":
        done.update(
            k
            for k in update.get("generation_results", {})
            if not update.get("generation_errors", {}).get(k)
        )
    if node == "render_site":
        done.add("render")
    job["_done"] = sorted(done)
