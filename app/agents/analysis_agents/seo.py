# import os
# from dotenv import load_dotenv
# load_dotenv()
# from tavily import TavilyClient
# from langchain.tools import tool
# from langchain.agents import create_agent
# from app.utils.llm import fast_llm
# from app.schemas.seo_schema import SEOAnalysisReport
# from app.system_prompts.SEO_prompt import SEO_SYSTEM_PROMPT

# tavily = TavilyClient(
#     api_key=os.environ["TAVILY_API_KEY"]
# )

# @tool
# def seo_search(query: str) -> dict:
#     """
#     Search the web for SEO keywords, search intent,
#     local SEO opportunities, customer questions,
#     and content ideas.
#     """
#     response = tavily.search(
#         query=query,
#         search_depth="advanced",
#         max_results=5
#     )

#     return {
#         "query": query,
#         "results": [
#             {
#                 "title": item.get("title"),
#                 "url": item.get("url"),
#                 "content": item.get("content")
#             }
#             for item in response.get("results", [])
#         ]
#     }

# seo_research_agent = create_agent(
#     model=fast_llm,
#     tools=[seo_search],
#     system_prompt=SEO_SYSTEM_PROMPT
# )

# seo_structured_llm = fast_llm.with_structured_output(
#     SEOAnalysisReport,
#     method="json_schema",
#     strict =True ,
# )

# async def seo_analyzer(niche_analysis , revision_feedback: str | None = None,):

#     niche_data = niche_analysis.model_dump_json(indent=2)

#     research_result = await seo_research_agent.ainvoke({
#         "messages": [
#             {
#                 "role": "user",
#                 "content": f"""
#                 Perform SEO research for this business.

#                 Use the following Niche Analysis as context.

#                 NICHE ANALYSIS:
#                 {niche_data}

#                 Research:
#                 1. Primary and secondary keywords.
#                 2. Long-tail keywords.
#                 3. Local SEO opportunities.
#                 4. Search intent.
#                 5. Customer search questions.
#                 6. Content opportunities.
#                 7. On-page SEO opportunities.
#                 8. Technical SEO recommendations.

#                 Use Tavily search.
#                 Prioritize the supplied business location.
#                 Do not invent keyword metrics.
#                 Preserve useful source URLs.
#                 """
#             }
#         ]
#     })

#     research_content = research_result["messages"][-1].content

#     response = await seo_structured_llm.ainvoke([
#         {
#             "role": "system",
#             "content": """
#             Convert the SEO research into the
#             SEOAnalysisReport schema.

#             Rules:
#             - Preserve research findings.
#             - Do not invent search volume, CPC,
#               keyword difficulty, or rankings.
#             - Preserve source URLs.
#             - Follow the Pydantic schema exactly.
#             - Keep recommendations actionable.
#             """
#         },
#         {
#             "role": "user",
#             "content": f"""
#             NICHE ANALYSIS:
#             {niche_data}

#             SEO RESEARCH:
#             {research_content}

#             Human feedback for revision:
#             {revision_feedback or "No revision requested. Perform the initial analysis."}

#             If feedback is provided, revise your previous analysis
#             according to it. Preserve correct findings and do not
#             invent unsupported information.
#             """
#         }
#     ])

#     return response



import os

from dotenv import load_dotenv
from tavily import TavilyClient
from langchain.tools import tool
from langchain.agents import create_agent

from app.utils.llm import research_llm, structured_llm
from app.schemas.seo_schema import SEOAnalysisReport
from app.system_prompts.SEO_prompt import SEO_SYSTEM_PROMPT


load_dotenv()

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

if not TAVILY_API_KEY:
    raise ValueError("TAVILY_API_KEY is missing from environment variables.")

tavily = TavilyClient(api_key=TAVILY_API_KEY)


# --------------------------------------------------
# SEO Research Tool
# --------------------------------------------------

@tool
def seo_search(query: str) -> dict:
    """
    Search for SEO keywords, search intent, local SEO
    opportunities, customer questions, and content ideas.
    """

    response = tavily.search(
        query=query,
        search_depth="advanced",
        max_results=3,
    )

    return {
        "query": query,
        "results": [
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "content": (item.get("content") or "")[:1200],
            }
            for item in response.get("results", [])
        ],
    }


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
