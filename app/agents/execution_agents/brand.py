# # app/agents/brand_agent/brand.py

# import json

# from app.utils.llm import fast_llm
# from app.system_prompts.brand_prompt import BRAND_SYSTEM_PROMPT
# from app.schemas.brand_schema import BrandGuidelines


# def serialize_input(data) -> str:
#     """
#     Convert Pydantic models or dictionaries into JSON text.
#     """
#     if hasattr(data, "model_dump"):
#         data = data.model_dump()

#     return json.dumps(
#         data,
#         indent=2,
#         ensure_ascii=False,
#         default=str
#     )


# brand_llm = fast_llm.with_structured_output(BrandGuidelines)


# async def brand_guidelines_agent(
#     business_information: str,
#     niche_analysis,
#     audience_analysis,
#     competitor_analysis,
#     seo_analysis,
# ) -> BrandGuidelines:

#     input_data = {
#         "business_information": business_information,
#         "niche_analysis": niche_analysis,
#         "audience_analysis": audience_analysis,
#         "competitor_analysis": competitor_analysis,
#         "seo_analysis": seo_analysis,
#     }

#     response = await brand_llm.ainvoke([
#         ("system", BRAND_SYSTEM_PROMPT),
#         (
#             "human",
#             f"""
#             Create the brand guidelines using the following business
#             information and analysis reports.

#             {serialize_input(input_data)}
#             """
#         )
#     ])

#     return response



import json

from app.utils.llm import structured_llm
from app.system_prompts.brand_prompt import BRAND_SYSTEM_PROMPT
from app.schemas.brand_schema import BrandGuidelines


# --------------------------------------------------
# Input Serialization
# --------------------------------------------------

def serialize_input(data) -> str:
    """
    Convert Pydantic models or dictionaries into JSON text.
    """

    if hasattr(data, "model_dump"):
        data = data.model_dump(mode="json")

    return json.dumps(
        data,
        indent=2,
        ensure_ascii=False,
        default=str,
    )


# --------------------------------------------------
# Brand Structured Output Generator
# --------------------------------------------------

brand_structured_llm = structured_llm.with_structured_output(
    BrandGuidelines,
    method="json_schema",
    strict=True,
)


# --------------------------------------------------
# Brand Guidelines Agent
# --------------------------------------------------

async def brand_guidelines_agent(
    business_information: str,
    niche_analysis,
    audience_analysis,
    competitor_analysis,
    seo_analysis,
    revision_feedback: str | None = None,
    previous_brand: dict | None = None,
) -> BrandGuidelines:

    input_data = {
        "previous_brand": previous_brand,
        "business_information": business_information,
        "niche_analysis": niche_analysis,
        "audience_analysis": audience_analysis,
        "competitor_analysis": competitor_analysis,
        "seo_analysis": seo_analysis,
    }

    user_prompt = f"""
Create comprehensive but concise brand guidelines
using the supplied business information and analysis reports.

BUSINESS AND ANALYSIS CONTEXT:
{serialize_input(input_data)}

HUMAN REVISION FEEDBACK:
{revision_feedback or "No revision requested. Create the initial brand guidelines."}

Requirements:
- Maintain consistency with the business identity and niche.
- Align brand positioning with the target audience.
- Use competitor findings to identify differentiation opportunities.
- Consider SEO findings when defining brand messaging.
- Define a coherent visual identity and communication style.
- Avoid unsupported claims and unnecessary repetition.
- Follow the BrandGuidelines schema and its field limits.
- If feedback is provided, revise the guidelines accordingly
  while preserving correct findings.
"""

    response = await brand_structured_llm.ainvoke(
        [
            {
                "role": "system",
                "content": BRAND_SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": user_prompt,
            },
        ]
    )

    if not isinstance(response, BrandGuidelines):
        raise ValueError(
            "Brand generation did not return the expected Pydantic model."
        )

    return response
