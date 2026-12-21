# from app.system_prompts.audience_prompt import AUDIENCE_SYSTEM_PROMPT
# from app.schemas.audience_schema import AudienceAnalysis
# from app.utils.llm import fast_llm

# audience_agent = fast_llm.with_structured_output(
#     AudienceAnalysis,
#     method="json_schema",
#     strict =True ,
#     )

# async def audience_analyser(niche_analysis , revision_feedback: str | None = None,):
#     niche_data = niche_analysis.model_dump_json(indent=2)

#     response = await audience_agent.ainvoke([
#         {
#             "role": "system",
#             "content": AUDIENCE_SYSTEM_PROMPT
#         },
#         {
#             "role": "user",
#             "content": f"""
#             Analyze the target audience based on the following
#             Niche Analysis.

#             Use this analysis as your business context.
#             Do not repeat the niche analysis.

#             Niche Analysis:
#             {niche_data}

#             Human feedback for revision:
#             {revision_feedback or "No revision requested. Perform the initial analysis."}

#             If feedback is provided, revise your previous analysis
#             according to it. Preserve correct findings and do not
#             invent unsupported information.
#             """
#         }
#     ])

#     return response



from app.system_prompts.audience_prompt import AUDIENCE_SYSTEM_PROMPT
from app.schemas.audience_schema import AudienceAnalysis
from app.utils.llm import structured_llm


# Generate structured audience analysis
audience_structured_llm = structured_llm.with_structured_output(
    AudienceAnalysis,
    method="json_schema",
    strict=True,
)


async def audience_analyzer(
    niche_analysis,
    revision_feedback: str | None = None,
) -> AudienceAnalysis:

    # Convert niche analysis into JSON context
    niche_data = niche_analysis.model_dump_json(indent=2)

    user_prompt = f"""
Analyze the target audience using the following business context.

NICHE ANALYSIS:
{niche_data}

REVISION FEEDBACK:
{revision_feedback or "No revision requested. Perform the initial analysis."}

Requirements:
- Identify the primary audience and relevant secondary audiences.
- Analyze their needs, pain points, motivations, and buying behavior.
- Identify suitable marketing channels and purchase decision factors.
- Recommend relevant content and design preferences.
- Base findings on the supplied business context.
- Do not invent unsupported demographic facts.
- Follow the required output schema and its field limits.
"""

    response = await audience_structured_llm.ainvoke(
        [
            {
                "role": "system",
                "content": AUDIENCE_SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": user_prompt,
            },
        ]
    )

    if not isinstance(response, AudienceAnalysis):
        raise ValueError(
            "Audience analysis did not return the expected Pydantic model."
        )

    return response
