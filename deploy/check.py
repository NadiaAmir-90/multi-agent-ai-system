"""Post-deploy checks. The default path makes no model calls."""

import argparse
import getpass
import io
import time
import zipfile
from urllib.parse import urlsplit
from uuid import uuid4

import httpx


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check(client, exercise=False):
    response = client.get("/api/health").raise_for_status().json()
    require(response["mode"] == "live" and response["executor"] == "celery", "Wrong mode")
    for field in ("ok", "redis", "workers", "database", "pgvector"):
        require(response.get(field), f"Unhealthy dependency: {field}")
    require("text/html" in client.get("/").raise_for_status().headers["content-type"], "Missing UI")
    client.get("/api/session").raise_for_status()
    require(client.cookies.get("studio"), "Missing session cookie")
    print("Frontend, API, session, database, pgvector, Redis and worker registration checked.")
    if not exercise:
        return

    def wait(path, editing=False):
        deadline = time.monotonic() + 1800
        while time.monotonic() < deadline:
            job = client.get(path).raise_for_status().json()
            if job["status"] == "error":
                raise RuntimeError(job["phase"])
            if editing:
                if (job.get("edit") or {}).get("outcome") not in (None, "pending"):
                    return job
            elif job["status"] != "running":
                return job
            time.sleep(2)
        raise TimeoutError("Project is still pending. Check the worker and project task status.")

    brief = ("Name: Spice Garden | Niche: Restaurant | Description: Family dining in Sylhet. "
             "We serve biryani and grilled fish. Pages: Home, Menu, Contact.")
    created = client.post("/api/projects", json={"text": brief}).raise_for_status().json()
    path = "/api/projects/" + created["id"]
    print("Test project", path)
    job = wait(path)
    require(job["status"] == "review", "No approval pause")
    print(job["brand"])
    if input("Type APPROVE to accept this brand and continue: ") != "APPROVE":
        print("Stopped at review. No website was approved.")
        return
    client.post(path + "/reply", json={"revision": job["revision"], "action": "approve"}).raise_for_status()
    job = wait(path)
    require(job["status"] == "ready" and job["qa"]["passed"], "Build failed QA")
    require(len(job["pages"]) == 3, "Unexpected sitemap")
    for route in job["pages"].values():
        client.get(f"/api/sites/{job['id']}/v/{job['revision']}/{route}").raise_for_status()

    def edit(message, expected):
        result = client.post(path + "/edit", json=dict(
            request_id=str(uuid4()), message=message, revision=job["revision"]
        )).raise_for_status().json()
        if result["outcome"] == "pending":
            result = wait(path, editing=True)["edit"]
        require(result["outcome"] == expected, result["message"])
        return result

    answer = edit("Who is our target audience?", "answer")
    require(answer["revision"] == job["revision"], "Question changed the revision")
    require(answer["retrieval"] == "hybrid" and "research:audience" in answer["evidence"],
            "Missing semantic retrieval or approved audience evidence")
    result = edit("Set the homepage hero heading to A Taste of Sylhet", "applied")
    require(result["revision"] == job["revision"] + 1, "Wrong new revision")
    export = client.get(path + "/download").raise_for_status()
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        require(b"A Taste of Sylhet" in archive.read("index.html"), "Export lacks edit")
    print("Review, checked build, versioned previews, hybrid search, queued edit and ZIP verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    parser.add_argument("--exercise", action="store_true", help="Create a live project using paid providers")
    args = parser.parse_args()
    parts = urlsplit(args.origin)
    require(parts.scheme == "https" and parts.hostname and not parts.username
            and parts.path in ("", "/") and not parts.query and not parts.fragment, "Supply an HTTPS origin")
    with httpx.Client(base_url=args.origin, timeout=45, trust_env=False,
                      auth=("studio", getpass.getpass("Gateway password: "))) as client:
        check(client, args.exercise)
