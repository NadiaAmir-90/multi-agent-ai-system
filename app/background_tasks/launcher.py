"""Single-host launcher for Redis, Celery and the FastAPI server."""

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
    os.chdir(Path(__file__).resolve().parents[2])
    load_dotenv()
    os.environ["STUDIO_EXECUTOR"] = "celery"
    children = []

    def start(name, *cmd):
        print("Starting", name, flush=True)
        p = subprocess.Popen(cmd, start_new_session=os.name != "nt")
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
        workers = int(os.getenv("STUDIO_WORKERS", "1"))
        if not 1 <= workers <= 16:
            raise SystemExit("Choose between 1 and 16 STUDIO_WORKERS.")
        # Windows solo workers need separate processes, each with its own async runtime.
        for number in range(workers if os.name == "nt" else 1):
            start(
                "Celery",
                sys.executable,
                "-m",
                "celery",
                "-A",
                "app.background_tasks.queueing:celery_app",
                "worker",
                "--pool=solo" if os.name == "nt" else "--pool=prefork",
                "--concurrency=1" if os.name == "nt" else f"--concurrency={workers}",
                "--loglevel=INFO",
                "--without-gossip",
                "--without-mingle",
                f"--hostname=studio-{os.getpid()}-{number}@%h",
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
                    if os.name == "nt":
                        p.kill()
                    else:
                        os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
