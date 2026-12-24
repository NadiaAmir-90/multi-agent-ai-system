"""Run from the project root. Requires a disposable PostgreSQL DSN and redis-server."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from uuid import uuid4
from pathlib import Path
from contextlib import ExitStack

import httpx
import psycopg


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def main():
    dsn = os.environ.get("TEST_CHECKPOINT_DSN")
    if not dsn or not shutil.which("redis-server"):
        raise SystemExit(
            "Provide TEST_CHECKPOINT_DSN for a disposable DB and install redis-server."
        )
    root = Path.cwd()
    redis_port, api_port = port(), port()
    with ExitStack() as stack:
        temp = stack.enter_context(tempfile.TemporaryDirectory())
        env = dict(
            os.environ,
            STUDIO_MODE="live",
            STUDIO_PAGE_ATTEMPTS="3",
            STUDIO_EXECUTOR="celery",
            STUDIO_QUEUE_TEST="1",
            STUDIO_EMBEDDING_API_KEY="fixture",
            STUDIO_PHOTOS="offline",
            REDIS_URL=f"redis://127.0.0.1:{redis_port}/0",
            DATABASE_URL=dsn,
            OPENROUTER_API_KEY="test",
            OPENROUTER_API_KEYS="",
            TAVILY_API_KEY="test",
            PYTHONPATH=os.pathsep.join([str(root), str(root / "tests")]),
        )

        def launch(*args):
            proc = subprocess.Popen(args, cwd=temp, env=env)
            stack.callback(stop, proc)
            return proc

        launch(
            "redis-server",
            "--bind",
            "127.0.0.1",
            "--port",
            str(redis_port),
            "--save",
            "",
            "--appendonly",
            "no",
        )

        def api():
            return launch(
                sys.executable,
                "-m",
                "uvicorn",
                "app.api:app",
                "--port",
                str(api_port),
                "--log-level",
                "warning",
            )

        def worker():
            return launch(
                sys.executable,
                "-m",
                "celery",
                "-A",
                "app.background_tasks.queueing:celery_app",
                "worker",
                "--pool=solo" if os.name == "nt" else "--pool=prefork",
                "--concurrency=1",
                "--loglevel=INFO",
                "--include=queue_fixtures",
                "--without-gossip",
                "--without-mingle",
            )

        subprocess.run(
            [sys.executable, "-m", "app.database.initialize"],
            cwd=temp, env=env, check=True,
        )
        server, child = api(), worker()
        c = stack.enter_context(
            httpx.Client(
                base_url=f"http://127.0.0.1:{api_port}", trust_env=False, timeout=10
            )
        )

        def health():
            for _ in range(25):
                try:
                    check = c.get("/api/health")
                    if check.is_success and check.json()["workers"]:
                        return
                except httpx.TransportError:
                    pass
                time.sleep(0.5)
            raise TimeoutError("Queue unavailable")

        health()
        assert c.get("/api/health").json()["database"]
        c.get("/api/session").raise_for_status()

        def step(response, expected):
            response.raise_for_status()
            assert response.status_code == 202
            url = "/api/projects/" + response.json()["id"]
            for _ in range(200):
                job = c.get(url).raise_for_status().json()
                if job["status"] != "running":
                    break
                time.sleep(0.15)
            print(job["status"], job["phase"], flush=True)
            assert job["status"] == expected, job.get("messages", [])[-1]
            return url, job

        url, j = step(
            c.post(
                "/api/projects",
                json=dict(text="Create a site for Rupa Bangles in Dhaka."),
            ),
            "review",
        )
        _, j = step(
            c.post(
                url + "/reply", json=dict(action="revise", revision=1, text="green")
            ),
            "review",
        )
        stop(child)
        stop(server)
        api()
        worker()
        health()
        assert c.get(url).json()["status"] == "review"
        _, j = step(
            c.post(url + "/reply", json=dict(action="approve", revision=2)), "error"
        )
        assert j["page_tasks"]["design:home"]["attempt"] == 3
        assert c.get(url + "/download").status_code == 409
        _, j = step(
            c.post(url + "/reply", json=dict(action="resume", revision=3)), "ready"
        )
        assert c.get(url + "/download").status_code == 200
        rows = c.get(url + "/agents").raise_for_status().json()["checks"]
        assert len(rows) == 13 and all(r["status"] == "passed" for r in rows), [
            (r["stage"], r["detail"]) for r in rows
        ]
        assert all(
            r["attempt"] == (4 if k == "design:home" else 1)
            for k, r in j["page_tasks"].items()
        )
        assert len(j["page_tasks"]) == len(j["pages"]) * 3
        saved = c.get(url + "/usage").raise_for_status().json()
        assert saved["summary"]["by_agent"]["intake"]["total_tokens"] == 10
        assert saved["calls"][0]["workflow_thread_id"] == "studio-" + j["id"]
        with psycopg.connect(dsn) as conn:
            assert (
                conn.execute(
                    "SELECT count(*) FROM checkpoints WHERE thread_id=%s",
                    ("studio-" + j["id"],),
                ).fetchone()[0]
                > 1
            )
        css = "/api/sites/" + j["id"] + "/assets/css/styles.css"
        initial = c.get(css).raise_for_status().text
        c.post(
            url + "/style",
            json=dict(revision=4, target="home-hero-heading", text="Georgia 42px"),
        ).raise_for_status()
        assert initial != c.get(css).text
        c.post(
            url + "/rollback", json=dict(revision=5, target_revision=4)
        ).raise_for_status()
        assert initial == c.get(css).text
        assert len(c.get(url + "/versions").json()) == 3
        payload = dict(
            message="Set the homepage hero heading to A Taste of Sylhet",
            revision=6,
            request_id=str(uuid4()),
            active_page_id="home",
        )
        response = c.post(url + "/edit", json=payload)
        assert response.status_code == 202, response.text
        assert c.get("/api/sites/" + j["id"] + "/v/6/index.html").is_success
        for _ in range(120):
            status = c.get(url).raise_for_status().json()
            if status["edit"]["outcome"] != "pending":
                break
            time.sleep(0.15)
        assert status["edit"]["outcome"] == "applied", status["edit"]
        assert status["revision"] == 7
        assert (
            c.post(url + "/edit", json=payload).raise_for_status().json()
            == status["edit"]
        )
        assert len(c.get(url + "/versions").json()) == 4
        question = c.post(url + "/edit", json=dict(
            message="Who is our target audience?", request_id=str(uuid4()), revision=7
        ))
        assert question.status_code == 202
        for _ in range(120):
            status = c.get(url).raise_for_status().json()
            if status["edit"]["outcome"] != "pending":
                break
            time.sleep(.15)
        answer = status["edit"]
        assert answer["outcome"] == "answer" and status["revision"] == 7, answer
        assert "research:audience" in answer["evidence"] and "Gift buyers" in answer["message"]
        vector = c.get("/api/health").raise_for_status().json()["pgvector"]
        assert answer["retrieval"] == ("hybrid" if vector else "lexical"), answer
        print("Queued research question:", answer["retrieval"], flush=True)
        assert (
            "A Taste of Sylhet"
            in c.get("/api/sites/" + j["id"] + "/v/7/index.html").text
        )
        print(
            "PASS: Redis, Celery, PostgreSQL, FastAPI, review, revision, restart, approval, failure, selective resume, QA, usage, export, style, rollback and queued idempotent edit",
            flush=True,
        )


if __name__ == "__main__":
    main()
