
import hashlib
import json
from typing import Any

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from app.database.connection import DATABASE_URL


def make_json_compatible(value: Any) -> Any:
    """Convert Pydantic models and nested values into JSON-compatible data."""

    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")

    def json_default(obj):
        if hasattr(obj, "model_dump"):
            return obj.model_dump(mode="json")

        if hasattr(obj, "isoformat"):
            return obj.isoformat()

        raise TypeError(
            f"Object of type {type(obj).__name__} "
            "is not JSON serializable."
        )

    return json.loads(
        json.dumps(
            value,
            default=json_default,
            ensure_ascii=False,
        )
    )


def create_input_hash(
    input_data: Any,
    *,
    prompt_version: str,
    schema_version: str,
    model_name: str,
) -> str:
    """
    Generate a stable fingerprint for an agent's inputs.

    A changed input, prompt version, schema version, or configured
    model produces a different hash.
    """

    payload = {
        "input_data": make_json_compatible(input_data),
        "prompt_version": prompt_version,
        "schema_version": schema_version,
        "model_name": model_name,
    }

    canonical_json = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        canonical_json.encode("utf-8")
    ).hexdigest()


class AgentResultRepository:

    def __init__(
        self,
        database_url: str,
        min_size: int = 1,
        max_size: int = 5,
    ):
        self.pool = AsyncConnectionPool(
            conninfo=database_url,
            min_size=min_size,
            max_size=max_size,
            open=False,
        )

    # --------------------------------------------------
    # CONNECTION MANAGEMENT
    # --------------------------------------------------

    async def open(self):
        """Open the asynchronous PostgreSQL connection pool."""

        await self.pool.open(wait=True)

        print("Agent result repository connected.")

    async def close(self):
        """Close all connections in the pool."""

        await self.pool.close()

        print("Agent result repository disconnected.")

    # --------------------------------------------------
    # TABLE INITIALIZATION
    # --------------------------------------------------

    async def initialize(self):
        """Create the result cache table if it does not exist."""

        query = """
        CREATE TABLE IF NOT EXISTS agent_result_cache (

            business_id TEXT NOT NULL,

            agent_name TEXT NOT NULL,

            input_hash TEXT NOT NULL,

            output JSONB NOT NULL,

            model_name TEXT,

            prompt_version TEXT NOT NULL,

            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

            PRIMARY KEY (
                business_id,
                agent_name,
                input_hash
            )
        );
        """

        async with self.pool.connection() as conn:
            await conn.execute(query)

        print("Agent result cache table initialized.")

    # --------------------------------------------------
    # GET CACHED RESULT
    # --------------------------------------------------

    async def get_result(
        self,
        business_id: str,
        agent_name: str,
        input_hash: str,
    ) -> dict | None:

        query = """
        SELECT
            output,
            model_name,
            prompt_version,
            created_at

        FROM agent_result_cache

        WHERE business_id = %s
          AND agent_name = %s
          AND input_hash = %s;
        """

        async with self.pool.connection() as conn:

            cursor = await conn.execute(
                query,
                (
                    business_id,
                    agent_name,
                    input_hash,
                ),
            )

            row = await cursor.fetchone()

        if row is None:
            return None

        return {
            "output": row[0],
            "model_name": row[1],
            "prompt_version": row[2],
            "created_at": row[3],
        }

    # --------------------------------------------------
    # SAVE SUCCESSFUL AGENT RESULT
    # --------------------------------------------------

    async def save_result(
        self,
        business_id: str,
        agent_name: str,
        input_hash: str,
        output: Any,
        model_name: str,
        prompt_version: str,
    ):

        query = """
        INSERT INTO agent_result_cache (

            business_id,
            agent_name,
            input_hash,
            output,
            model_name,
            prompt_version

        )

        VALUES (%s, %s, %s, %s, %s, %s)

        ON CONFLICT (
            business_id,
            agent_name,
            input_hash
        )

        DO UPDATE SET

            output = EXCLUDED.output,

            model_name = EXCLUDED.model_name,

            prompt_version = EXCLUDED.prompt_version,

            updated_at = NOW();
        """

        json_output = make_json_compatible(output)

        async with self.pool.connection() as conn:

            await conn.execute(
                query,
                (
                    business_id,
                    agent_name,
                    input_hash,
                    Jsonb(json_output),
                    model_name,
                    prompt_version,
                ),
            )

        print(
            f"[CACHE] Saved {agent_name} result "
            f"for business {business_id}."
        )


# Shared repository instance used by the workflow.
agent_result_repository = AgentResultRepository(
    database_url=DATABASE_URL,
    min_size=1,
    max_size=5,
)
