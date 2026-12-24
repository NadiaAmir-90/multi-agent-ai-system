"""Single-host lock, live PostgreSQL store, file-backed offline demo."""

from app.database import projects

import json
import os
import re
import tempfile
import time
from pathlib import Path

from filelock import FileLock, Timeout

STORE = Path(".studio")
TOKEN = re.compile(r"[0-9a-f]{32}")
QUEUE_WAIT_SECONDS = 600


def record(store, pid):
    if not TOKEN.fullmatch(pid):
        raise ValueError("Invalid project ID")
    return store / (pid + ".json")


def project_lock(store, pid):
    return FileLock(str(record(store, pid)) + ".lock", timeout=0, thread_local=False)


def write(path, data):
    """Readers see either the old complete record or the new one."""
    with tempfile.NamedTemporaryFile(
        mode="w", dir=path.parent, encoding="utf-8", delete=False
    ) as tmp:
        name = tmp.name
        try:
            json.dump(data, tmp, ensure_ascii=False, indent=2)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            os.unlink(name)
            raise
    try:
        # Windows can briefly deny replacement while a poll has the old file open.
        for attempt in range(7):
            try:
                os.replace(name, path)
                break
            except PermissionError:
                if os.name != "nt" or attempt == 6:
                    raise
                time.sleep(0.005 * 2**attempt)
    finally:
        Path(name).unlink(missing_ok=True)


def save(store, job, *, expected=None):
    if job["mode"] == "live":
        projects.upsert(job, expected=expected)
    else:
        if expected is not None and read(store, job["id"])["revision"] != expected:
            raise ValueError("Project revision changed.")
        write(record(store, job["id"]), job)


def read(store, pid):
    path = record(store, pid)
    if os.environ.get("STUDIO_MODE", "demo").strip().lower() == "live":
        job = projects.get(pid)
        if job:
            return job
    # Legacy single-process installations can still read their original project files.
    for attempt in range(6):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except PermissionError:
            if os.name != "nt" or attempt == 5:
                raise
            time.sleep(0.005 * 2**attempt)


def discard_submission(store, job):
    if job["mode"] == "live":
        projects.discard_submission(job["id"])
    else:
        record(store, job["id"]).unlink(missing_ok=True)


def document(store, job):
    if job.get("_document"):
        return job["_document"]
    return json.loads(
        (store / (job["id"] + ".document.json")).read_text(encoding="utf-8")
    )


def recover_if_abandoned(store, job):
    """A running worker holds the project lock for the whole graph invocation."""
    if not job.get("_started") and time.time() - job["_submitted"] < QUEUE_WAIT_SECONDS:
        return job
    try:
        with project_lock(store, job["id"]):
            latest = read(store, job["id"])
            if latest["status"] == "running" and latest.get("_task") == job.get(
                "_task"
            ):
                reason = (
                    "Worker stopped" if latest.get("_started") else "Queue wait expired"
                )
                latest.update(status="error", phase=reason)
                latest["messages"].append(
                    dict(
                        role="assistant",
                        text=reason
                        + ". Check Redis and the Celery worker, then resume this project.",
                    )
                )
                save(store, latest)
            return latest
    except Timeout:
        return job
