"""One record at the HTTP boundary, before tool/structured-output parsing."""

import asyncio
from queue import SimpleQueue
import logging
import os
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import wraps
from uuid import uuid4

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

log = logging.getLogger(__name__)
_project = ContextVar("usage_project", default=None)
_task = ContextVar("usage_task", default=None)


@dataclass
class Task:
    name: str
    page: str | None = None
    attempt: int = 1
    records: dict = field(default_factory=dict)


@contextmanager
def agent_scope(name, page=None, attempt=1):
    scope = Task(name, page, attempt)
    token = _task.set(scope)
    try:
        yield scope.records
    finally:
        _task.reset(token)


def metered(name):
    """Attribute all nested calls, including tools and fallbacks, to the current node."""

    def decorate(func):
        @wraps(func)
        async def invoke(*args, **kwargs):
            state = args[0] if args and isinstance(args[0], dict) else {}
            role = name or state["worker_name"]
            with agent_scope(
                role, attempt=state.get("worker_attempts", {}).get(role, 0) + 1
            ):
                return await func(*args, **kwargs)

        return invoke

    return decorate


def _number(data, *keys):
    for key in keys:
        n = data.get(key)
        if type(n) is int and n >= 0:
            return n


def normalize(data):
    usage = next(
        (
            data[k]
            for k in ("usage", "usage_metadata", "usageMetadata", "token_usage")
            if isinstance(data.get(k), dict) and data[k]
        ),
        {},
    )
    incoming = _number(usage, "input_tokens", "prompt_tokens", "promptTokenCount")
    outgoing = _number(
        usage, "output_tokens", "completion_tokens", "candidatesTokenCount"
    )
    total = _number(usage, "total_tokens", "totalTokenCount")
    source = "reported"
    if total is None:
        if incoming is not None and outgoing is not None:
            total = incoming + outgoing
            source = "sum_of_reported"
        else:
            source = "missing" if incoming is outgoing is None else "partial"
    return dict(
        input_tokens=incoming,
        output_tokens=outgoing,
        total_tokens=total,
        usage_source=source,
        estimated=False,
    )


def capture(request, response, requested):
    """Never retain messages, request headers, raw responses, keys or provider error text."""
    task = _task.get()
    project = _project.get()
    if task is None:
        if project is None:
            return
        task = Task("unattributed")
    try:
        body = response.json() if response is not None else {}
    except (ValueError, RuntimeError):
        body = {}
    body = body if isinstance(body, dict) else {}
    data = body.get("response") if isinstance(body.get("response"), dict) else body
    retry = request.headers.get("x-stainless-retry-count", "0")
    retry = int(retry) if retry.isdecimal() and len(retry) < 6 else 0
    actual = data.get("model") or data.get("modelVersion")
    if not isinstance(actual, str):
        actual = None
    last = next(reversed(task.records.values()), None)
    fallback = bool(
        last and last["status"] == "error" and last["requested_model"] != requested
    )
    call_id = uuid4().hex
    status = response.status_code if response is not None else None
    row = dict(
        call_id=call_id,
        project_id=project.pid if project else None,
        workflow_thread_id=project.thread if project else None,
        agent_name=task.name,
        page_id=task.page,
        requested_model=requested,
        model_name=actual or requested,
        model_reported=bool(actual),
        provider_name=data.get("provider") or "OpenRouter",
        timestamp=datetime.now(UTC).isoformat(),
        http_status=status,
        status=(
            "ok"
            if status and 200 <= status < 300 and not body.get("error")
            else "error"
        ),
        attempt=task.attempt,
        sdk_retry=retry,
        is_fallback=fallback,
        is_retry=task.attempt > 1 or retry > 0 or fallback,
        **normalize(data),
    )
    task.records[call_id] = row
    if project:
        project.pending.put(row)
    return row


def summarize(records):
    """Nulls are unknown. Totals sum reported counts only, with coverage for every group."""
    result = dict(project={}, by_agent={}, by_page={}, by_model={}, retries={})

    def add(bucket, row):
        for name, n in (
            ("calls", 1),
            ("failures", row["status"] != "ok"),
            ("unknown_totals", row["total_tokens"] is None),
            ("unknown_input", row["input_tokens"] is None),
            ("unknown_output", row["output_tokens"] is None),
            *(
                (key, row[key] or 0)
                for key in ("input_tokens", "output_tokens", "total_tokens")
            ),
        ):
            bucket[name] = bucket.get(name, 0) + n

    for row in {r["call_id"]: r for r in records}.values():
        add(result["project"], row)
        if row["is_retry"]:
            add(result["retries"], row)
        for group, key in (
            ("by_agent", "agent_name"),
            ("by_page", "page_id"),
            ("by_model", "model_name"),
        ):
            add(result[group].setdefault(row[key] or "(site)", {}), row)
    return result


def setup(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS studio_usage (
        call_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, workflow_thread_id TEXT NOT NULL,
        recorded_at TIMESTAMPTZ NOT NULL, detail JSONB NOT NULL)""")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS studio_usage_project ON studio_usage(project_id, recorded_at)"
    )


def save_rows(conn, rows):
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO studio_usage VALUES (%s,%s,%s,%s,%s) ON CONFLICT (call_id) DO NOTHING",
            [
                (
                    r["call_id"],
                    r["project_id"],
                    r["workflow_thread_id"],
                    r["timestamp"],
                    Jsonb(r),
                )
                for r in rows
            ],
        )


def project_usage(pid):
    with psycopg.connect(os.environ["DATABASE_URL"], prepare_threshold=None) as conn:
        rows = [
            r[0]
            for r in conn.execute(
                "SELECT detail FROM studio_usage WHERE project_id=%s ORDER BY recorded_at",
                (pid,),
            )
        ]
    return dict(summary=summarize(rows), calls=rows)


@dataclass
class Session:
    pid: str
    thread: str
    pool: ConnectionPool | None
    pending: SimpleQueue = field(default_factory=SimpleQueue)
    records: dict = field(default_factory=dict)


def persist(row):
    session = _project.get()
    if session and session.pool and row:
        try:
            with session.pool.connection() as conn:
                save_rows(conn, [row])
        except Exception as exc:
            # An accounting outage must never replay a chargeable request.
            log.warning(
                "Usage write deferred for %s (%s)", row["call_id"], type(exc).__name__
            )


@asynccontextmanager
async def project_scope(pid, thread, *, durable=True):
    pool = None
    if durable:
        pool = ConnectionPool(
            os.environ["DATABASE_URL"],
            min_size=0,
            max_size=2,
            kwargs={"prepare_threshold": None},
            timeout=10,
            open=False,
        )
        pool.open()
    session = Session(pid, thread, pool)

    def db_step(start):
        with pool.connection() as conn:
            if start:
                conn.execute("SELECT pg_advisory_xact_lock(8127061)")
                setup(conn)
            else:
                save_rows(conn, session.records.values())

    token = _project.set(session)
    try:
        if pool:
            await asyncio.to_thread(db_step, True)
        yield session
    finally:
        _project.reset(token)
        try:
            while not session.pending.empty():
                row = session.pending.get()
                session.records[row["call_id"]] = row
            if pool and session.records:
                await asyncio.to_thread(db_step, False)
            if pool:
                summary = (await asyncio.to_thread(project_usage, pid))["summary"]
            else:
                summary = summarize(session.records.values())
            print_summary(pid, thread, summary)
        finally:
            if pool:
                await asyncio.to_thread(pool.close)


def print_summary(pid, thread, summary):
    print(f"LLM usage | {pid} | {thread} | cumulative project counts")
    print(
        f"{'Group':42} {'Calls':>5} {'Failed':>6} {'Input':>8} {'Output':>8} {'Total':>8} {'Unknown':>7}"
    )

    def line(label, counters):
        keys = (
            "calls",
            "failures",
            "input_tokens",
            "output_tokens",
            "total_tokens",
            "unknown_totals",
        )
        counts = [str(counters.get(k, 0)) for k in keys]
        print(
            f"{label[:42]:42} {counts[0]:>5} {counts[1]:>6} {counts[2]:>8} {counts[3]:>8} {counts[4]:>8} {counts[5]:>7}"
        )

    for group in ("by_agent", "by_page", "by_model"):
        for key, row in sorted(summary[group].items()):
            line(group[3:] + " / " + key, row)
    line("Retries (included)", summary["retries"])
    line("Project (known tokens only)", summary["project"])
