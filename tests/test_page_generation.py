import asyncio
import unittest
from collections import Counter
from copy import deepcopy
from unittest.mock import patch

import httpx
from pydantic import ValidationError

from generation_fixture import SiteFixture, design_fixture
from app.schemas.design_schema import PageDesign, GlobalDesignSystem
from app.utils import usage
from app.graphs.generation_graphs.generation_validation import SCHEMAS
from app.graphs.generation_graphs.website_generation import (
    AGENT_REGISTRY,
    build_generation_graph,
)


class Pages(SiteFixture, unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.prepare_site()
        self.graph = build_generation_graph()
        self.plan = design_fixture(self.results["design"]["design_system"])
        self.planner = self.enterContext(
            patch(
                "app.agents.execution_agents.global_design.plan_system",
                return_value=self.plan,
            )
        )
        self.counts = Counter()
        self.systems = []
        self.finish = []
        self.fault = None
        self.barrier = None

    def prepare(self, n):
        wire = self.initial["wireframe"]
        self.ids = ["home", "shop", "about", "contact", "faq", "blog"][:n]
        sample = wire["page_wireframes"][0]
        wire["page_wireframes"] = []
        for key in self.ids:
            if key != "home":
                wire["sitemap"].append(
                    dict(wire["sitemap"][0], page_id=key, url_slug="/" + key)
                )
            page = deepcopy(sample)
            page["page_id"] = key
            section = page["sections"][0]
            section["section_id"] = "intro-" + key
            section["image_requirements"][0]["asset_id"] = "cover-" + key
            wire["page_wireframes"].append(page)

        def agent(role):
            async def run(context):
                (page,) = context["pages"]
                pid = page["page_id"]
                self.systems.append(context["global_design_system"])
                key = (role, pid)
                self.counts[key] += 1
                if self.barrier and self.counts[key] == 1:
                    await self.barrier.wait()
                    await asyncio.sleep(0.01 * (n - self.ids.index(pid)))
                self.finish.append(pid)
                usage.capture(
                    httpx.Request("POST", "https://example.com"),
                    httpx.Response(
                        200, json={"usage": {"input_tokens": 3, "output_tokens": 2}}
                    ),
                    "mock",
                )
                if self.fault == key and self.counts[key] == 1:
                    raise RuntimeError("private")
                row = deepcopy(self.results[role])
                if role == "image":
                    row["assets"][0].update(
                        page_id=pid, section_id="intro-" + pid, asset_id="cover-" + pid
                    )
                else:
                    out = row["pages"][0]
                    out["page_id"] = pid
                    section = out["sections"][0]
                    section["section_id"] = "intro-" + pid
                    if role == "design":
                        section["image_placements"][0]["asset_id"] = "cover-" + pid
                        return PageDesign.model_validate(out)
                return SCHEMAS[role].model_validate(row)

            return run

        self.enterContext(patch.dict(AGENT_REGISTRY, {r: agent(r) for r in SCHEMAS}))

    async def test_six_pages_concurrent_and_ordered(self):
        self.prepare(6)
        self.barrier = asyncio.Barrier(18)
        async with asyncio.timeout(5):
            state = await self.graph.ainvoke(self.initial)
        self.assertTrue(state["generation_validated"])
        self.assertNotEqual(self.finish[0], "home")
        self.assertEqual(len(state["page_usage"]), 18)
        self.assertEqual(len(self.planner.await_args.args[0]["pages"]), 6)
        self.assertEqual(self.systems, [self.plan.model_dump()] * 18)
        for role in ["content", "design"]:
            rows = state["generation_results"][role]["pages"]
            self.assertEqual([p["page_id"] for p in rows], self.ids)
            self.assertEqual(
                [p["sections"][0]["section_id"] for p in rows],
                ["intro-" + pid for pid in self.ids],
            )
        self.assertEqual(
            [x["page_id"] for x in state["generation_results"]["image"]["assets"]],
            self.ids,
        )
        again = await self.graph.ainvoke(state)
        self.assertTrue(again["generation_validated"])
        self.planner.assert_awaited_once()
        self.assertEqual(sum(self.counts.values()), 18)

    async def test_two_page_targeted_retry(self):
        self.prepare(2)
        self.fault = ("design", "shop")
        state = await self.graph.ainvoke(self.initial)
        self.assertTrue(state["generation_validated"])
        self.assertEqual(self.counts[self.fault], 2)
        self.assertEqual(sum(self.counts.values()), 7)
        self.assertEqual(
            usage.summarize(state["page_usage"].values())["retries"]["calls"], 1
        )
        self.assertNotIn("private", str(state))
        self.planner.assert_awaited_once()

    async def test_reject_override(self):
        self.prepare(2)

        async def override(context):
            return self.plan

        AGENT_REGISTRY["design"] = override
        state = await self.graph.ainvoke(self.initial)
        self.assertFalse(state["generation_validated"])
        self.assertEqual(state["failed_page_tasks"], ["design:home", "design:shop"])
        self.assertEqual(state["global_design_system"], self.plan.model_dump())
        self.assertEqual(len(state["page_tasks"]), 6)

    def test_global_validation(self):
        data = self.plan.model_dump()
        data["component_styles"].append(data["component_styles"][0])
        with self.assertRaises(ValidationError):
            GlobalDesignSystem.model_validate(data)

    async def test_real_bindings_and_leaf_contracts(self):
        from app.agents.execution_agents import generation
        from app.graphs.generation_graphs.context_builder import page_contexts
        from app.agents.execution_agents.design import design_agent
        from app.agents.execution_agents.content import content_agent
        from app.agents.execution_agents.image import image_agent
        from unittest.mock import AsyncMock

        state = dict(
            self.initial,
            global_design_system=self.plan.model_dump(),
            design_plan_key="test",
        )
        contexts = {role: ctx for _, role, ctx in page_contexts(state)}
        with patch.object(generation, "bind_model") as bind:
            mock = bind.return_value.ainvoke = AsyncMock()
            mock.return_value = self.results["design"]["pages"][0]
            out = await design_agent(contexts["design"])
            self.assertIsInstance(out, PageDesign)
            self.assertIs(bind.call_args.args[0], PageDesign)
            mock.return_value = dict(
                mock.return_value, design_system=self.plan.model_dump()
            )
            with self.assertRaises(ValidationError):
                await design_agent(contexts["design"])
            mock.return_value = self.results["content"]
            out = await content_agent(contexts["content"])
            self.assertEqual(out.pages[0].page_id, "home")
            mock.return_value = self.results["image"]
            out = await image_agent(contexts["image"])
            self.assertEqual(out.assets[0].asset_id, "cover")
            mock.reset_mock()
            contexts["image"]["pages"][0]["sections"] = []
            self.assertEqual((await image_agent(contexts["image"])).assets, [])
            mock.assert_not_called()

    async def test_only_bad_section_retried(self):
        self.prepare(2)
        original = AGENT_REGISTRY["content"]

        async def wrong(context):
            result = await original(context)
            if (
                result.pages[0].page_id == "shop"
                and self.counts["content", "shop"] == 1
            ):
                result.pages[0].sections[0].section_id = "unknown"
            return result

        AGENT_REGISTRY["content"] = wrong
        state = await self.graph.ainvoke(self.initial)
        self.assertTrue(state["generation_validated"])
        self.assertEqual(self.counts["content", "shop"], 2)
        self.assertEqual(sum(self.counts.values()), 7)
        self.assertIn(
            "section references", state["page_tasks"]["content:shop"]["errors"][0]
        )
