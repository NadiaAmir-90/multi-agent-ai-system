import unittest
from pathlib import Path
from shutil import rmtree
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, END, StateGraph

from generation_fixture import SiteFixture, mock_plan
from app.graphs.execution_graphs.manager import builder, resume_build
from app.graphs.state import WebsiteBuilderState
from app.graphs.generation_graphs.generation_validation import SCHEMAS
from app.graphs.generation_graphs.website_generation import AGENT_REGISTRY
from app.agents.execution_agents.website_generator import render_website


class ManagerIntegration(SiteFixture, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.prepare_site()
        self.config = {"configurable": {"thread_id": "legacy"}}
        saver = InMemorySaver()
        old = StateGraph(WebsiteBuilderState)
        old.add_node("wireframe", lambda state: {"wireframe": state["wireframe"]})
        old.add_edge(START, "wireframe")
        old.add_edge("wireframe", END)
        self.old = old.compile(checkpointer=saver)
        await self.old.ainvoke(self.initial, self.config)
        self.graph = builder.compile(checkpointer=saver)
        self.agents = {
            name: AsyncMock(return_value=schema.model_validate(self.results[name]))
            for name, schema in SCHEMAS.items()
        }
        self.planner = mock_plan(self)
        self.enterContext(patch.dict(AGENT_REGISTRY, self.agents))
        self.root = Path.cwd() / f"manager-test-{uuid4().hex}"
        self.root.mkdir()
        self.addCleanup(rmtree, self.root)
        self.render = self.enterContext(
            patch(
                "app.agents.execution_agents.website_generator.render_website",
                side_effect=lambda state: render_website(state, self.root),
            )
        )
        for name in ("wireframe_agent", "brand_guidelines_agent"):
            self.enterContext(
                patch(
                    "app.graphs.execution_graphs.manager." + name,
                    side_effect=AssertionError("Upstream rerun"),
                )
            )

    async def test_legacy_and_completed(self):
        result = await resume_build(self.graph, self.config, "test")
        self.assertTrue(result["qa_report"]["passed"])
        self.assertEqual(result["wireframe"], self.initial["wireframe"])
        again = await resume_build(self.graph, self.config, "test")
        self.assertEqual(again["generated_website"], result["generated_website"])
        self.render.assert_called_once()
        for agent in self.agents.values():
            agent.assert_awaited_once()

    async def test_generation_failure_stops_render(self):
        self.agents["image"].side_effect = RuntimeError()
        result = await resume_build(self.graph, self.config, "test")
        self.assertEqual(result["failed_generation_workers"], ["image"])
        self.render.assert_not_called()
        self.assertNotIn("qa_report", result)

    async def test_ownership_and_approval(self):
        with self.assertRaises(ValueError):
            await resume_build(self.graph, self.config, "another")
        await self.old.ainvoke(dict(self.initial, brand_approved=False), self.config)
        with self.assertRaises(ValueError):
            await resume_build(self.graph, self.config, "test")
        self.render.assert_not_called()

    async def test_resume_failed_leaf_only(self):
        self.agents["image"].side_effect = RuntimeError("private")
        failed = await resume_build(self.graph, self.config, "test")
        self.assertEqual(failed["failed_page_tasks"], ["image:home"])
        self.agents["image"].side_effect = None
        result = await resume_build(self.graph, self.config, "test")
        self.assertTrue(result["qa_report"]["passed"])
        self.assertEqual(self.agents["image"].await_count, 4)
        self.agents["content"].assert_awaited_once()
        self.agents["design"].assert_awaited_once()
        self.planner.assert_awaited_once()
