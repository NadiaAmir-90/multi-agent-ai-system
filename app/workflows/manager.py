# # import asyncio
# # from app.agents.analysis_agents.niche import niche_analyzer
# # from app.agents.analysis_agents.audience import audience_analyser
# # from app.agents.analysis_agents.competitor import competitor_analyzer
# # from app.agents.analysis_agents.seo import seo_analyzer

# # async def manager_agent(business_information: str):

# #     print("\nStarting Niche Analysis...")
# #     niche_result = await niche_analyzer(business_information)
# #     print("Niche Analysis completed.")
# #     print("\nStarting Audience, Competitor and SEO Analysis...")

# #     audience_task = audience_analyser(niche_result)
# #     competitor_task = competitor_analyzer(niche_result)
# #     seo_task = seo_analyzer(niche_result)
# #     audience_result, competitor_result, seo_result = await asyncio.gather(
# #         audience_task,
# #         competitor_task,
# #         seo_task
# #     )
# #     print("\nAll analysis agents completed.")

# #     final_result = {
# #         # "niche_analysis": niche_result,
# #         # "audience_analysis": audience_result,
# #         # "competitor_analysis": competitor_result,
# #         "seo_analysis": seo_result
# #     }

# #     return final_result


# # app/workflows/manager.py

# import asyncio

# from app.agents.analysis_agents.niche import niche_analyzer
# from app.agents.analysis_agents.audience import audience_analyser
# from app.agents.analysis_agents.competitor import competitor_analyzer
# from app.agents.analysis_agents.seo import seo_analyzer

# from app.agents.execution_agents.brand import brand_guidelines_agent


# async def manager_agent(business_information: str):

#     # STEP 1: Run niche analysis first
#     niche_result = await niche_analyzer(
#         business_information
#     )

#     # STEP 2: Run three analysis agents concurrently
#     audience_task = audience_analyser(niche_result)
#     competitor_task =  competitor_analyzer(niche_result)
#     seo_task =  seo_analyzer(niche_result)

#     (
#         audience_result,
#         competitor_result,
#         seo_result
#     ) = await asyncio.gather(
#         audience_task,
#         competitor_task,
#         seo_task
#     )

#     # # STEP 3: Run Brand Guidelines Agent
#     brand_result = await brand_guidelines_agent(
#         business_information=business_information,
#         niche_analysis=niche_result,
#         audience_analysis=audience_result,
#         competitor_analysis=competitor_result,
#         seo_analysis=seo_result,
#     )

#     # STEP 4: Return all results
#     return {
#         "niche_analysis": niche_result,
#         "audience_analysis": audience_task,
#         "competitor_analysis": competitor_result,
#         "seo_analysis": seo_result,
#         "brand_guidelines": brand_result,
#     }



#  for the human in the loop :

import asyncio

from langgraph.graph import StateGraph, START, END
from app.database.connection import create_checkpointer
from langgraph.types import interrupt

from app.workflows.state import WebsiteBuilderState

from app.agents.analysis_agents.niche import niche_analyzer
from app.agents.analysis_agents.audience import audience_analyser
from app.agents.analysis_agents.competitor import competitor_analyzer
from app.agents.analysis_agents.seo import seo_analyzer

from app.agents.execution_agents.brand import brand_guidelines_agent
from app.agents.execution_agents.wireframe import wireframe_agent
# Convert Pydantic models into JSON-compatible dictionaries.
def serialize_result(result):
    if hasattr(result, "model_dump"):
        return result.model_dump(mode="json")
    return result

# NODE 1: Run all analysis agents.
async def analysis_node(state: WebsiteBuilderState):

    feedback = state.get("analysis_feedback")

    print("\nStarting Niche Analysis...")

    niche_result = await niche_analyzer(
        business_information=state["business_information"],
        revision_feedback=feedback,
    )

    print("\nNiche Analysis completed.")
    print("\nStarting Audience, Competitor and SEO Analysis...")

    audience_result, competitor_result, seo_result = await asyncio.gather(
        audience_analyser(
            niche_result,
            revision_feedback=feedback,
        ),
        competitor_analyzer(
            niche_result,
            revision_feedback=feedback,
        ),
        seo_analyzer(
            niche_result,
            revision_feedback=feedback,
        ),
    )

    print("\nAll analysis agents completed.")

    return {
        "niche_analysis": niche_result,
        "audience_analysis": audience_result,
        "competitor_analysis": competitor_result,
        "seo_analysis": seo_result,
        # Clear old feedback after using it.
        "analysis_feedback": None,
    }


# NODE 2: Pause for human review.
def analysis_approval_node(state: WebsiteBuilderState):

    review_data = {
        "message": "Please review the analysis reports.",
        "niche_analysis": serialize_result(state["niche_analysis"]),
        "audience_analysis": serialize_result(state["audience_analysis"]),
        "competitor_analysis": serialize_result(state["competitor_analysis"]),
        "seo_analysis": serialize_result(state["seo_analysis"]),
        "options": ["approve", "reject"],
    }

    decision = interrupt(review_data)

    if not isinstance(decision, dict):
        raise ValueError("Approval response must be a dictionary.")

    approved = decision.get("approved")

    if not isinstance(approved, bool):
        raise ValueError("'approved' must be True or False.")

    feedback = decision.get("feedback")

    if not approved and (
        not isinstance(feedback, str) or not feedback.strip()
    ):
        raise ValueError("Please provide feedback when rejecting the analysis.")

    return {
        "analysis_approved": approved,
        "analysis_feedback": feedback.strip() if feedback else None,
    }


# NODE 3: Decide where the workflow goes next.
def route_after_analysis_approval(state: WebsiteBuilderState):

    if state["analysis_approved"]:
        print("\nAnalysis reports approved.")
        return "approved"

    print("\nAnalysis reports rejected. Regenerating analysis...")
    return "revise"


# NODE 4: Generate Brand Guidelines after approval.
async def brand_node(state: WebsiteBuilderState):

    print("\nStarting Brand Guidelines Agent...")

    brand_result = await brand_guidelines_agent(
        business_information=state["business_information"],
        niche_analysis=state["niche_analysis"],
        audience_analysis=state["audience_analysis"],
        competitor_analysis=state["competitor_analysis"],
        seo_analysis=state["seo_analysis"],
    )

    print("\nBrand Guidelines generated.")

    return {
        "brand_guidelines": brand_result,
    }

async def wireframe_node(state: WebsiteBuilderState):

    print("\nStarting Wireframe Agent...")

    wireframe_result = await wireframe_agent(
        business_information=state["business_information"],
        niche_analysis=state["niche_analysis"],
        audience_analysis=state["audience_analysis"],
        competitor_analysis=state["competitor_analysis"],
        seo_analysis=state["seo_analysis"],
        brand_guidelines=state["brand_guidelines"],
    )

    print("\nWireframe Agent completed.")

    return {
        "wireframe": wireframe_result,
    }

# BUILD GRAPH
builder = StateGraph(WebsiteBuilderState)

builder.add_node("analysis", analysis_node)
builder.add_node("analysis_approval", analysis_approval_node)
builder.add_node("brand_guidelines", brand_node)
builder.add_node("wireframe", wireframe_node)

builder.add_edge(START, "analysis")
builder.add_edge("analysis", "analysis_approval")

builder.add_conditional_edges(
    "analysis_approval",
    route_after_analysis_approval,
    {
        "approved": "brand_guidelines",
        "revise": "analysis",
    },
)



builder.add_edge("brand_guidelines", "wireframe")

builder.add_edge("wireframe", END)

# Checkpointing

async def create_website_builder():

    checkpointer_context, checkpointer = await create_checkpointer()

    website_builder = builder.compile(
        checkpointer=checkpointer
    )

    return website_builder, checkpointer_context