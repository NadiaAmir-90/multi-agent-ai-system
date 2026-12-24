from langchain.agents import create_agent
from app.utils.llm import research_llm, structured_llm
from app.schemas.seo_schema import SEOAnalysisReport
from app.system_prompts.SEO_prompt import SEO_SYSTEM_PROMPT
from app.tools.research import seo_search


# --------------------------------------------------
# SEO Research Agent
# --------------------------------------------------

seo_research_agent = create_agent(
    model=research_llm,
    tools=[seo_search],
    system_prompt=SEO_SYSTEM_PROMPT,
)


# --------------------------------------------------
# SEO Structured Output Generator
# --------------------------------------------------

seo_structured_llm = structured_llm.with_structured_output(
    SEOAnalysisReport,
    method="json_schema",
    strict=True,
)


SEO_STRUCTURED_SYSTEM_PROMPT = """
You are an SEO Analysis Generator.

Your task is to convert the supplied business context
and SEO research into the SEOAnalysisReport schema.

Rules:
- Use the supplied research as the primary evidence.
- Do not invent search volume, CPC, keyword difficulty,
  rankings, or other unsupported metrics.
- Select relevant primary and secondary keywords.
- Assign appropriate search intent and recommended pages.
- Prioritize keywords relevant to the business location.
- Provide practical page-level SEO recommendations.
- Avoid duplicate keywords and recommendations.
- Follow all Pydantic schema fields and list limits.
- If evidence is insufficient, state reasonable assumptions.
- Return only the required structured output.
"""


# --------------------------------------------------
# SEO Analyzer
# --------------------------------------------------

async def seo_analyzer(
    niche_analysis,
    revision_feedback: str | None = None,
) -> SEOAnalysisReport:

    # Convert niche analysis into JSON
    niche_data = niche_analysis.model_dump_json(indent=2)

    # Step 1: Conduct SEO research
    research_result = await seo_research_agent.ainvoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": f"""
Perform SEO research for this business.

NICHE ANALYSIS:
{niche_data}

RESEARCH REQUIREMENTS:
1. Primary and secondary keywords.
2. Relevant long-tail keywords.
3. Local SEO opportunities.
4. Search intent.
5. Customer search questions.
6. Content opportunities.
7. On-page SEO opportunities.
8. Technical SEO recommendations.

REVISION FEEDBACK:
{revision_feedback or "No revision requested. Perform initial research."}

Instructions:
- Use Tavily search for relevant research.
- Prioritize the supplied business location.
- Do not invent keyword metrics or unsupported facts.
- Focus on findings relevant to this specific business.
- If feedback is provided, incorporate it into the research.
"""
                }
            ]
        }
    )

    research_content = research_result["messages"][-1].content

    # Step 2: Generate structured SEO analysis
    response = await seo_structured_llm.ainvoke(
        [
            {
                "role": "system",
                "content": SEO_STRUCTURED_SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": f"""
NICHE ANALYSIS:
{niche_data}

SEO RESEARCH:
{research_content}

HUMAN REVISION FEEDBACK:
{revision_feedback or "No revision requested. Perform initial analysis."}

Generate the final SEO analysis using the required schema.
Preserve supported findings and do not invent information.
"""
            },
        ]
    )

    if not isinstance(response, SEOAnalysisReport):
        raise ValueError(
            "SEO analysis did not return the expected Pydantic model."
        )

    return response
