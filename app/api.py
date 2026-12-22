"""One local studio process. Run from the repository root with uvicorn app.api:app."""

import asyncio
import io
import json
import logging
import os
import re
import secrets
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.web import demo
from app.web.styles import restyle
from app.workflows.plan import plan, TASKS, DEMO
from app.web.runner import connect, run_live
from app.workflows.context_builder import to_dict
from app.workflows.intake import Brief, understand

load_dotenv()
STORE = Path(".studio")
OUT = Path("frontend/out")
TOKEN = re.compile("[0-9a-f]{32}")
log = logging.getLogger("uvicorn.error")


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def save(job):
    write(STORE / (job["id"] + ".json"), job)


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
    file = STORE / (pid + ".json")
    if not TOKEN.fullmatch(pid) or not file.is_file():
        raise HTTPException(404, "Unknown project")
    job = json.loads(file.read_text(encoding="utf-8"))
    if job["_owner"] != token or job["mode"] != request.app.state.mode:
        raise HTTPException(404, "Unknown project")
    if job["status"] == "running" and pid not in request.app.state.tasks:
        job.update(status="error", phase="Server restarted. Resume your project.")
    return job


@asynccontextmanager
async def lifespan(app):
    mode = os.getenv("STUDIO_MODE", "demo").strip().lower()
    if mode not in ("demo", "live"):
        raise RuntimeError("Choose STUDIO_MODE=demo or live")
    STORE.mkdir(mode=0o700, exist_ok=True)
    app.state.mode = mode
    app.state.tasks = {}
    async with connect(mode == "live") as graph, local_example(app):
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


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver","192.168.0.231"]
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


@app.get("/api/session")
async def start_session(request: Request, response: Response):
    if not TOKEN.fullmatch(request.cookies.get("studio", "")):
        response.set_cookie(
            "studio",
            secrets.token_hex(16),
            httponly=True,
            samesite="strict",
            max_age=2592000,
        )
    return {"mode": app.state.mode, "pages": app.state.sample["pages"]}


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    text: str = Field(min_length=1, max_length=4000)


class Decision(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    action: Literal["approve", "revise", "clarify", "resume"]
    revision: int
    text: str = Field(default="", max_length=2000)


def say(job, text, role="assistant"):
    job["messages"].append({"role": role, "text": text})


async def execute(job, action):
    def progress(phase):
        job["phase"] = phase
        save(job)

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
        progress(
            {
                "approve": "Planning your pages",
                "revise": "Revising the brand",
                "resume": "Checking saved progress",
            }.get(action, "Analyzing your business" if live else "Preparing a demo")
        )
        if live:
            result = await run_live(app.state.graph, job, brief, action, progress)
        elif action == "approve" or (action == "resume" and job.get("_approved")):
            result = await asyncio.to_thread(demo.build, job["id"], brief, job["brand"])
        else:
            result = {
                "__interrupt__": True,
                "brand_guidelines": demo.draft(
                    brief, job.get("_feedback") or "", job.get("brand")
                ),
            }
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
        job["qa"] = report
        if not report or not report.get("passed") or not result.get("brand_approved"):
            workers = result.get("failed_generation_workers") or result.get(
                "failed_workers"
            )
            job["_failed"] = workers or (["qa"] if report else [])
            reason = (
                "Workers failed: " + ", ".join(workers)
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
        write(
            STORE / (job["id"] + ".document.json"),
            {
                k: to_dict(result[k])
                for k in ("brand_guidelines", "wireframe", "generation_results")
            },
        )
        job.update(
            status="ready",
            phase="Website ready",
            pages=site["pages"],
            _directory=site["directory"],
        )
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
    finally:
        save(job)
        app.state.tasks.pop(job["id"], None)


def launch(job, action):
    job["_failed"] = []
    if action == "revise":
        job["_done"] = [x for x in job.get("_done", []) if x != "brand"]
    if action == "approve":
        job["_done"] = [*job.get("_done", []), "human"]
    job.update(
        status="running", phase="Reading your message", revision=job["revision"] + 1
    )
    save(job)
    app.state.tasks[job["id"]] = asyncio.create_task(execute(job, action))
    return visible(job)


@app.post("/api/projects", status_code=202)
async def create(request: Request, data: Message):
    job = dict(
        id=secrets.token_hex(16),
        _owner=session(request),
        mode=app.state.mode,
        messages=[],
        revision=0,
        _input=[data.text],
    )
    say(job, data.text, "user")
    return launch(job, "start")


@app.get("/api/projects/{pid}")
async def status(request: Request, pid: str):
    return visible(owned(request, pid))


@app.post("/api/projects/{pid}/reply", status_code=202)
async def reply(request: Request, pid: str, data: Decision):
    job = owned(request, pid)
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
    return launch(job, data.action)


class Style(Message):
    revision: int
    target: str = Field(min_length=1, max_length=500)


@app.post("/api/projects/{pid}/style")
async def style(request: Request, pid: str, data: Style):
    job = owned(request, pid)
    if job["status"] != "ready" or job["revision"] != data.revision:
        raise HTTPException(409, "Refresh your project before editing.")
    doc = json.loads((STORE / (pid + ".document.json")).read_text(encoding="utf-8"))
    try:
        await asyncio.to_thread(restyle, job, doc, data.target, data.text)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if owned(request, pid)["revision"] != data.revision:
        raise HTTPException(
            409, "An edit was saved in another tab. Refresh to continue."
        )
    job["revision"] += 1
    say(job, f"{data.target} · {data.text}", "user")
    scope = " on all pages" if data.target.startswith("site-") else ""
    say(job, f"Updated {data.target}{scope}. Check the preview and export when ready.")
    save(job)
    return visible(job)


def site_info(request, pid):
    if pid == "example":
        return app.state.sample
    job = owned(request, pid)
    if job["status"] != "ready":
        raise HTTPException(409, "Preview unavailable")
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
        names.extend(["data/elements.json", "data/website.json", "data/photos.json"])
    return {
        name: root / name
        for name in names
        if (root / name).resolve().is_relative_to(root) and (root / name).is_file()
    }


@app.get("/api/sites/{pid}/{asset:path}")
async def preview(request: Request, pid: str, asset: str):
    path = files(site_info(request, pid)).get(asset)
    if not path:
        raise HTTPException(404)
    return FileResponse(
        path,
        headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src 'self' data: https:; frame-ancestors 'self'; base-uri 'none'; form-action 'none'",
            "Referrer-Policy": "no-referrer",
        },
    )


@app.get("/api/projects/{pid}/download")
async def download(request: Request, pid: str):
    if pid == "example":
        raise HTTPException(404)
    contents = files(site_info(request, pid), True)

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
