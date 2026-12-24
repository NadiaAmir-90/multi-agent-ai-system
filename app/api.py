"""HTTP endpoints for Website Studio. Start with python -m app.studio."""

import asyncio
import io
import logging
import os
import time
from filelock import Timeout
import secrets
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import FileResponse
from app.database import projects
from app.web import versions, edits
from app.schemas.edit_schema import EditRequest, EditResult
from app.utils.usage import project_usage
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.web import demo
from app.web.checks import report, Report
from app.web.styles import restyle
from app.graphs.execution_graphs.plan import plan
from app.web.runner import connect
from app.web.jobs import execute, say
from app.web.store import (
    STORE,
    TOKEN,
    read,
    discard_submission,
    document,
    save,
    project_lock,
    recover_if_abandoned,
)
from app.web.contracts import (
    Message,
    Decision,
    Style,
    Rollback,
    Project,
    Session,
    Health,
    TaskInfo,
)

load_dotenv()
OUT = Path("frontend/out")
log = logging.getLogger("uvicorn.error")


def visible(job):
    if job.get("brief"):
        job = {**job, "plan": plan(job)}
    return {k: v for k, v in job.items() if not k.startswith("_")}


def session(request):
    key = request.cookies.get("studio", "")
    if not TOKEN.fullmatch(key):
        raise HTTPException(401, "Refresh the studio to start your session.")
    return key


def owned(request, pid):
    token = session(request)
    if not TOKEN.fullmatch(pid):
        raise HTTPException(404, "Unknown project")
    try:
        job = read(STORE, pid)
    except FileNotFoundError:
        raise HTTPException(404, "Unknown project") from None
    if job["_owner"] != token or job["mode"] != request.app.state.mode:
        raise HTTPException(404, "Unknown project")
    if job.get("_pending"):
        job = edits.recover(STORE, job)
    if job["status"] == "running":
        if job.get("executor") == "celery":
            job = recover_if_abandoned(STORE, job)
        elif pid not in request.app.state.tasks:
            job.update(status="error", phase="Server restarted. Resume your project.")
    return job


@asynccontextmanager
async def lifespan(app):
    mode = os.getenv("STUDIO_MODE", "demo").strip().lower()
    if mode not in ("demo", "live"):
        raise RuntimeError("Choose STUDIO_MODE=demo or live")
    STORE.mkdir(mode=0o700, exist_ok=True)
    if mode == "live":
        await asyncio.to_thread(projects.setup)
    executor = (
        os.getenv("STUDIO_EXECUTOR", "celery" if mode == "live" else "local")
        .lower()
        .strip()
    )
    if executor not in ("local", "celery"):
        raise RuntimeError("Choose STUDIO_EXECUTOR=local or celery")
    if mode == "live" and executor == "celery":
        initialized, _ = await asyncio.to_thread(projects.readiness)
        if not initialized:
            from app.database.initialize import initialize

            await asyncio.to_thread(initialize)
    app.state.executor = executor
    app.state.mode = mode
    app.state.tasks = {}
    async with connect(mode == "live" and executor == "local") as graph, local_example(
        app
    ):
        app.state.graph = graph
        try:
            yield
        finally:
            tasks = list(app.state.tasks.values())
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


@asynccontextmanager
async def local_example(app):
    from app.agents.execution_agents.website_generator import render_website
    from app.agents.execution_agents.qa import inspect_website

    with tempfile.TemporaryDirectory() as folder:
        sample = demo.template("example", demo.EXAMPLE, demo.draft(demo.EXAMPLE))
        sample["generated_website"] = render_website(
            sample, Path(folder), photo_mode="offline"
        )
        if not inspect_website(sample).passed:
            raise RuntimeError("Example failed QA")
        app.state.sample = sample["generated_website"]
        yield


app = FastAPI(
    title="Website Studio API",
    version="1.0.0",
    redoc_url=None,
    lifespan=lifespan,
    description="Call GET /api/session first in this browser. Submit a business brief, poll its project ID and use the current revision to revise or approve branding. Only checked sites can be exported.",
)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def local_ui(request: Request, call_next):
    if (
        request.method == "POST"
        and request.headers.get("sec-fetch-site") == "cross-site"
    ):
        return Response(status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/api/session", response_model=Session, tags=["Studio"])
async def start_session(request: Request, response: Response):
    """Start or reuse the browser session. Keep the returned cookie for all project calls."""
    if not TOKEN.fullmatch(request.cookies.get("studio", "")):
        response.set_cookie(
            "studio",
            secrets.token_hex(16),
            httponly=True,
            secure=os.getenv("STUDIO_SECURE_COOKIE") == "1",
            samesite="strict",
            max_age=2592000,
        )
    return {
        "mode": app.state.mode,
        "executor": app.state.executor,
        "pages": app.state.sample["pages"],
    }


@app.get("/api/health", response_model=Health, tags=["Studio"])
async def health(response: Response):
    """Check the selected executor. This does not contact any AI provider."""
    state = dict(executor=app.state.executor, mode=app.state.mode, ok=True)
    if app.state.executor == "celery":
        from app.background_tasks.queueing import probe

        state.update(await asyncio.to_thread(probe))
    if app.state.mode == "live":
        try:
            database, vector = await asyncio.to_thread(projects.readiness)
        except Exception as exc:
            log.warning("Database readiness failed (%s)", type(exc).__name__)
            database, vector = False, False
        state.update(database=database, pgvector=vector)
        state["ok"] = state["ok"] and database and (
            vector or os.getenv("STUDIO_REQUIRE_VECTOR") != "1"
        )
    if not state["ok"]:
        response.status_code = 503
    return state


def submit(job):
    """Reserve one revision and publish under the same cross-process lock."""
    from app.background_tasks.queueing import publish

    pid = job["id"]
    try:
        with project_lock(STORE, pid):
            try:
                prior = read(STORE, pid)
            except FileNotFoundError:
                prior = None
            if (prior or {"revision": 0})["revision"] != job["revision"] - 1:
                raise HTTPException(409, "Project changed. Refresh before submitting.")
            save(STORE, job)
            if job["executor"] == "local":
                return
            try:
                publish(pid, job["revision"], job["_task"])
            except Exception as exc:
                # An ambiguous publish may still deliver. The task token invalidates it.
                if prior:
                    save(STORE, prior)
                else:
                    discard_submission(STORE, job)
                log.error("Queue submission failed (%s)", type(exc).__name__)
                raise HTTPException(
                    503,
                    "Queue unavailable. Check Redis and start the studio worker, then retry.",
                ) from None
    except Timeout:
        raise HTTPException(409, "A task is already updating this project.") from None


async def run_local(job, action):
    try:
        await execute(job, action, app.state.graph, STORE)
    finally:
        app.state.tasks.pop(job["id"], None)


async def launch(job, action):
    job["_failed"] = []
    job.pop("_outputs", None)
    if action == "revise":
        job["_done"] = [x for x in job.get("_done", []) if x != "brand"]
    if action == "approve":
        job["_done"] = [*job.get("_done", []), "human"]
    if action == "resume" and job.get("phase") == "Queue wait expired":
        action = job["_action"]
    queued = app.state.executor == "celery"
    job.update(
        status="running",
        phase="Waiting for a Celery worker" if queued else "Reading your message",
        revision=job["revision"] + 1,
        executor=app.state.executor,
        _submitted=time.time(),
        _started=None,
        _action=action,
        _task=secrets.token_hex(16),
    )
    await asyncio.to_thread(submit, job)
    if not queued:
        app.state.tasks[job["id"]] = asyncio.create_task(run_local(job, action))
    return visible(job)


@app.post("/api/projects", status_code=202, response_model=Project, tags=["Build"])
async def create(request: Request, data: Message):
    """Queue a build from one business prompt. Poll GET /api/projects/{pid} with the returned id."""
    job = dict(
        id=secrets.token_hex(16),
        _owner=session(request),
        mode=app.state.mode,
        messages=[],
        revision=0,
        _input=[data.text],
    )
    say(job, data.text, "user")
    return await launch(job, "start")


@app.get("/api/projects/{pid}", response_model=Project, tags=["Build"])
def status(request: Request, pid: str):
    """Read the chat, progress, approval request, quality report and available pages."""
    return visible(owned(request, pid))


@app.get("/api/projects/{pid}/agents", response_model=Report, tags=["Build"])
async def inspect_agents(request: Request, pid: str):
    """Inspect saved outputs and structural checks. Verify facts separately."""
    job = await asyncio.to_thread(owned, request, pid)
    if job["status"] == "running":
        raise HTTPException(409, "Wait for the current step to finish.")
    return await asyncio.to_thread(report, job)


@app.get("/api/projects/{pid}/task", response_model=TaskInfo, tags=["Build"])
async def task(request: Request, pid: str):
    """Read queue progress for this browser's current build step only."""
    job = await asyncio.to_thread(owned, request, pid)
    result = dict(
        status=job["status"],
        phase=job["phase"],
        revision=job["revision"],
        executor=job.get("executor", "local"),
        submitted=job.get("_submitted"),
        started=job.get("_started"),
    )
    if job.get("executor") == "celery":
        from app.background_tasks.queueing import task_state

        result["celery_state"] = await asyncio.to_thread(task_state, job["_task"])
    return result


@app.post(
    "/api/projects/{pid}/reply", status_code=202, response_model=Project, tags=["Build"]
)
async def reply(request: Request, pid: str, data: Decision):
    """Continue a clarification, revise or approve the current draft, or resume after failure."""
    job = await asyncio.to_thread(owned, request, pid)
    allowed = {
        "review": ["approve", "revise"],
        "clarify": ["clarify"],
        "error": ["resume"],
    }
    if data.revision != job["revision"] or data.action not in allowed.get(
        job["status"], []
    ):
        raise HTTPException(409, "This step has already changed. Refresh the project.")
    if data.action in ("revise", "clarify") and not data.text:
        raise HTTPException(422, "Enter your response.")
    if data.action == "clarify":
        job["_input"].append(data.text)
    if data.action == "revise":
        from app.graphs.execution_graphs.page_plan import revised_description

        try:
            description = revised_description(job["brief"]["description"], data.text)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if len(description) > 4000:
            raise HTTPException(422, "Shorten the page list or description.")
        job["brief"]["description"] = description
    if data.action in ("revise", "approve"):
        job["_approved"] = data.action == "approve"
        job["_feedback"] = data.text if data.action == "revise" else None
    say(
        job,
        {"approve": "Approve and build", "resume": "Resume build"}.get(
            data.action, data.text
        ),
        "user",
    )
    return await launch(job, data.action)


@app.post("/api/projects/{pid}/edit", response_model=EditResult, tags=["Website"])
async def edit(request: Request, pid: str, data: EditRequest, response: Response):
    job = await asyncio.to_thread(owned, request, pid)
    result = await edits.submit(app, STORE, job, data)
    if result.outcome == "pending":
        response.status_code = 202
    return result


@app.post("/api/projects/{pid}/style", response_model=Project, tags=["Website"])
def style(request: Request, pid: str, data: Style):
    """Edit a registered text element on an approved site and run QA again."""
    job = owned(request, pid)
    if (
        job["status"] != "ready"
        or job["revision"] != data.revision
        or job.get("_pending")
    ):
        raise HTTPException(409, "Refresh your project before editing.")
    doc = document(STORE, job)
    try:
        restyle(job, doc, data.target, data.text)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if owned(request, pid)["revision"] != data.revision:
        raise HTTPException(
            409, "An edit was saved in another tab. Refresh to continue."
        )
    job["revision"] += 1
    job["_document"] = doc
    job["_last_target"] = data.target
    job.pop("edit", None)
    say(job, f"{data.target} · {data.text}", "user")
    scope = " on all pages" if data.target.startswith("site-") else ""
    say(job, f"Updated {data.target}{scope}. Check the preview and export when ready.")
    try:
        with project_lock(STORE, pid):
            current = read(STORE, pid)
            if (
                current["revision"] != data.revision
                or current.get("_pending")
                or current.get("_requests") != job.get("_requests")
            ):
                raise HTTPException(409, "Refresh before editing.")
            from app.database.memory import record_decision

            record_decision(job, job["revision"], "style", data.target)
            versions.remember(job, "style " + data.target)
            save(STORE, job, expected=data.revision)
    except Timeout:
        raise HTTPException(409, "Another change is being saved.") from None
    return visible(job)


@app.get("/api/projects/{pid}/usage", tags=["Build"])
def usage(request: Request, pid: str):
    job = owned(request, pid)
    if job["mode"] == "demo":
        return {"summary": {}, "calls": []}
    return project_usage(pid)


@app.get("/api/projects/{pid}/versions", tags=["Website"])
def version_history(request: Request, pid: str):
    return versions.history(owned(request, pid))


@app.post("/api/projects/{pid}/rollback", response_model=Project, tags=["Website"])
def rollback(request: Request, pid: str, data: Rollback):
    owned(request, pid)
    try:
        with project_lock(STORE, pid):
            job = owned(request, pid)
            if (
                job["status"] != "ready"
                or job["revision"] != data.revision
                or job.get("_pending")
            ):
                raise HTTPException(409, "Refresh before restoring a version.")
            versions.restore(job, data.target_revision)
            say(job, f"Restored revision {data.target_revision}.")
            save(STORE, job, expected=data.revision)
            return visible(job)
    except Timeout:
        raise HTTPException(409, "A change is being saved.") from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def site_info(request, pid, revision=None):
    if pid == "example":
        return app.state.sample
    job = owned(request, pid)
    if job["status"] != "ready":
        raise HTTPException(409, "Preview unavailable")
    if revision is not None and job["revision"] != revision:
        job = versions.version(job, revision)
        if not job or not job["qa"]["passed"]:
            raise HTTPException(404)
    root = Path(job["_directory"]).resolve()
    if not root.is_relative_to(Path("generated_sites").resolve()):
        raise HTTPException(404)
    return dict(directory=root, pages=job["pages"])


def files(site, metadata=False):
    root = Path(site["directory"]).resolve()
    names = [*site["pages"].values(), "assets/css/styles.css"]
    names.extend(
        p.relative_to(root).as_posix() for p in (root / "assets/images").glob("*.webp")
    )
    if metadata:
        names.extend(
            [
                "data/elements.json",
                "data/website.json",
                "data/photos.json",
                "data/design.json",
            ]
        )
    return {
        name: root / name
        for name in names
        if (root / name).resolve().is_relative_to(root) and (root / name).is_file()
    }


@app.get("/api/sites/{pid}/{asset:path}", tags=["Website"], response_class=FileResponse)
@app.get(
    "/api/sites/{pid}/v/{revision}/{asset:path}",
    tags=["Website"],
    response_class=FileResponse,
)
def preview(request: Request, pid: str, asset: str, revision: int | None = None):
    """Serve one HTML, CSS or image file from the current checked build."""
    path = files(site_info(request, pid, revision)).get(asset)
    if not path:
        raise HTTPException(404)
    return FileResponse(
        path,
        headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src 'self' data: https:; frame-ancestors 'self'; base-uri 'none'; form-action 'none'",
            "Referrer-Policy": "no-referrer",
        },
    )


@app.get(
    "/api/projects/{pid}/download",
    tags=["Website"],
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/zip": {"schema": {"type": "string", "format": "binary"}}
            }
        }
    },
)
async def download(request: Request, pid: str):
    """Export the checked site and its element and photo manifests as a ZIP."""
    if pid == "example":
        raise HTTPException(404)
    contents = files(await asyncio.to_thread(site_info, request, pid), True)

    def package():
        stream = io.BytesIO()
        with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
            for name, path in contents.items():
                archive.write(path, name)
        return stream.getvalue()

    return Response(
        await asyncio.to_thread(package),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="website.zip"'},
    )


if OUT.is_dir():
    app.mount("/", StaticFiles(directory=OUT, html=True), name="frontend")
