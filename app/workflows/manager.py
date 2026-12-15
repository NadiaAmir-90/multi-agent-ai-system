import asyncio
from app.agents.analysis_agents.niche import niche_analyzer
from app.agents.analysis_agents.audience import audience_analyser
from app.agents.analysis_agents.competitor import competitor_analyzer
from app.agents.analysis_agents.seo import seo_analyzer

async def manager_agent(business_information: str):

    print("\nStarting Niche Analysis...")
    niche_result = await niche_analyzer(business_information)
    print("Niche Analysis completed.")
    print("\nStarting Audience, Competitor and SEO Analysis...")

    audience_task = audience_analyser(niche_result)
    competitor_task = competitor_analyzer(niche_result)
    seo_task = seo_analyzer(niche_result)
    audience_result, competitor_result, seo_result = await asyncio.gather(
        audience_task,
        competitor_task,
        seo_task
    )
    print("\nAll analysis agents completed.")

    final_result = {
        "niche_analysis": niche_result,
        "audience_analysis": audience_result,
        "competitor_analysis": competitor_result,
        "seo_analysis": seo_result
    }

    return final_result
