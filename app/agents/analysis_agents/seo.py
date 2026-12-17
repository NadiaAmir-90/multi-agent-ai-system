import os
from dotenv import load_dotenv
load_dotenv()
from tavily import TavilyClient
from langchain.tools import tool
from langchain.agents import create_agent
from app.utils.llm import fast_llm
from app.schemas.seo_schema import SEOAnalysisReport
from app.system_prompts.SEO_prompt import SEO_SYSTEM_PROMPT

tavily = TavilyClient(
    api_key=os.environ["TAVILY_API_KEY"]
)

@tool
def seo_search(query: str) -> dict:
    """
    Search the web for SEO keywords, search intent,
    local SEO opportunities, customer questions,
    and content ideas.
    """
    response = tavily.search(
        query=query,
        search_depth="advanced",
        max_results=5
    )

    return {
        "query": query,
        "results": [
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "content": item.get("content")
            }
            for item in response.get("results", [])
        ]
    }

seo_research_agent = create_agent(
    model=fast_llm,
    tools=[seo_search],
    system_prompt=SEO_SYSTEM_PROMPT
)

seo_structured_llm = fast_llm.with_structured_output(
    SEOAnalysisReport,
    method="json_schema",   
)

async def seo_analyzer(niche_analysis , revision_feedback: str | None = None,):

    niche_data = niche_analysis.model_dump_json(indent=2)

    research_result = await seo_research_agent.ainvoke({
        "messages": [
            {
                "role": "user",
                "content": f"""
                Perform SEO research for this business.

                Use the following Niche Analysis as context.

                NICHE ANALYSIS:
                {niche_data}

                Research:
                1. Primary and secondary keywords.
                2. Long-tail keywords.
                3. Local SEO opportunities.
                4. Search intent.
                5. Customer search questions.
                6. Content opportunities.
                7. On-page SEO opportunities.
                8. Technical SEO recommendations.

                Use Tavily search.
                Prioritize the supplied business location.
                Do not invent keyword metrics.
                Preserve useful source URLs.
                """
            }
        ]
    })

    research_content = research_result["messages"][-1].content

    response = await seo_structured_llm.ainvoke([
        {
            "role": "system",
            "content": """
            Convert the SEO research into the
            SEOAnalysisReport schema.

            Rules:
            - Preserve research findings.
            - Do not invent search volume, CPC,
              keyword difficulty, or rankings.
            - Preserve source URLs.
            - Follow the Pydantic schema exactly.
            - Keep recommendations actionable.
            """
        },
        {
            "role": "user",
            "content": f"""
            NICHE ANALYSIS:
            {niche_data}

            SEO RESEARCH:
            {research_content}

            Human feedback for revision:
            {revision_feedback or "No revision requested. Perform the initial analysis."}

            If feedback is provided, revise your previous analysis
            according to it. Preserve correct findings and do not
            invent unsupported information.
            """
        }
    ])

    return response