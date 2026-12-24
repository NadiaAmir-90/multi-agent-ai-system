"""Loaded only by the isolated integration worker in queue_smoke.py."""

import json
import os
from unittest.mock import AsyncMock

if os.environ.get("STUDIO_QUEUE_TEST") != "1":
    raise RuntimeError("Use the isolated queue smoke runner.")

import httpx
from app.graphs.execution_graphs import manager
from app.web import demo
from app.database import retrieval

# Only the isolated worker gets synthetic vectors. Never send fixture text externally.
def fixture_embed(texts):
    return [[1.0, float("audience" in text.lower())] + [0.0] * 1534 for text in texts]


retrieval.embed = fixture_embed
from app.graphs.generation_graphs.website_generation import AGENT_REGISTRY
from app.schemas.brand_schema import BrandGuidelines
from app.schemas.wireframe_schema import WireframeOutput
from app.agents.execution_agents import global_design
from analysis_fixture import examples
from generation_fixture import design_fixture, fixture_system, demo_leaves

brief = demo.EXAMPLE
brand = demo.draft(brief)
changed = demo.draft(brief, "green", brand)
site = demo.template("fixture", brief, changed)
for name in ("niche", "audience", "competitor", "seo"):
    setattr(manager, name + "_analyzer", AsyncMock(return_value=examples(brief)[name]))
manager.brand_guidelines_agent = AsyncMock(
    side_effect=[BrandGuidelines(**brand), BrandGuidelines(**changed)]
)
manager.wireframe_agent = AsyncMock(return_value=WireframeOutput(**site["wireframe"]))
global_design.plan_system = AsyncMock(return_value=design_fixture(fixture_system()))
AGENT_REGISTRY.update(demo_leaves(site))


# Route only the intake model's transport to a fixture. LangChain, parsing,
# token attribution and database writes still run.
async def fake(self, request, **kwargs):
    assert request.url.host == "openrouter.ai"
    fn = json.loads(request.content)["tools"][0]["function"]["name"]
    message = dict(
        role="assistant",
        content=None,
        tool_calls=[
            dict(
                id="tool-brief",
                type="function",
                function=dict(name=fn, arguments=brief.model_dump_json()),
            )
        ],
    )
    return httpx.Response(
        200,
        request=request,
        json={
            "model": "test/structured",
            "provider": "fixture",
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "created": 123,
            "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
            "choices": [dict(index=0, finish_reason="tool_calls", message=message)],
        },
    )


httpx.AsyncClient.send = fake

# Force a recoverable live-graph failure, so resume must keep all other leaves.
design = AGENT_REGISTRY["design"]
failed_home = 0


async def fail_one(context):
    global failed_home
    if context["pages"][0]["page_id"] == "home" and failed_home < 3:
        failed_home += 1
        raise ValueError("Intentional test failure")
    return await design(context)


AGENT_REGISTRY["design"] = fail_one
