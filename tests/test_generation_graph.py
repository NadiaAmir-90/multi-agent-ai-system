import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from pydantic import BaseModel

from app.graphs.generation_graphs import website_generation as workflow


class Output(BaseModel):
    name: str


class GenerationGraphTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.names = workflow.GENERATION_WORKERS
        contexts = {name: {"name": name} for name in self.names}
        self.enterContext(
            patch.object(workflow, "build_generation_contexts", return_value=contexts)
        )
        self.agents = self.enterContext(patch.dict(workflow.AGENT_REGISTRY, clear=True))
        self.graph = workflow.build_generation_round()

    async def test_concurrent_workers_and_single_join(self):
        barrier = asyncio.Barrier(3)

        async def worker(context):
            await barrier.wait()
            return Output(**context)

        self.agents.update(dict.fromkeys(self.names, worker))
        async with asyncio.timeout(5):
            updates = [
                update
                async for update in self.graph.astream(
                    {"business_id": "test"}, stream_mode="updates"
                )
            ]
        self.assertEqual(len(updates), 4)
        self.assertEqual(
            updates[-1],
            {"collect_generation_results": {"pending_generation_workers": []}},
        )
        results = {}
        for update in updates[:-1]:
            results.update(update["generation_worker"]["generation_results"])
        self.assertEqual(results, {name: {"name": name} for name in self.names})

    async def test_failure_and_selective_second_round(self):
        for name in self.names:
            self.agents[name] = AsyncMock(return_value=Output(name=name))
        self.agents["design"].side_effect = RuntimeError("private provider details")
        state = await self.graph.ainvoke({"business_id": "test"})
        self.assertEqual(state["pending_generation_workers"], ["design"])
        self.assertEqual(set(state["generation_results"]), {"content", "image"})
        self.assertNotIn("private", state["generation_errors"]["design"])
        self.agents["design"].side_effect = None
        state = await self.graph.ainvoke(state)
        self.assertEqual(state["pending_generation_workers"], [])
        self.assertEqual(
            state["generation_attempts"], dict(content=1, design=2, image=1)
        )
        self.assertIsNone(state["generation_errors"]["design"])
        self.assertEqual(set(state["generation_results"]), set(self.names))
        self.agents["content"].assert_awaited_once()
        self.agents["image"].assert_awaited_once()

    async def test_completed_state_skips_workers(self):
        state = await self.graph.ainvoke(
            {
                "pending_generation_workers": [],
                "generation_results": {name: {"name": name} for name in self.names},
            }
        )
        self.assertEqual(state["pending_generation_workers"], [])
        self.assertFalse(state.get("generation_attempts"))
