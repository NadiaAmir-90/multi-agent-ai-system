from app.system_prompts.audience_prompt import AUDIENCE_SYSTEM_PROMPT
from app.schemas.audience_schema import AudienceAnalysis
from app.utils.llm import llm

audience_agent = llm.with_structured_output(AudienceAnalysis)

async def audience_analyser(niche_analysis):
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
            """
        }
    ])

    return response