import json
import unittest
from unittest.mock import AsyncMock, patch

from pydantic import ValidationError

from app.graphs.generation_graphs.website_generation import (
    AGENT_REGISTRY,
    generation_worker,
)
from app.agents.execution_agents import generation


class GenerationAgents(unittest.IsolatedAsyncioTestCase):
    async def test_empty_image_plan(self):
        with patch.object(generation, "bind_model") as bind:
            result = await AGENT_REGISTRY["image"]({"pages": []})
            self.assertEqual(result.assets, [])
            bind.assert_not_called()

    async def test_bindings_and_messages(self):
        context = {"pages": [{"page_id": "home"}], "business_information": "TEST-DATA"}
        for name in ("content", "design", "image"):
            with (
                self.subTest(name=name),
                patch.object(generation, "bind_model") as bind,
            ):
                bind.return_value.ainvoke = AsyncMock(return_value={})
                with self.assertRaises(ValidationError):
                    await AGENT_REGISTRY[name](context)
                self.assertEqual(
                    bind.call_args.args[0].__name__, name.title() + "Output"
                )
                system, user = bind.return_value.ainvoke.await_args.args[0]
                self.assertEqual(system["role"], "system")
                self.assertNotIn("TEST-DATA", system["content"])
                self.assertEqual(json.loads(user["content"]), context)

    async def test_content_worker(self):
        data = {
            "pages": [
                {
                    "page_id": "home",
                    "meta_title": "Home",
                    "meta_description": "Welcome",
                    "sections": [{"section_id": "hero", "heading": "Hello"}],
                }
            ]
        }
        with patch.object(generation, "bind_model") as bind:
            bind.return_value.ainvoke = AsyncMock(return_value=data)
            result = await generation_worker(
                {"generation_worker_name": "content", "generation_context": data}
            )
        self.assertEqual(
            result["generation_results"]["content"]["pages"][0]["page_id"], "home"
        )

    async def test_reject_unverified_image(self):
        asset = dict(
            page_id="home",
            section_id="intro",
            asset_id="photo",
            description="Garden",
            search_keywords=["tree"],
            alt_text="Oak",
            width=800,
            height=600,
            source="external",
            source_url="https://example.org/x",
        )
        with patch.object(generation, "bind_model") as bind:
            bind.return_value.ainvoke = AsyncMock(return_value={"assets": [asset]})
            with self.assertRaisesRegex(ValueError, "verified"):
                await AGENT_REGISTRY["image"]({"pages": [{"page_id": "home"}]})
