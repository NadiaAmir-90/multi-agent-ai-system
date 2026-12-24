"""Initialize live relational storage, agent cache and LangGraph checkpoints."""

import asyncio
import os

from dotenv import load_dotenv

from app.database import projects


async def graph_tables():
    from app.database.agent_result_repository import AgentResultRepository
    from app.database.connection import create_checkpointer

    repo = AgentResultRepository(os.environ["DATABASE_URL"])
    await repo.open()
    try:
        await repo.initialize()
        context, _ = await create_checkpointer()
        await context.__aexit__(None, None, None)
    finally:
        await repo.close()


def initialize():
    load_dotenv()
    projects.setup()
    with asyncio.Runner(
        loop_factory=asyncio.SelectorEventLoop if os.name == "nt" else None
    ) as runner:
        runner.run(graph_tables())
    ready, vector = projects.readiness()
    if not ready or (os.getenv("STUDIO_REQUIRE_VECTOR") == "1" and not vector):
        raise RuntimeError("Missing database tables or required vector extension.")
    print(f"Studio tables and checkpoints ready. pgvector available = {vector}")


if __name__ == "__main__":
    initialize()
