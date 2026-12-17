from app.system_prompts.audience_prompt import AUDIENCE_SYSTEM_PROMPT
from app.schemas.audience_schema import AudienceAnalysis
from app.utils.llm import fast_llm

audience_agent = fast_llm.with_structured_output(AudienceAnalysis,method="json_schema")

async def audience_analyser(niche_analysis , revision_feedback: str | None = None,):
    niche_data = niche_analysis.model_dump_json(indent=2)

    response = await audience_agent.ainvoke([
        {
            "role": "system",
            "content": AUDIENCE_SYSTEM_PROMPT
        },
        {
            "role": "user",
            "content": f"""
            Analyze the target audience based on the following
            Niche Analysis.

            Use this analysis as your business context.
            Do not repeat the niche analysis.

            Niche Analysis:
            {niche_data}

            Human feedback for revision:
            {revision_feedback or "No revision requested. Perform the initial analysis."}

            If feedback is provided, revise your previous analysis
            according to it. Preserve correct findings and do not
            invent unsupported information.
            """
        }
    ])

    return response