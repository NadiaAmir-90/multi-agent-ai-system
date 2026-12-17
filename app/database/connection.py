
import os
from dotenv import load_dotenv
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is missing from environment variables")


async def create_checkpointer():

    checkpointer_context = AsyncPostgresSaver.from_conn_string(
        DATABASE_URL
    )

    checkpointer = await checkpointer_context.__aenter__()

    await checkpointer.setup()

    return checkpointer_context, checkpointer
