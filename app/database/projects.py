"""Durable live projects. These synchronous calls run in FastAPI's thread pool or Celery."""

import os
from pathlib import Path
import psycopg
from psycopg.types.json import Jsonb
from app.utils.usage import setup as setup_usage


def connection():
    return psycopg.connect(
        os.environ["DATABASE_URL"], prepare_threshold=None, connect_timeout=10
    )


def setup():
    with connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(8127061)")
        setup_usage(conn)
        conn.execute("""CREATE TABLE IF NOT EXISTS studio_projects(
            project_id text PRIMARY KEY, revision integer NOT NULL, status text NOT NULL,
            job jsonb NOT NULL, updated_at timestamptz NOT NULL DEFAULT now())""")
        conn.execute("""CREATE TABLE IF NOT EXISTS studio_versions(
            project_id text REFERENCES studio_projects(project_id) ON DELETE CASCADE,
            revision integer NOT NULL, snapshot jsonb NOT NULL, created_at timestamptz DEFAULT now(),
            PRIMARY KEY (project_id,revision))""")
        conn.execute(
            Path(__file__).with_name("edit_index.sql").read_text(encoding="utf-8")
        )


def readiness():
    """Check the live storage used by projects, retrieval and checkpoints."""
    with connection() as conn:
        return conn.execute("""
            SELECT to_regclass('studio_projects') IS NOT NULL
               AND to_regclass('studio_versions') IS NOT NULL
               AND to_regclass('studio_edit_sources') IS NOT NULL
               AND to_regclass('agent_result_cache') IS NOT NULL
               AND to_regclass('checkpoints') IS NOT NULL
               AND to_regclass('checkpoint_writes') IS NOT NULL,
               to_regtype('vector') IS NOT NULL
               AND to_regclass('studio_edit_vectors') IS NOT NULL
        """).fetchone()


def get(pid):
    with connection() as conn:
        row = conn.execute(
            "SELECT job FROM studio_projects WHERE project_id=%s", (pid,)
        ).fetchone()
        return row[0] if row else None


def upsert(job, *, expected=None):
    with connection() as conn:
        if expected is not None:
            current = conn.execute(
                "SELECT revision FROM studio_projects WHERE project_id=%s FOR UPDATE",
                (job["id"],),
            ).fetchone()
            if not current or current[0] != expected:
                raise ValueError("Project revision changed.")
        conn.execute(
            """INSERT INTO studio_projects (project_id,revision,status,job)
            VALUES (%s,%s,%s,%s) ON CONFLICT(project_id) DO UPDATE SET
            revision=EXCLUDED.revision,status=EXCLUDED.status,job=EXCLUDED.job,updated_at=now()""",
            (job["id"], job["revision"], job["status"], Jsonb(job)),
        )
        if job["status"] == "ready" and job.get("_version"):
            inserted = conn.execute(
                """INSERT INTO studio_versions(project_id,revision,snapshot)
                VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING revision""",
                (job["id"], job["revision"], Jsonb(job["_version"])),
            ).fetchone()
            if inserted:
                from app.database.retrieval import index_commit

                index_commit(conn, job)


def discard_submission(pid):
    with connection() as conn:
        conn.execute(
            "DELETE FROM studio_projects WHERE project_id=%s AND status='running' AND revision=1",
            (pid,),
        )


def version(pid, revision):
    with connection() as conn:
        row = conn.execute(
            "SELECT snapshot FROM studio_versions WHERE project_id=%s AND revision=%s",
            (pid, revision),
        ).fetchone()
        return row[0] if row else None


def history(pid):
    with connection() as conn:
        return [
            dict(revision=r, action=a, created_at=t)
            for r, a, t in conn.execute(
                """SELECT revision,snapshot->>'action',created_at FROM studio_versions
               WHERE project_id=%s ORDER BY revision""",
                (pid,),
            )
        ]
