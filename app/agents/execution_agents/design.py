from typing import Any

from app.agents.execution_agents.generation import generate
from app.schemas.design_schema import DesignOutput, PageDesign
from app.system_prompts.design_prompt import DESIGN_SYSTEM_PROMPT, PAGE_DESIGN_PROMPT


async def design_agent(context: dict[str, Any]) -> DesignOutput | PageDesign:
    if context.get("page_task"):
        return await generate(context, PAGE_DESIGN_PROMPT, PageDesign)
    return await generate(context, DESIGN_SYSTEM_PROMPT, DesignOutput)
