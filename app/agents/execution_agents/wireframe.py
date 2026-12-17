
import json

from app.utils.llm import research_llm

from app.schemas.wireframe_schema import WireframeOutput

from app.system_prompts.wireframe_prompt import (
    WIREFRAME_SYSTEM_PROMPT
)


wireframe_llm = research_llm.with_structured_output(
    WireframeOutput
)


def serialize_input(data):

    if hasattr(data, "model_dump"):
        data = data.model_dump(mode="json")

    return json.dumps(
        data,
        indent=2,
        ensure_ascii=False,
        default=str,
    )


async def wireframe_agent(
    business_information: str,
    niche_analysis,
    audience_analysis,
    competitor_analysis,
    seo_analysis,
    brand_guidelines,
) -> WireframeOutput:

    input_data = {
        "business_information": business_information,
        "niche_analysis": niche_analysis,
        "audience_analysis": audience_analysis,
        "competitor_analysis": competitor_analysis,
        "seo_analysis": seo_analysis,
        "brand_guidelines": brand_guidelines,
    }

    response = await wireframe_llm.ainvoke(
        [
            {
                "role": "system",
                "content": WIREFRAME_SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": f"""
                Generate a complete website sitemap and
                page-level wireframe using the following
                business research and brand guidelines.

                The brand guidelines have already been generated.
                Use them as the source of truth for the
                website's visual direction.

                Input data:

                {serialize_input(input_data)}
                """
            }
        ]
    )

    return response