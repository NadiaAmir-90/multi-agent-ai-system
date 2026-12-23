"""Each accepted export is immutable. The database points to a checked version."""

from hashlib import sha256
from pathlib import Path
from datetime import datetime, UTC
from app.database import projects


def digest(directory):
    root = Path(directory).resolve()
    if not root.is_relative_to(Path("generated_sites").resolve()) or not root.is_dir():
        raise ValueError("Unknown website version.")
    files = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Invalid version file.")
        if path.is_file():
            files[path.relative_to(root).as_posix()] = sha256(
                path.read_bytes()
            ).hexdigest()
    return files


def remember(job, action):
    if not job["qa"]["passed"]:
        raise ValueError("Only checked builds may be published.")
    snapshot = {
        k: job.get(k) for k in ("_directory", "_styles", "pages", "qa", "_document")
    }
    snapshot.update(
        action=action,
        hashes=digest(job["_directory"]),
        created_at=datetime.now(UTC).isoformat(),
    )
    job["_version"] = snapshot
    if job["mode"] == "demo":
        job.setdefault("_history", {})[str(job["revision"])] = snapshot


def history(job):
    if job["mode"] == "live":
        return projects.history(job["id"])
    return [
        dict(revision=int(k), action=v["action"], created_at=v["created_at"])
        for k, v in job.get("_history", {}).items()
    ]


def restore(job, revision):
    old = (
        projects.version(job["id"], revision)
        if job["mode"] == "live"
        else job.get("_history", {}).get(str(revision))
    )
    if not old or not old["qa"]["passed"] or digest(old["_directory"]) != old["hashes"]:
        raise ValueError("Version missing or changed since QA.")
    for key in ("_directory", "_styles", "pages", "qa", "_document"):
        job[key] = old[key]
    job["_styles"] = job.get("_styles") or {}
    job["revision"] += 1
    remember(job, f"rollback to {revision}")
