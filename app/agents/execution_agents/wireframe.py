
# import json

# from app.utils.llm import research_llm

# from app.schemas.wireframe_schema import WireframeOutput

# from app.system_prompts.wireframe_prompt import (
#     WIREFRAME_SYSTEM_PROMPT
# )


# wireframe_llm = research_llm.with_structured_output(
#     WireframeOutput
# )


# def serialize_input(data):

#     if hasattr(data, "model_dump"):
#         data = data.model_dump(mode="json")

#     return json.dumps(
#         data,
#         indent=2,
#         ensure_ascii=False,
#         default=str,
#     )


# async def wireframe_agent(
#     business_information: str,
#     niche_analysis,
#     audience_analysis,
#     competitor_analysis,
#     seo_analysis,
#     brand_guidelines,
# ) -> WireframeOutput:

#     input_data = {
#         "business_information": business_information,
#         "niche_analysis": niche_analysis,
#         "audience_analysis": audience_analysis,
#         "competitor_analysis": competitor_analysis,
#         "seo_analysis": seo_analysis,
#         "brand_guidelines": brand_guidelines,
#     }

#     response = await wireframe_llm.ainvoke(
#         [
#             {
#                 "role": "system",
#                 "content": WIREFRAME_SYSTEM_PROMPT,
#             },
#             {
#                 "role": "user",
#                 "content": f"""
#                 Generate a complete website sitemap and
#                 page-level wireframe using the following
#                 business research and brand guidelines.

#                 The brand guidelines have already been generated.
#                 Use them as the source of truth for the
#                 website's visual direction.

#                 Input data:

#                 {serialize_input(input_data)}
#                 """
#             }
#         ]
#     )

#     return response



# import json

# from app.utils.llm import structured_llm
# from app.schemas.wireframe_schema import WireframeOutput
# from app.system_prompts.wireframe_prompt import WIREFRAME_SYSTEM_PROMPT


# # --------------------------------------------------
# # Input Serialization
# # --------------------------------------------------

# def serialize_input(data):
#     """
#     Convert Pydantic models or dictionaries into JSON text.
#     """

#     if hasattr(data, "model_dump"):
#         data = data.model_dump(mode="json")

#     return json.dumps(
#         data,
#         indent=2,
#         ensure_ascii=False,
#         default=str,
#     )


# # --------------------------------------------------
# # Wireframe Structured Output Generator
# # --------------------------------------------------

# wireframe_structured_llm = structured_llm.with_structured_output(
#     WireframeOutput,
#     method="json_schema",
#     strict=True,
# )


# # --------------------------------------------------
# # Wireframe Agent
# # --------------------------------------------------

# async def wireframe_agent(
#     business_information: str,
#     niche_analysis,
#     audience_analysis,
#     competitor_analysis,
#     seo_analysis,
#     brand_guidelines,
#     revision_feedback: str | None = None,
# ) -> WireframeOutput:

#     input_data = {
#         "business_information": business_information,
#         "niche_analysis": niche_analysis,
#         "audience_analysis": audience_analysis,
#         "competitor_analysis": competitor_analysis,
#         "seo_analysis": seo_analysis,
#         "brand_guidelines": brand_guidelines,
#     }

#     user_prompt = f"""
# Generate a complete website sitemap and page-level wireframes
# using the supplied business research and brand guidelines.

# INPUT DATA:
# {serialize_input(input_data)}

# HUMAN REVISION FEEDBACK:
# {revision_feedback or "No revision requested. Generate the initial wireframe."}

# Requirements:
# - Use the brand guidelines as the source of truth for visual direction.
# - Align the sitemap with the business goals and target audience.
# - Use SEO findings when defining page structure and content sections.
# - Consider competitor gaps when planning website features.
# - Give every page and section a clear purpose.
# - Keep the page structure practical and relevant to the business.
# - Avoid unnecessary pages and repeated sections.
# - Follow the WireframeOutput schema and its field limits.
# - Preserve existing correct findings when applying revision feedback.
# """

#     response = await wireframe_structured_llm.ainvoke(
#         [
#             {
#                 "role": "system",
#                 "content": WIREFRAME_SYSTEM_PROMPT,
#             },
#             {
#                 "role": "user",
#                 "content": user_prompt,
#             },
#         ]
#     )

#     if not isinstance(response, WireframeOutput):
#         raise ValueError(
#             "Wireframe generation did not return the expected Pydantic model."
#         )

#     return response



import json
from typing import Any

from app.utils.llm import structured_llm

from app.schemas.wireframe_schema import WireframeOutput

from app.system_prompts.wireframe_prompt import (
    WIREFRAME_SYSTEM_PROMPT,
    WIREFRAME_REVISION_INSTRUCTIONS,
)


# =====================================================
# INPUT SERIALIZATION
# =====================================================

def to_json_compatible(value: Any) -> Any:
    """Recursively convert nested Pydantic models into JSON data."""

    if hasattr(value, "model_dump"):
        return to_json_compatible(
            value.model_dump(mode="json")
        )

    if isinstance(value, dict):
        return {
            key: to_json_compatible(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [
            to_json_compatible(item)
            for item in value
        ]

    return value


def serialize_input(data: Any) -> str:

    return json.dumps(
        to_json_compatible(data),
        indent=2,
        ensure_ascii=False,
        default=str,
    )


# =====================================================
# STRUCTURED OUTPUT GENERATOR
# =====================================================

# The entire multi-page wireframe is one response. Other workers keep their smaller budget.
wireframe_structured_llm = structured_llm.model_copy(update={"max_tokens": 12000}).with_structured_output(
    WireframeOutput,
    method="json_schema",
    strict=True,
)


# =====================================================
# WIREFRAME AGENT
# =====================================================

async def wireframe_agent(
    business_information: str,
    niche_analysis,
    audience_analysis,
    competitor_analysis,
    seo_analysis,
    brand_guidelines,
    revision_feedback: str | None = None,
) -> WireframeOutput:

    print("\nStarting Website Architecture / Wireframe Agent...")

    # -------------------------------------------------
    # 1. Prepare all business context
    # -------------------------------------------------

    input_data = {
        "business_information": business_information,

        "niche_analysis": niche_analysis,

        "audience_analysis": audience_analysis,

        "competitor_analysis": competitor_analysis,

        "seo_analysis": seo_analysis,

        "approved_brand_guidelines": brand_guidelines,
    }

    context = serialize_input(input_data)

    # -------------------------------------------------
    # 2. Prepare revision instructions
    # -------------------------------------------------

    if revision_feedback:

        revision_context = f"""
{WIREFRAME_REVISION_INSTRUCTIONS}

USER FEEDBACK:
{revision_feedback}
"""

    else:

        revision_context = """
No revision requested.

Create the initial complete website wireframe.
"""

    # -------------------------------------------------
    # 3. Prepare user prompt
    # -------------------------------------------------

    user_prompt = f"""
Create a complete and dynamic website wireframe.

BUSINESS AND ANALYSIS CONTEXT:
{context}

REVISION INSTRUCTIONS:
{revision_context}

IMPORTANT REQUIREMENTS:

1. Determine the sitemap dynamically from the
   specific business and its requirements.

2. Generate one page_wireframes entry for every
   sitemap page.

3. Every page must contain ordered sections.

4. Every section must include:
   - Unique section_id
   - Section purpose
   - UI components
   - Content requirements
   - Design requirements
   - Image requirements
   - CTA requirements where appropriate

5. Every image requirement must include:
   - Unique asset_id
   - Subject description
   - Search keywords
   - Visual style
   - Preferred aspect ratio
   - Placement
   - Alt text guidance

6. Include page-level SEO requirements using the
   supplied SEO analysis.

7. Define global header, footer and reusable components.

8. Follow the approved brand guidelines.

9. Keep layout descriptions separate from brand
   colors and typography decisions. The Design Agent
   will define the global design system.

10. Do not assume the business needs e-commerce
    functionality unless its business model requires it.

11. Do not invent unsupported business information.

12. Make the output useful for the downstream
    Content Agent, Design Agent and Image Agent.

13. Ensure all page, section and asset IDs are unique.

14. Verify that every sitemap page has exactly one
    corresponding page wireframe.

Return the complete WireframeOutput.
"""

    # -------------------------------------------------
    # 4. Generate structured wireframe
    # -------------------------------------------------

    print("\nGenerating complete page-by-page wireframes...")

    response = await wireframe_structured_llm.ainvoke(
        [
            {
                "role": "system",
                "content": WIREFRAME_SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": user_prompt,
            },
        ]
    )

    # -------------------------------------------------
    # 5. Validate output
    # -------------------------------------------------

    if isinstance(response, dict):

        response = WireframeOutput.model_validate(response)

    if not isinstance(response, WireframeOutput):

        raise ValueError(
            "Wireframe Agent did not return the expected "
            "WireframeOutput model."
        )

    # Cross-field validation runs when the model is created.
    # Check page coverage again for a clear diagnostic.
    sitemap_page_ids = {
        page.page_id
        for page in response.sitemap
    }

    wireframe_page_ids = {
        page.page_id
        for page in response.page_wireframes
    }

    if sitemap_page_ids != wireframe_page_ids:

        missing = sitemap_page_ids - wireframe_page_ids

        raise ValueError(
            "Incomplete page wireframes. Missing: "
            + ", ".join(sorted(missing))
        )

    # -------------------------------------------------
    # 6. Execution summary
    # -------------------------------------------------

    total_sections = sum(
        len(page.sections)
        for page in response.page_wireframes
    )

    total_images = sum(
        len(section.image_requirements)
        for page in response.page_wireframes
        for section in page.sections
    )

    print("\nWireframe Agent completed successfully.")

    print(f"Total pages: {len(response.sitemap)}")

    print(
        f"Generated page wireframes: "
        f"{len(response.page_wireframes)}"
    )

    print(f"Total sections: {total_sections}")

    print(f"Total image requirements: {total_images}")

    print("\nPage breakdown:")

    for page in response.page_wireframes:

        print(
            f"- {page.page_name}: "
            f"{len(page.sections)} sections"
        )

    return response
