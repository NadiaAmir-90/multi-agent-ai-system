"""Reserve edits separately from the checked site. Redis carries identifiers only."""

import asyncio
from contextlib import nullcontext
from hashlib import sha256
import logging
import time
from secrets import token_hex
from fastapi import HTTPException
from filelock import Timeout
from app.schemas.edit_schema import Clarify, Rejected, EditRequest, EditResult
from app.web.jobs import say
from app.web.store import read, save, document, project_lock, QUEUE_WAIT_SECONDS
from app.utils.usage import project_scope, summarize
from app.web.runner import thread_id
from app.graphs.edit_graphs.edit import edit_graph

log = logging.getLogger(__name__)


def reserve(store, authorized, req, executor):
    pid = authorized["id"]
    rid = str(req.request_id)
    fingerprint = sha256(req.model_dump_json().encode()).hexdigest()
    active = authorized.get("_pending", {})
    if active and active["id"] == rid and active["hash"] == fingerprint:
        return EditResult.model_validate(active["result"]), None
    if active:
        raise HTTPException(409, "An edit is already pending. Refresh before editing.")
    try:
        with project_lock(store, pid).acquire(timeout=2):
            job = read(store, pid)
            if (
                job["_owner"] != authorized["_owner"]
                or job["mode"] != authorized["mode"]
            ):
                raise HTTPException(404, "Unknown project")
            prior = job.get("_requests", {}).get(rid)
            pending = job.get("_pending")
            if prior or (pending and pending["id"] == rid):
                saved = prior or pending
                if saved["hash"] != fingerprint:
                    raise HTTPException(
                        409, "This request ID was already used for a different edit."
                    )
                return EditResult.model_validate(saved["result"]), None
            if (
                job["status"] != "ready"
                or not (job.get("qa") or {}).get("passed")
                or job["revision"] != req.revision
                or pending
            ):
                raise HTTPException(
                    409,
                    "The project changed or an edit is pending. Refresh before editing.",
                )
            token = token_hex(16)
            result = EditResult(
                request_id=rid,
                outcome="pending",
                message="Checking your request…",
                revision=req.revision,
            )
            prior_edit = job.get("edit")
            job["edit"] = result.model_dump(mode="json")
            job["_pending"] = dict(
                id=rid,
                hash=fingerprint,
                token=token,
                executor=executor,
                submitted=time.time(),
                data=req.model_dump(mode="json"),
                result=job["edit"],
            )
            say(job, req.message, "user")
            save(store, job)
            if executor == "celery":
                from app.background_tasks.queueing import publish_edit

                try:
                    publish_edit(pid, req.revision, token)
                except Exception:
                    job.pop("_pending")
                    job.pop("edit")
                    if prior_edit:
                        job["edit"] = prior_edit
                    job["messages"].pop()
                    save(store, job)
                    raise HTTPException(
                        503, "The edit queue is unavailable. Retry when Redis is ready."
                    ) from None
            return result, token
    except Timeout:
        raise HTTPException(409, "A project update is in progress.") from None


def finish(store, job, result):
    pending = job.pop("_pending")
    result.latency_ms = max(0, int((time.time() - pending["submitted"]) * 1000))
    job["edit"] = result.model_dump(mode="json")
    job.setdefault("_requests", {})[pending["id"]] = dict(
        hash=pending["hash"], result=job["edit"]
    )
    say(job, result.message, "assistant")
    save(store, job, expected=pending["data"]["revision"])


def recover(store, job):
    pending = job.get("_pending")
    if not pending or (
        not pending.get("started")
        and time.time() - pending["submitted"] < QUEUE_WAIT_SECONDS
    ):
        return job
    try:
        with project_lock(store, job["id"]):
            latest = read(store, job["id"])
            if latest.get("_pending", {}).get("token") == pending["token"]:
                finish(
                    store,
                    latest,
                    EditResult(
                        request_id=pending["id"],
                        revision=latest["revision"],
                        outcome="failed",
                        message="The edit worker stopped or timed out. Please retry.",
                    ),
                )
            return latest
    except Timeout:
        return job


async def run_edit(store, pid, revision, token, mode):
    # File lock spans work on this host, never a PostgreSQL transaction.
    # Polling, downloading and previewing remain lock-free.
    lock = project_lock(store, pid)
    try:
        await asyncio.to_thread(lock.acquire, timeout=5)
    except Timeout:
        return None
    try:
        job = await asyncio.to_thread(read, store, pid)
        pending = job.get("_pending", {})
        if (
            not token
            or pending.get("token") != token
            or job["revision"] != revision
            or job["mode"] != mode
            or job["status"] != "ready"
            or pending.get("started")
        ):
            return None
        pending["started"] = time.time()
        await asyncio.to_thread(save, store, job)
        request = EditRequest.model_validate(pending["data"])
        try:
            doc = await asyncio.to_thread(document, store, job)
            context = (
                project_scope(pid, thread_id(pid)) if mode == "live" else nullcontext()
            )
            async with context as usage:
                state = await edit_graph.ainvoke(
                    dict(job=job, doc=doc, request=request)
                )
            result = state["result"]
            if usage:
                result.usage = summarize(usage.records.values())["project"]
            job = state["job"]
        except (Clarify, Rejected) as exc:
            result = EditResult(
                request_id=request.request_id,
                revision=revision,
                message=str(exc),
                outcome="clarification" if isinstance(exc, Clarify) else "failed",
            )
        except Exception as exc:
            log.warning("Edit %s failed (%s)", pending["id"], type(exc).__name__)
            result = EditResult(
                request_id=request.request_id,
                revision=revision,
                outcome="failed",
                message="The edit could not be validated. Your previous website is safe. Please retry.",
            )
        current = await asyncio.to_thread(read, store, pid)
        if (
            current["revision"] != revision
            or current.get("_pending", {}).get("token") != token
        ):
            raise HTTPException(409, "The project changed during this edit.")
        await asyncio.to_thread(finish, store, job, result)
        return result
    finally:
        lock.release()


async def submit(app, store, job, req):
    executor = app.state.executor
    result, token = await asyncio.to_thread(reserve, store, job, req, executor)
    if not token or executor == "celery":
        return result
    work = run_edit(store, job["id"], req.revision, token, job["mode"])
    if job["mode"] == "demo":
        return await work or result
    task = asyncio.create_task(work)
    app.state.tasks[token] = task
    task.add_done_callback(lambda _: app.state.tasks.pop(token, None))
    return result
