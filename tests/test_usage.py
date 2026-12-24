import asyncio
import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx
from pydantic import BaseModel

from app.utils import llm, usage


class Item(BaseModel):
    name: str


class TokenTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        budget = llm._Budget()
        budget.interval = 0
        self.enterContext(patch.object(llm, "_budget", budget))
        self.calls = []
        self.pid = uuid4().hex

        async def fake(client, request, **kwargs):
            self.calls.append(request)
            payload = json.loads(request.content)
            if "gemma" in payload["model"]:
                return httpx.Response(
                    404, request=request, json={"error": {"message": "missing"}}
                )
            message = {"role": "assistant", "content": "ok"}
            if "tools" in payload:
                message.update(
                    content=None,
                    tool_calls=[
                        dict(
                            type="function",
                            id="test",
                            function={"name": "Item", "arguments": '{"name":"test"}'},
                        )
                    ],
                )
            return httpx.Response(
                200,
                request=request,
                json={
                    "model": "actual/model",
                    "id": "chatcmpl-test",
                    "object": "chat.completion",
                    "created": 123,
                    "provider": "test",
                    "usage": {
                        "prompt_tokens": 7,
                        "completion_tokens": 3,
                        "total_tokens": 10,
                    },
                    "choices": [
                        dict(
                            index=0,
                            finish_reason=(
                                "tool_calls" if "tools" in payload else "stop"
                            ),
                            message=message,
                        )
                    ],
                },
            )

        self.enterContext(patch.object(httpx.AsyncClient, "send", fake))

    async def test_fallback_missing_and_structured_concurrent(self):
        async def call(page_id):
            with usage.agent_scope("content", page_id, 2) as records:
                value = await llm.structured_llm.with_structured_output(
                    Item, method="function_calling"
                ).ainvoke("test")
                self.assertEqual(value.name, "test")
                self.assertEqual(len(records), 1)
                self.assertEqual(next(iter(records.values()))["page_id"], page_id)

        async with usage.project_scope(self.pid, "thread", durable=False) as session:
            with usage.agent_scope("niche"):
                await llm.fast_llm.ainvoke("test")
            await asyncio.gather(*(call(str(i)) for i in range(6)))
        rows = list(session.records.values())
        self.assertEqual(len(rows), len(self.calls))
        self.assertEqual(rows[0]["status"], "error")
        self.assertIsNone(rows[0]["total_tokens"])
        summary = usage.summarize(rows + rows)
        self.assertEqual(summary["by_model"]["actual/model"]["total_tokens"], 70)
        self.assertEqual(summary["by_agent"]["content"]["calls"], 6)
        self.assertTrue(rows[1]["is_fallback"])
        self.assertEqual(summary["retries"]["total_tokens"], 70)
        self.assertEqual(summary["project"]["unknown_totals"], 1)

    def test_metadata_and_sdk_retry(self):
        self.assertEqual(
            usage.normalize({"usage": {"input_tokens": 0, "output_tokens": 4}})[
                "total_tokens"
            ],
            4,
        )
        req = httpx.Request(
            "POST", "https://example.com", headers={"x-stainless-retry-count": "1"}
        )
        with usage.agent_scope("design"):
            row = usage.capture(
                req,
                httpx.Response(500, json={"usageMetadata": {"totalTokenCount": 5}}),
                "primary",
            )
        self.assertEqual(row["total_tokens"], 5)
        self.assertTrue(row["is_retry"])
        self.assertIsNone(row["input_tokens"])

    @unittest.skipUnless(os.getenv("TEST_CHECKPOINT_DSN"), "needs isolated test DB")
    async def test_durable_and_idempotent(self):
        with patch.dict(os.environ, DATABASE_URL=os.environ["TEST_CHECKPOINT_DSN"]):
            async with usage.project_scope(self.pid, "persisted"):
                with usage.agent_scope("wireframe"):
                    await llm.structured_llm.ainvoke("test")
            saved = usage.project_usage(self.pid)
            self.assertEqual(len(saved["calls"]), 1)
            self.assertEqual(saved["calls"][0]["workflow_thread_id"], "persisted")

    async def test_actual_sdk_retry(self):
        count = 0

        async def respond(_, request, **kwargs):
            nonlocal count
            count += 1
            if count == 1:
                return httpx.Response(
                    503,
                    request=request,
                    headers={"retry-after-ms": "10"},
                    json={"error": {"message": "busy"}, "usage": {"total_tokens": 1}},
                )
            return httpx.Response(
                200,
                request=request,
                json={
                    "model": "actual/model",
                    "id": "chatcmpl-test",
                    "object": "chat.completion",
                    "created": 123,
                    "usage": {
                        "prompt_tokens": 3,
                        "completion_tokens": 2,
                        "total_tokens": 5,
                    },
                    "choices": [
                        dict(
                            index=0,
                            finish_reason="stop",
                            message=dict(role="assistant", content="ok"),
                        )
                    ],
                },
            )

        with (
            patch.object(httpx.AsyncClient, "send", respond),
            usage.agent_scope("seo") as records,
        ):
            await llm.structured_llm.ainvoke("test")
        rows = list(records.values())
        self.assertEqual([r["status"] for r in rows], ["error", "ok"])
        self.assertEqual(rows[-1]["sdk_retry"], 1)
        self.assertEqual(usage.summarize(rows)["project"]["total_tokens"], 6)

    async def test_concurrent_but_bounded(self):
        with patch.dict(os.environ, STUDIO_LLM_CONCURRENCY="2", STUDIO_LLM_RPM="15"):
            budget = llm._Budget()
        ongoing = peak = 0
        barrier = asyncio.Barrier(2)

        async def request():
            nonlocal ongoing, peak
            async with budget.acquire():
                ongoing += 1
                peak = max(peak, ongoing)
                await barrier.wait()
                ongoing -= 1

        async with asyncio.timeout(2):
            await asyncio.gather(*(request() for _ in range(6)))
        self.assertEqual(peak, 2)
