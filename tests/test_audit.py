"""Behavioral checks for orchestration, research and revision-scoped memory."""

import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from langgraph.checkpoint.memory import InMemorySaver

from analysis_fixture import examples
from app.database import memory, retrieval
from app.graphs.execution_graphs import manager
from app.graphs.execution_graphs.plan import track
from app.schemas.brand_schema import BrandGuidelines
from app.web import demo
from test_studio import Flow


class GraphAudit(unittest.IsolatedAsyncioTestCase):
    async def test_parallel_analysis_then_brand(self):
        reports = examples(demo.EXAMPLE)
        finished = []
        barrier = asyncio.Barrier(3)

        async def niche(**kwargs):
            finished.append("niche")
            return reports["niche"]

        def worker(name):
            async def run(result, **kwargs):
                self.assertEqual(result, reports["niche"])
                self.assertIn("niche", finished)
                await barrier.wait()
                finished.append(name)
                return reports[name]
            return run

        async def brand(**kwargs):
            self.assertCountEqual(finished, ["niche", "audience", "competitor", "seo"])
            return BrandGuidelines(**demo.draft(demo.EXAMPLE))

        self.enterContext(patch.object(manager, "niche_analyzer", niche))
        for name in manager.WORKERS:
            self.enterContext(patch.object(manager, name + "_analyzer", worker(name)))
        self.enterContext(patch.object(manager, "brand_guidelines_agent", brand))
        self.enterContext(patch.object(manager, "get_cached_agent_result",
                                      AsyncMock(return_value=(None, "key", False))))
        self.enterContext(patch.object(manager, "save_agent_result", AsyncMock()))
        graph = manager.builder.compile(checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": "audit"}}
        async with asyncio.timeout(8):
            result = await graph.ainvoke(
                dict(business_id="audit", business_information=demo.EXAMPLE.information()), config
            )
        self.assertTrue(result["__interrupt__"])
        self.assertNotIn("wireframe", result)

    async def test_invalid_output_then_qualified_alternate(self):
        state = dict(worker_name="audience", business_id="audit", input_hash="x",
                     niche_analysis=examples(demo.EXAMPLE)["niche"])
        alternate = AsyncMock(return_value=examples(demo.EXAMPLE)["audience"])
        with patch.dict(manager.RESEARCH_FALLBACKS, audience=alternate), patch.object(
            manager, "audience_analyzer", AsyncMock(return_value={"invalid": True})
        ), patch.object(manager, "save_agent_result", AsyncMock()) as save:
            first = await manager.analysis_worker(state)
            self.assertEqual(first["worker_results"]["audience"]["status"], "failed")
            save.assert_not_awaited()
            state["worker_attempts"] = {"audience": manager.MAX_RETRIES}
            last = await manager.analysis_worker(state)
            self.assertEqual(last["worker_results"]["audience"]["status"], "success")
            alternate.assert_awaited_once()
            save.assert_awaited_once()

    async def test_source_checked_competitor_reassignment(self):
        from app.agents.analysis_agents import competitor

        reports = examples(demo.EXAMPLE)
        state = dict(worker_name="competitor", business_id="audit", input_hash="key",
                     worker_attempts={"competitor": manager.MAX_RETRIES},
                     niche_analysis=reports["niche"])
        with patch.object(competitor, "seo_search") as tool, patch.object(
            competitor, "structured_llm"
        ) as model, patch.object(manager, "save_agent_result", AsyncMock()) as save:
            tool.ainvoke = AsyncMock(return_value={"results": [{"url": "https://example.invalid"}]})
            model.with_structured_output.return_value.ainvoke = AsyncMock(
                return_value=reports["competitor"])
            result = await manager.analysis_worker(state)
            self.assertEqual(result["worker_results"]["competitor"]["status"], "success")
            tool.ainvoke.return_value = {"results": [{"url": "https://unrelated.invalid"}]}
            failed = await manager.analysis_worker(state)
            self.assertEqual(failed["worker_results"]["competitor"]["status"], "failed")
            save.assert_awaited_once()

    def test_model_cache_and_worker_visibility(self):
        old = manager.generate_agent_input_hash("seo", {})
        with patch.dict(os.environ, STUDIO_STRUCTURED_MODEL="test/new"):
            self.assertNotEqual(old, manager.generate_agent_input_hash("seo", {}))
        job = {}
        track(job, "wireframe", {"wireframe": {"page_wireframes": [{"page_id": "faq"}]}})
        self.assertEqual(len(job["page_tasks"]), 3)
        track(job, "page_worker", {"page_tasks": {"content:faq": dict(
            page_id="faq", agent_name="content", result="private", attempt=1)}})
        self.assertNotIn("private", str(job))
        self.assertEqual(job["page_tasks"]["content:faq"]["status"], "done")

    def test_role_filter(self):
        reports = memory.summaries(examples(demo.EXAMPLE))
        self.assertEqual(set(reports), set(memory.FIELDS))
        rows = {"research:" + k: retrieval.Source(k, "research", "", v)
                for k, v in reports.items()}
        rows["other"] = retrieval.Source("other", "copy", "contact", "unrelated")
        site = SimpleNamespace(records=rows, scores=dict.fromkeys(rows))
        notes = memory.evidence(site, "design", "home")
        self.assertEqual(set(notes), {"research:competitor", "research:audience"})
        self.assertLessEqual(sum(map(len, notes.values())), 1000)


class ReviewAudit(Flow, unittest.TestCase):
    def test_replan_pages(self):
        self.open_client("demo")
        self.wait(self.client.post("/api/projects", json={"text":
            "Name: Arlo | Niche: Coffee shop | Description: Coffee. Pages: Home, Contact."}), "review")
        self.assertEqual(self.reply("revise", "Pages: Home, Home").status_code, 422)
        self.wait(self.reply("revise", "Green. Pages: Home, Menu, About."), "review")
        self.wait(self.reply("approve"), "ready")
        self.assertEqual(set(self.job["pages"]), {"home", "menu", "about"})

    def test_readiness_failure_and_cookie(self):
        self.open_client("demo")
        from app.api import app
        with patch.dict(os.environ, STUDIO_SECURE_COOKIE="1"):
            self.client.cookies.clear()
            self.assertIn("Secure", self.client.get("/api/session").headers["set-cookie"])
        with patch.object(app.state, "mode", "live"), patch(
            "app.database.projects.readiness", side_effect=ConnectionError("private")
        ):
            response = self.client.get("/api/health")
            self.assertEqual(response.status_code, 503)
            self.assertFalse(response.json()["database"])
            self.assertNotIn("private", response.text)
