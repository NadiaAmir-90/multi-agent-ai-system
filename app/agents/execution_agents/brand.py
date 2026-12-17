# app/agents/brand_agent/brand.py

import json

from app.utils.llm import fast_llm
from app.system_prompts.brand_prompt import BRAND_SYSTEM_PROMPT
from app.schemas.brand_schema import BrandGuidelines


def serialize_input(data) -> str:
    """
    Convert Pydantic models or dictionaries into JSON text.
    """
    if hasattr(data, "model_dump"):
        data = data.model_dump()

    return json.dumps(
        data,
        indent=2,
        ensure_ascii=False,
        default=str
    )


brand_llm = fast_llm.with_structured_output(BrandGuidelines)


async def brand_guidelines_agent(
    business_information: str,
    niche_analysis,
    audience_analysis,
    competitor_analysis,
    seo_analysis,
) -> BrandGuidelines:

    input_data = {
        "business_information": business_information,
        "niche_analysis": niche_analysis,
        "audience_analysis": audience_analysis,
        "competitor_analysis": competitor_analysis,
        "seo_analysis": seo_analysis,
    }

    response = await brand_llm.ainvoke([
        ("system", BRAND_SYSTEM_PROMPT),
        (
            "human",
            f"""
            Create the brand guidelines using the following business
            information and analysis reports.

            {serialize_input(input_data)}
            """
        )
    ])

    return response