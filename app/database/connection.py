import os
from dotenv import load_dotenv
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from app.schemas.audience_schema import AudienceAnalysis
from app.schemas.niche_schema import NicheAnalysis
from app.schemas.seo_schema import SEOAnalysisReport
from app.schemas.competitor_schema import CompetitorAnalysisReport
from app.schemas.brand_schema import BrandGuidelines
from app.schemas.wireframe_schema import WireframeOutput
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is missing from environment variables")


async def create_checkpointer():

    checkpointer_context = AsyncPostgresSaver.from_conn_string(
        DATABASE_URL,
        serde=JsonPlusSerializer(
            allowed_msgpack_modules=[
                (model.__module__, model.__name__)
                for model in (
                    NicheAnalysis,
                    AudienceAnalysis,
                    SEOAnalysisReport,
                    CompetitorAnalysisReport,
                    BrandGuidelines,
                    WireframeOutput,
                )
            ]
        ),
    )

    checkpointer = await checkpointer_context.__aenter__()

    await checkpointer.setup()

    return checkpointer_context, checkpointer
