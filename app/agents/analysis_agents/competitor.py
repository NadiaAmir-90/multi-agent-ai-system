from app.utils.llm import research_llm
from app.schemas.competitor_schema import CompetitorAnalysisReport
from app.system_prompts.competitor_prompt import COMPETITOR_SYSTEM_PROMPT

# Convert the LLM response into the Pydantic schema
competitor_structured_llm = research_llm.with_structured_output(
    CompetitorAnalysisReport,
    method="json_schema",
    
)

async def competitor_analyzer(niche_analysis ,revision_feedback: str | None = None,):

    # Convert the Niche Analysis report into JSON
    niche_data = niche_analysis.model_dump_json(indent=2)

    response = await competitor_structured_llm.ainvoke(
        [
            {
                "role": "system",
                "content": COMPETITOR_SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": f"""
                Analyze the competitors for this business.

                Use the following Niche Analysis report as context:

                {niche_data}

                Identify potential direct and indirect competitors.
                Analyze their business positioning, strengths,
                weaknesses, and website strategies.

                Return the result using the required structured schema.

                Human feedback for revision:
                {revision_feedback or "No revision requested. Perform the initial analysis."}

                If feedback is provided, revise your previous analysis
                according to it. Preserve correct findings and do not
                invent unsupported information.
                """
            }
        ]
    )

    return response