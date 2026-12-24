"""Celery and Redis transport. Each message contains just a project ID and revision."""

import asyncio
from contextlib import AsyncExitStack
from hashlib import sha256
import logging
import os
import time
import ssl
from celery import Celery
from celery.signals import worker_process_shutdown, worker_shutdown
from dotenv import load_dotenv
from redis import Redis
from filelock import Timeout



from app.web.store import (
    STORE,
    TOKEN,
    QUEUE_WAIT_SECONDS,
    project_lock,
    read,
    save,
)
from app.web.jobs import execute, say
from app.web.runner import repository, saved_graph


load_dotenv()
log = logging.getLogger(__name__)
URL = os.getenv("REDIS_URL") or "redis://127.0.0.1:6379/0"
MODE = os.getenv("STUDIO_MODE", "demo").lower().strip()
# Two installations sharing a Redis service must not pick up each other's builds.
namespace = sha256(f"{STORE.resolve()}:{MODE}".encode()).hexdigest()[:16]
QUEUE = "studio-" + namespace

celery_app = Celery("studio", broker=URL, backend=URL)
if URL.startswith("rediss://"):
    celery_app.conf.update(
        broker_use_ssl={
            "ssl_cert_reqs": ssl.CERT_REQUIRED,
        },
        redis_backend_use_ssl={
            "ssl_cert_reqs": ssl.CERT_REQUIRED,
        },
    )
celery_app.conf.update(
    task_default_queue=QUEUE,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    result_accept_content=["json"],
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    task_publish_retry=False,
    broker_transport_options={
        "visibility_timeout": 7200,
        "socket_connect_timeout": 2,
        "socket_timeout": 4,
        "max_retries": 0,
    },
    result_backend_transport_options={
        "global_keyprefix": QUEUE + ":",
        "retry_policy": {"max_retries": 1, "timeout": 2},
    },
    redis_socket_connect_timeout=2,
    redis_socket_timeout=4,
    result_expires=86400,
    task_send_sent_event=False,
    timezone="UTC",
)


def redis_client():
    return Redis.from_url(
        URL, socket_connect_timeout=1, socket_timeout=2, retry_on_timeout=False
    )


def publish(pid, revision, task_id):
    with redis_client() as client:
        client.ping()
    build.apply_async(
        args=[pid, revision], task_id=task_id, expires=QUEUE_WAIT_SECONDS, retry=False
    )


def task_state(task_id):
    try:
        return celery_app.AsyncResult(task_id).state
    except Exception:
        return "UNAVAILABLE"


def publish_edit(pid, revision, token):
    with redis_client() as client:
        client.ping()
    edit.apply_async(
        args=[pid, revision], task_id=token, expires=QUEUE_WAIT_SECONDS, retry=False
    )


@celery_app.task(bind=True, name="studio.run_edit")
def edit(self, pid, revision):
    global _runtime
    from app.web.edits import run_edit

    if (
        not isinstance(pid, str)
        or not TOKEN.fullmatch(pid)
        or type(revision) is not int
    ):
        return {"status": "ignored"}
    if _runtime is None:
        _runtime = WorkerRuntime()
    try:
        result = _runtime.loop.run(
            run_edit(STORE, pid, revision, self.request.id, MODE)
        )
    except FileNotFoundError:
        return {"status": "ignored"}
    except Exception as exc:
        log.error("Edit worker failed (%s)", type(exc).__name__)
        raise RuntimeError("Edit worker failed.") from None
    return {"status": result.outcome if result else "ignored"}


def probe():
    info = dict(ok=False, redis=False, workers=0, queue_depth=None)
    try:
        with redis_client() as client:
            info["redis"] = bool(client.ping())
            info["queue_depth"] = client.llen(QUEUE)
        workers = celery_app.control.inspect(timeout=1.0).active_queues() or {}
        info["workers"] = sum(
            any(q["name"] == QUEUE for q in queues)
            for queues in workers.values()
            if isinstance(queues, list)
        )
        info["ok"] = info["workers"] > 0
    except Exception as exc:
        log.warning("Queue health check failed (%s)", type(exc).__name__)
    return info


# One event loop per prefork child. Keep the async clients and
# PostgreSQL pool on that same loop as approval interrupts come and go.
class WorkerRuntime:
    def __init__(self):
        self.loop = asyncio.Runner(
            loop_factory=asyncio.SelectorEventLoop if os.name == "nt" else None
        )
        self.resources = AsyncExitStack()
        self.repo = None

    async def run(self, job):
        if job["mode"] == "live":
            if self.repo is None:
                self.repo = await self.resources.enter_async_context(repository())
            async with saved_graph() as graph:
                await execute(job, job["_action"], graph, STORE)
        else:
            await execute(job, job["_action"], None, STORE)

    def close(self):
        try:
            self.loop.run(self.resources.aclose())
        finally:
            self.loop.close()


_runtime = None


@worker_process_shutdown.connect
@worker_shutdown.connect
def close_runtime(**kwargs):
    global _runtime
    if _runtime is not None:
        _runtime.close()
        _runtime = None


@celery_app.task(bind=True, name="studio.run_build", max_retries=2)
def build(self, pid, revision):
    global _runtime
    if (
        not isinstance(pid, str)
        or not TOKEN.fullmatch(pid)
        or type(revision) is not int
    ):
        return {"status": "ignored"}
    STORE.mkdir(mode=0o700, exist_ok=True)
    try:
        # A publisher holds the lock until Redis accepts the job. A second
        # delivery cannot enter the same graph while the first one is running.
        with project_lock(STORE, pid).acquire(timeout=5):
            job = read(STORE, pid)
            if (
                job.get("_task") != self.request.id
                or job["revision"] != revision
                or job["status"] != "running"
                or job["mode"] != MODE
                or job.get("_started")
            ):
                return {"status": "ignored"}
            job.update(_started=time.time(), phase="Reading your message")
            save(STORE, job)
            try:
                if _runtime is None:
                    _runtime = WorkerRuntime()
                _runtime.loop.run(_runtime.run(job))
            except Exception as exc:
                log.error("Worker setup failed (%s)", type(exc).__name__)
                # Only retry transient startup failures. Never replay a submitted
                # approval or any paid graph work after the execution boundary.
                from psycopg import OperationalError

                if (
                    isinstance(exc, (ConnectionError, OperationalError, TimeoutError))
                    and self.request.retries < 2
                    and job["phase"] == "Reading your message"
                ):
                    job.update(
                        _started=None,
                        _submitted=time.time(),
                        phase="Retrying worker startup",
                    )
                    save(STORE, job)
                    raise self.retry(
                        countdown=2 ** (self.request.retries + 1),
                        exc=RuntimeError("Database unavailable"),
                    ) from None
                job.update(status="error", phase="Worker setup failed")
                say(
                    job,
                    "The worker could not complete this step. Check its environment and database, then resume.",
                )
                save(STORE, job)
                raise RuntimeError("Studio worker setup failed") from None
            # Don't send business information, user messages or provider replies to Redis.
            if job["status"] == "error":
                raise RuntimeError(
                    "Studio workflow failed. Inspect the project and resume."
                )
            return dict(revision=revision, status=job["status"])
    except (Timeout, FileNotFoundError):
        return {"status": "ignored"}
