from typing import Any

from app.agents.execution_agents.generation import generate
from app.schemas.design_schema import DesignOutput
from app.system_prompts.design_prompt import DESIGN_SYSTEM_PROMPT


async def design_agent(context: dict[str, Any]) -> DesignOutput:
    return await generate(context, DESIGN_SYSTEM_PROMPT, DesignOutput)
