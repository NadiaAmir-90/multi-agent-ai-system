import asyncio
from collections import deque
import os
import httpx
from contextlib import asynccontextmanager
from itertools import cycle
from app.utils import usage
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

if not OPENROUTER_API_KEY:
    raise ValueError("OPENROUTER_API_KEY is missing from environment variables")


class _Budget:
    """One async budget shared by every page, model, fallback and retry in a worker."""

    def __init__(self):
        self.slots = asyncio.Semaphore(
            max(1, int(os.getenv("STUDIO_LLM_CONCURRENCY", "2")))
        )
        self.rpm = max(1, int(os.getenv("STUDIO_LLM_RPM", "15")))
        self.interval = 60 / self.rpm
        self.gate = asyncio.Lock()
        self.starts = deque(maxlen=self.rpm)

    @asynccontextmanager
    async def acquire(self):
        async with self.slots:
            async with self.gate:
                clock = asyncio.get_running_loop().time
                if len(self.starts) == self.rpm:
                    wait = self.starts[0] + self.interval * self.rpm - clock()
                    if wait > 0:
                        await asyncio.sleep(wait)
                self.starts.append(clock())
            yield


_budget = _Budget()
_keys = cycle(
    dict.fromkeys(
        [
            OPENROUTER_API_KEY,
            *(
                k.strip()
                for k in os.getenv("OPENROUTER_API_KEYS", "").split(",")
                if k.strip()
            ),
        ]
    )
)


class _MeteredClient(httpx.AsyncClient):
    async def send(self, request, **kwargs):
        async with _budget.acquire():
            response = None
            if request.url.host == "openrouter.ai":
                request.headers["authorization"] = "Bearer " + next(_keys)
            try:
                response = await super().send(request, **kwargs)
                return response
            finally:
                row = usage.capture(request, response, self.requested_model)
                if row:
                    await asyncio.to_thread(usage.persist, row)


def make_openrouter_llm(
    model_name: str,
    max_tokens: int = 2048,
    temperature: float = 0,
):
    client = _MeteredClient(timeout=60)
    client.requested_model = model_name
    return init_chat_model(
        f"openai:{model_name}",
        http_async_client=client,
        base_url="https://openrouter.ai/api/v1",
        api_key=OPENROUTER_API_KEY,
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=1,
        timeout=60,
    )


# Lightweight tasks: simple reasoning and agent coordination
fast_llm = make_openrouter_llm(
    model_name="google/gemma-4-31b-it:free",
    max_tokens=2048,
).with_fallbacks(
    [
        make_openrouter_llm(
            "qwen/qwen3-next-80b-a3b-instruct:free",
            max_tokens=2048,
        ),
        make_openrouter_llm(
            "openrouter/free",
            max_tokens=2048,
        ),
    ]
)


# Research and complex analysis
research_llm = make_openrouter_llm(
    model_name="nvidia/nemotron-3-super-120b-a12b:free",
    max_tokens=4096,
).with_fallbacks(
    [
        make_openrouter_llm(
            "qwen/qwen3-next-80b-a3b-instruct:free",
            max_tokens=4096,
        ),
        make_openrouter_llm(
            "openrouter/free",
            max_tokens=4096,
        ),
    ]
)


# Structured output: Pydantic schemas and JSON generation
structured_llm = make_openrouter_llm(
    model_name=os.getenv("STUDIO_STRUCTURED_MODEL", "openai/gpt-4o-mini"),
    max_tokens=4096,
)
