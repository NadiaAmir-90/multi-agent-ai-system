"""Local Ubuntu launcher for Redis, Celery and the FastAPI server."""

import os
import signal
import shutil
import subprocess
import sys
import time
from pathlib import Path
from dotenv import load_dotenv
from redis import Redis, RedisError


def run():
    os.chdir(Path(__file__).resolve().parents[1])
    load_dotenv()
    os.environ["STUDIO_EXECUTOR"] = "celery"
    children = []

    def start(name, *cmd):
        print("Starting", name, flush=True)
        p = subprocess.Popen(cmd, start_new_session=True)
        children.append((name, p))
        return p

    def check():
        for name, p in children:
            if p.poll() is not None:
                raise SystemExit(f"{name} stopped. See its startup log above.")

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    try:
        url = os.getenv("REDIS_URL")
        if not url:
            server = shutil.which("redis-server")
            if not server:
                raise SystemExit(
                    "Install Redis with sudo apt install redis-server or configure REDIS_URL in .env."
                )
            folder = Path(".studio/redis").resolve()
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            url = os.environ["REDIS_URL"] = "redis://127.0.0.1:6388/0"
            start(
                "local Redis",
                server,
                "--port",
                "6388",
                "--bind",
                "127.0.0.1",
                "--dir",
                str(folder),
                "--appendonly",
                "yes",
                "--save",
                "",
                "--loglevel",
                "warning",
                "--daemonize",
                "no",
            )
        with Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1) as r:
            for _ in range(30):
                time.sleep(0.15)
                check()
                try:
                    if r.ping():
                        break
                except RedisError:
                    pass
            else:
                raise SystemExit(
                    "Redis is unreachable. Check REDIS_URL and the Redis service."
                )
        start(
            "Celery",
            sys.executable,
            "-m",
            "celery",
            "-A",
            "app.queueing:celery_app",
            "worker",
            "--pool=prefork",
            "--concurrency=1",
            "--loglevel=INFO",
            "--without-gossip",
            "--without-mingle",
            "--hostname=studio-" + str(os.getpid()) + "@%h",
        )
        start(
            "FastAPI",
            sys.executable,
            "-m",
            "uvicorn",
            "app.api:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        )
        print(
            "Studio at http://127.0.0.1:8000   API docs at http://127.0.0.1:8000/docs",
            flush=True,
        )
        while True:
            time.sleep(0.5)
            check()
    except KeyboardInterrupt:
        print("Stopping Website Studio.", flush=True)
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        for name, p in reversed(children):
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()


if __name__ == "__main__":
    run()
