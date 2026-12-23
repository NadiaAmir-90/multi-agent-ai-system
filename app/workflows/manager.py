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



from app.utils.usage import metered
from typing import Any

from langgraph.graph import StateGraph, START, END
from langgraph.types import Send, interrupt

from app.database.connection import create_checkpointer
from app.database.agent_result_repository import (
    agent_result_repository,
    create_input_hash,
)

from app.workflows.state import WebsiteBuilderState
from app.workflows.photo_plan import complete_photo_plan

# Analysis agents
from app.agents.analysis_agents.niche import niche_analyzer
from app.agents.analysis_agents.audience import audience_analyzer
from app.agents.analysis_agents.competitor import competitor_analyzer
from app.agents.analysis_agents.seo import seo_analyzer

# Execution agents
from app.agents.execution_agents.brand import brand_guidelines_agent
from app.agents.execution_agents.wireframe import wireframe_agent

# Pydantic schemas
from app.schemas.niche_schema import NicheAnalysis
from app.schemas.audience_schema import AudienceAnalysis
from app.schemas.competitor_schema import CompetitorAnalysisReport
from app.schemas.seo_schema import SEOAnalysisReport
from app.schemas.brand_schema import BrandGuidelines
from app.schemas.wireframe_schema import WireframeOutput


# =====================================================
# CONFIGURATION
# =====================================================

WORKERS = [
    "audience",
    "seo",
    "competitor",
]

MAX_RETRIES = 2


# These are cache-version identifiers.
# Update them when you change an agent's model configuration,
# system prompt, or output schema.

AGENT_CACHE_CONFIG = {
    "niche": {
        "prompt_version": "niche-v1",
        "schema_version": "niche-schema-v1",
        "model_name": "niche-model-config-v1",
    },

    "audience": {
        "prompt_version": "audience-v1",
        "schema_version": "audience-schema-v1",
        "model_name": "audience-model-config-v1",
    },

    "seo": {
        "prompt_version": "seo-v1",
        "schema_version": "seo-schema-v1",
        "model_name": "seo-model-config-v1",
    },

    "competitor": {
        "prompt_version": "competitor-v1",
        "schema_version": "competitor-schema-v1",
        "model_name": "competitor-model-config-v1",
    },

    "brand": {
        "prompt_version": "brand-v1",
        "schema_version": "brand-schema-v1",
        "model_name": "brand-model-config-v1",
    },

    "wireframe": {
        "prompt_version": "wireframe-v2",
        "schema_version": "wireframe-schema-v1",
        "model_name": "wireframe-model-config-v1",
    },
}


RESULT_MODELS = {
    "audience": AudienceAnalysis,
    "seo": SEOAnalysisReport,
    "competitor": CompetitorAnalysisReport,
}


# =====================================================
# COMMON HELPERS
# =====================================================

def serialize_result(result: Any):
    """Convert Pydantic models into JSON-compatible dictionaries."""

    if hasattr(result, "model_dump"):
        return result.model_dump(mode="json")

    return result


def generate_agent_input_hash(
    agent_name: str,
    input_data: dict,
) -> str:
    """Generate a cache fingerprint for an agent's inputs."""

    cache_config = AGENT_CACHE_CONFIG[agent_name]

    return create_input_hash(
        input_data,
        prompt_version=cache_config["prompt_version"],
        schema_version=cache_config["schema_version"],
        model_name=cache_config["model_name"],
    )


async def get_cached_agent_result(
    business_id: str,
    agent_name: str,
    input_data: dict,
    result_model,
):
    """
    Retrieve and validate a cached agent result.

    Returns:
        (result, input_hash, cache_hit)
    """

    input_hash = generate_agent_input_hash(
        agent_name=agent_name,
        input_data=input_data,
    )

    cached = await agent_result_repository.get_result(
        business_id=business_id,
        agent_name=agent_name,
        input_hash=input_hash,
    )

    if cached is None:

        print(f"[CACHE MISS] {agent_name}")

        return None, input_hash, False

    try:

        result = result_model.model_validate(
            cached["output"]
        )

        print(f"[CACHE HIT] {agent_name}")

        return result, input_hash, True

    except Exception as error:

        print(
            f"[CACHE INVALID] {agent_name}: {error}"
        )

        # Treat invalid cached data as a cache miss.
        # A newly generated result will replace it.
        return None, input_hash, False


async def save_agent_result(
    business_id: str,
    agent_name: str,
    input_hash: str,
    result: Any,
):
    """Save a successful agent result to PostgreSQL."""

    cache_config = AGENT_CACHE_CONFIG[agent_name]

    try:

        await agent_result_repository.save_result(
            business_id=business_id,
            agent_name=agent_name,
            input_hash=input_hash,
            output=result,
            model_name=cache_config["model_name"],
            prompt_version=cache_config["prompt_version"],
        )

        print(f"[CACHE SAVED] {agent_name}")

    except Exception as error:

        # A cache-write failure should not turn a successful
        # agent execution into a failed agent execution.
        print(
            f"[CACHE WARNING] Could not save "
            f"{agent_name}: {type(error).__name__}"
        )


# =====================================================
# NODE 1: NICHE ANALYSIS + CACHE CHECK
# =====================================================

@metered("niche")
async def analysis_node(state: WebsiteBuilderState):

    business_id = state["business_id"]
    feedback = state.get("analysis_feedback")

    print("\n========== NICHE ANALYSIS ==========")

    # ---------------------------------------------
    # 1. Prepare niche input
    # ---------------------------------------------

    niche_input = {
        "business_information": state["business_information"],
        "revision_feedback": feedback,
    }

    # ---------------------------------------------
    # 2. Check niche cache
    # ---------------------------------------------

    niche_result, niche_hash, niche_cache_hit = (
        await get_cached_agent_result(
            business_id=business_id,
            agent_name="niche",
            input_data=niche_input,
            result_model=NicheAnalysis,
        )
    )

    # ---------------------------------------------
    # 3. Execute niche agent if cache is missing
    # ---------------------------------------------

    if niche_cache_hit:

        print("\nReusing saved Niche Analysis.")

    else:

        print("\nStarting Niche Analysis...")

        niche_result = await niche_analyzer(
            business_information=state["business_information"],
            revision_feedback=feedback,
        )

        await save_agent_result(
            business_id=business_id,
            agent_name="niche",
            input_hash=niche_hash,
            result=niche_result,
        )

    print("\nNiche Analysis ready.")

    # ---------------------------------------------
    # 4. Prepare worker input
    # ---------------------------------------------

    worker_context = {
        "niche_analysis": serialize_result(niche_result),
        "revision_feedback": feedback,
    }

    worker_results = {}
    worker_input_hashes = {}
    pending_workers = []

    # ---------------------------------------------
    # 5. Check each worker's cache
    # ---------------------------------------------

    for worker_name in WORKERS:

        cached_result, input_hash, cache_hit = (
            await get_cached_agent_result(
                business_id=business_id,
                agent_name=worker_name,
                input_data=worker_context,
                result_model=RESULT_MODELS[worker_name],
            )
        )

        worker_input_hashes[worker_name] = input_hash

        if cache_hit:

            worker_results[worker_name] = {
                "status": "success",
                "data": cached_result,
            }

        else:

            pending_workers.append(worker_name)

            worker_results[worker_name] = {
                "status": "pending",
            }

    print("\nWorkers requiring execution:", pending_workers)

    return {
        "niche_analysis": niche_result,

        "pending_workers": pending_workers,

        "worker_results": worker_results,

        "worker_input_hashes": worker_input_hashes,

        "worker_attempts": {
            worker: 0
            for worker in WORKERS
        },

        "failed_workers": [],
        "analysis_error": None,
    }


# =====================================================
# HELPER: CREATE WORKER SEND TASKS
# =====================================================

def make_worker_sends(state: WebsiteBuilderState):

    return [
        Send(
            "analysis_worker",
            {
                "worker_name": worker_name,
                "worker_attempts": {worker_name: state.get("worker_attempts", {}).get(worker_name, 0)},

                "business_id": state["business_id"],

                "input_hash": (
                    state["worker_input_hashes"][worker_name]
                ),

                "niche_analysis": state["niche_analysis"],

                "analysis_feedback": (
                    state.get("analysis_feedback")
                ),
            },
        )
        for worker_name in state["pending_workers"]
    ]


# =====================================================
# NODE 2: DYNAMIC FAN-OUT
# =====================================================

def dispatch_workers(state: WebsiteBuilderState):

    pending_workers = state["pending_workers"]

    if not pending_workers:

        print("\nAll worker results were found in cache.")

        # No workers need to execute.
        # Continue directly to the evaluation node.
        return "evaluate_workers"

    print(f"\nDispatching workers: {pending_workers}")

    return make_worker_sends(state)


# =====================================================
# NODE 3: SHARED ANALYSIS WORKER
# =====================================================

@metered(None)
async def analysis_worker(state: WebsiteBuilderState):

    worker_name = state["worker_name"]

    business_id = state["business_id"]
    input_hash = state["input_hash"]

    print(f"\nStarting {worker_name.capitalize()} Agent...")

    # ---------------------------------------------
    # 1. Execute the appropriate agent
    # ---------------------------------------------

    try:

        if worker_name == "audience":

            result = await audience_analyzer(
                state["niche_analysis"],
                revision_feedback=state.get("analysis_feedback"),
            )

        elif worker_name == "seo":

            result = await seo_analyzer(
                state["niche_analysis"],
                revision_feedback=state.get("analysis_feedback"),
            )

        elif worker_name == "competitor":

            result = await competitor_analyzer(
                state["niche_analysis"],
                revision_feedback=state.get("analysis_feedback"),
            )

        else:

            raise ValueError(
                f"Unknown worker name: {worker_name}"
            )

    except Exception as error:

        print(
            f"{worker_name.capitalize()} Agent failed: {type(error).__name__}"
        )

        return {
            "worker_results": {
                worker_name: {
                    "status": "failed",
                    "error": type(error).__name__,
                }
            }
        }

    # ---------------------------------------------
    # 2. Save successful result immediately
    # ---------------------------------------------

    await save_agent_result(
        business_id=business_id,
        agent_name=worker_name,
        input_hash=input_hash,
        result=result,
    )

    print(f"{worker_name.capitalize()} Agent completed.")

    return {
        "worker_results": {
            worker_name: {
                "status": "success",
                "data": result,
            }
        }
    }


# =====================================================
# NODE 4: MANAGER EVALUATES WORKER RESULTS
# =====================================================

def evaluate_workers(state: WebsiteBuilderState):

    print("\nManager evaluating worker results...")

    worker_results = state["worker_results"]

    worker_attempts = state.get(
        "worker_attempts",
        {},
    )

    retry_workers = []
    permanently_failed = []
    attempt_updates = {}

    # ---------------------------------------------
    # Evaluate each worker
    # ---------------------------------------------

    for worker_name in WORKERS:

        result = worker_results.get(
            worker_name,
            {},
        )

        status = result.get("status")

        if status == "success":

            print(f"{worker_name}: SUCCESS")

            continue

        if status != "failed":

            # An unexpected missing/pending status is treated
            # as a failure rather than approving incomplete data.
            permanently_failed.append(worker_name)

            print(
                f"{worker_name}: No successful result available."
            )

            continue

        current_attempts = worker_attempts.get(
            worker_name,
            0,
        )

        if current_attempts < MAX_RETRIES:

            retry_workers.append(worker_name)

            attempt_updates[worker_name] = (
                current_attempts + 1
            )

            print(
                f"{worker_name}: FAILED. "
                f"Scheduling retry {current_attempts + 1}."
            )

        else:

            permanently_failed.append(worker_name)

            print(
                f"{worker_name}: FAILED. "
                "Maximum retries reached."
            )

    # ---------------------------------------------
    # Retry only failed workers
    # ---------------------------------------------

    if retry_workers:

        return {
            "pending_workers": retry_workers,

            "worker_attempts": attempt_updates,

            "failed_workers": permanently_failed,
        }

    # ---------------------------------------------
    # Handle permanent failures
    # ---------------------------------------------

    if permanently_failed:

        return {
            "pending_workers": [],

            "failed_workers": permanently_failed,

            "analysis_error": (
                "Analysis failed for: "
                + ", ".join(permanently_failed)
            ),
        }

    # ---------------------------------------------
    # All workers succeeded
    # ---------------------------------------------

    print("\nAll analysis workers completed successfully.")

    return {
        "pending_workers": [],

        "failed_workers": [],

        "analysis_error": None,

        "analysis_feedback": None,

        "audience_analysis": worker_results[
            "audience"
        ]["data"],

        "seo_analysis": worker_results[
            "seo"
        ]["data"],

        "competitor_analysis": worker_results[
            "competitor"
        ]["data"],
    }


# =====================================================
# NODE 5: ROUTE AFTER WORKER EVALUATION
# =====================================================

def route_after_worker_evaluation(
    state: WebsiteBuilderState,
):

    if state.get("pending_workers"):

        print("\nRetrying failed workers...")

        # Return Send objects for failed workers only.
        return make_worker_sends(state)

    if state.get("failed_workers"):

        print("\nAnalysis could not be completed.")

        return "analysis_failed"

    print("\nAnalysis completed. Starting Brand Guidelines.")

    return "brand_guidelines"


# =====================================================
# NODE 6: HANDLE PERMANENT WORKER FAILURE
# =====================================================

def analysis_failed_node(state: WebsiteBuilderState):

    print("\nAnalysis workflow stopped.")

    print(state.get("analysis_error"))

    return {}


# =====================================================
# NODE 7: HUMAN APPROVAL
# =====================================================

def brand_approval_node(state: WebsiteBuilderState):

    review_data = {
        "message": "Please review the generated Brand Guidelines.",

        "brand_guidelines": serialize_result(
            state["brand_guidelines"]
        ),

        "options": ["approve", "reject"],
    }

    decision = interrupt(review_data)

    if not isinstance(decision, dict):

        raise ValueError(
            "Approval response must be a dictionary."
        )

    approved = decision.get("approved")

    if not isinstance(approved, bool):

        raise ValueError(
            "'approved' must be True or False."
        )

    feedback = decision.get("feedback")

    if not approved and (
        not isinstance(feedback, str)
        or not feedback.strip()
    ):

        raise ValueError(
            "Please provide feedback when rejecting brand guidelines."
        )

    return {
        "brand_approved": approved,

        "brand_feedback": (
            feedback.strip() if feedback else None
        ),
    }


# =====================================================
# NODE 8: APPROVAL ROUTING
# =====================================================

def route_after_brand_approval(state: WebsiteBuilderState):

    if state["brand_approved"]:

        print("\nBrand Guidelines approved.")

        return "approved"

    print(
        "\nBrand Guidelines rejected. "
        "Regenerating with user feedback..."
    )

    return "revise"

# =====================================================
# NODE 9: BRAND GUIDELINES + CACHE
# =====================================================

@metered("brand")
async def brand_node(state: WebsiteBuilderState):

    business_id = state["business_id"]
    feedback = state.get("brand_feedback")

    previous = serialize_result(state.get("brand_guidelines")) if feedback else None
    brand_input = {
        "previous_brand": previous,
        "business_information": state["business_information"],
        "niche_analysis": serialize_result(state["niche_analysis"]),
        "audience_analysis": serialize_result(state["audience_analysis"]),
        "competitor_analysis": serialize_result(state["competitor_analysis"]),
        "seo_analysis": serialize_result(state["seo_analysis"]),
        "revision_feedback": feedback,
    }

    brand_result, input_hash, cache_hit = (
        await get_cached_agent_result(
            business_id=business_id,
            agent_name="brand",
            input_data=brand_input,
            result_model=BrandGuidelines,
        )
    )

    if cache_hit:

        print("\n[CACHE HIT] Reusing Brand Guidelines.")

    else:

        print("\nStarting Brand Guidelines Agent...")

        brand_result = await brand_guidelines_agent(
            business_information=state["business_information"],
            niche_analysis=state["niche_analysis"],
            audience_analysis=state["audience_analysis"],
            competitor_analysis=state["competitor_analysis"],
            seo_analysis=state["seo_analysis"],
            revision_feedback=feedback,
            previous_brand=previous,
        )

        await save_agent_result(
            business_id=business_id,
            agent_name="brand",
            input_hash=input_hash,
            result=brand_result,
        )

    print("\nBrand Guidelines ready.")

    return {
        "brand_guidelines": brand_result,
    }

# =====================================================
# NODE 10: WIREFRAME + CACHE
# =====================================================

@metered("wireframe")
async def wireframe_node(state: WebsiteBuilderState):

    business_id = state["business_id"]

    wireframe_input = {
        "business_information": state["business_information"],

        "niche_analysis": serialize_result(
            state["niche_analysis"]
        ),

        "audience_analysis": serialize_result(
            state["audience_analysis"]
        ),

        "competitor_analysis": serialize_result(
            state["competitor_analysis"]
        ),

        "seo_analysis": serialize_result(
            state["seo_analysis"]
        ),

        "brand_guidelines": serialize_result(
            state["brand_guidelines"]
        ),
    }

    wireframe_result, input_hash, cache_hit = (
        await get_cached_agent_result(
            business_id=business_id,
            agent_name="wireframe",
            input_data=wireframe_input,
            result_model=WireframeOutput,
        )
    )

    if cache_hit:

        print("\nReusing saved Wireframe.")

    else:

        print("\nStarting Wireframe Agent...")

        wireframe_result = await wireframe_agent(
            business_information=state["business_information"],
            niche_analysis=state["niche_analysis"],
            audience_analysis=state["audience_analysis"],
            competitor_analysis=state["competitor_analysis"],
            seo_analysis=state["seo_analysis"],
            brand_guidelines=state["brand_guidelines"],
        )

        await save_agent_result(
            business_id=business_id,
            agent_name="wireframe",
            input_hash=input_hash,
            result=wireframe_result,
        )

    print("\nWireframe ready.")

    return {
        "wireframe": complete_photo_plan(wireframe_result, state["business_information"]),
    }


# =====================================================
# BUILD GRAPH
# =====================================================

from app.workflows.website_generation import build_generation_graph
from app.agents.execution_agents.website_generator import website_generator
from app.agents.execution_agents.qa import qa_agent


def after_generation(state: WebsiteBuilderState):
    return "render_site" if state.get("generation_validated") else END


async def resume_build(graph, config, business_id: str):
    """Continue a pending run or migrate a terminal pre-generation checkpoint."""
    snapshot = await graph.aget_state(config)
    state = snapshot.values
    if not state or state.get("business_id") != business_id:
        raise ValueError("No matching checkpoint for this business and thread.")
    if snapshot.next:
        interrupts = [item for task in snapshot.tasks for item in task.interrupts]
        if interrupts:
            return {**state, "__interrupt__": interrupts}
        return await graph.ainvoke(None, config=config)

    analysis_failed = state.get("failed_workers", [])
    if state.get("analysis_error") and analysis_failed and set(analysis_failed) <= set(WORKERS):
        updated = await graph.aupdate_state(config, {
            "pending_workers": analysis_failed,
            "worker_attempts": {name:0 for name in analysis_failed},
            "failed_workers": [], "analysis_error": None,
        }, as_node="analysis")
        return await graph.ainvoke(None, config=updated)
    if state.get("qa_report") and not state["qa_report"]["passed"] and state.get("generation_validated"):
        updated = await graph.aupdate_state(config, {"generation_validated": True}, as_node="website_generation")
        return await graph.ainvoke(None,config=updated)
    if state.get("failed_page_tasks") and state.get("brand_approved"):
        # Reset the budget of exhausted leaves only. Keep cumulative provider attribution.
        resets = {key: {**state["page_tasks"][key], "round_attempt": 0}
                  for key in state["failed_page_tasks"]}
        updated = await graph.aupdate_state(config, {
            "page_tasks": resets, "failed_page_tasks": [], "generation_error": None,
            "generation_validated": False,
        }, as_node="wireframe")
        return await graph.ainvoke(None, config=updated)
    failed = state.get("failed_generation_workers", [])
    workers = {"design", "content", "image"}
    if (state.get("generation_error") and state.get("brand_approved")
            and failed and set(failed) <= workers
            and state.get("wireframe") and state.get("brand_guidelines")
            and workers - set(failed) <= set(state.get("generation_results", {}))):
        updated = await graph.aupdate_state(config, {
            "pending_generation_workers": failed,
            "generation_attempts": {key: 0 for key in failed},
            "generation_errors": {key: None for key in failed},
            "failed_generation_workers": [],
            "generation_validated": False,
            "generation_error": None,
        }, as_node="wireframe")

        return await graph.ainvoke(None, config=updated)

    if state.get("analysis_error") or state.get("generation_error") or "qa_report" in state:
        return state
    if not state.get("brand_approved") or not state.get("brand_guidelines") or not state.get("wireframe"):
        raise ValueError("Cannot continue without an approved brand and saved wireframe.")
    # Schedule the successor of the last completed node without invoking it.
    if state.get("generated_website"):
        node, key = "render_site", "generated_website"
    elif state.get("generation_validated"):
        node, key = "website_generation", "generation_validated"
    else:
        node, key = "wireframe", "wireframe"
    updated = await graph.aupdate_state(config, {key: state[key]}, as_node=node)
    return await graph.ainvoke(None, config=updated)


builder = StateGraph(WebsiteBuilderState)


# Register nodes
builder.add_node("analysis", analysis_node)

builder.add_node(
    "analysis_worker",
    analysis_worker,
)

builder.add_node(
    "evaluate_workers",
    evaluate_workers,
)

builder.add_node(
    "analysis_failed",
    analysis_failed_node,
)



builder.add_node(
    "brand_guidelines",
    brand_node,
)
builder.add_node(
    "brand_approval",
    brand_approval_node,
)

builder.add_node(
    "wireframe",
    wireframe_node,
)


# -----------------------------------------------------
# Initial execution
# -----------------------------------------------------

builder.add_edge(
    START,
    "analysis",
)


# -----------------------------------------------------
# Dynamic fan-out
# -----------------------------------------------------

builder.add_conditional_edges(
    "analysis",
    dispatch_workers,
    {
        "evaluate_workers": "evaluate_workers",
    },
)


# -----------------------------------------------------
# Fan-in
# Wait for dispatched workers before evaluation.
# -----------------------------------------------------

builder.add_edge(
    "analysis_worker",
    "evaluate_workers",
)


# -----------------------------------------------------
# Retry routing
# -----------------------------------------------------

builder.add_conditional_edges(
    "evaluate_workers",
    route_after_worker_evaluation,
    {
        "brand_guidelines": "brand_guidelines",
        "analysis_failed": "analysis_failed",
    },
)

# -----------------------------------------------------
# Stop workflow on permanent analysis failure
# -----------------------------------------------------

builder.add_edge(
    "analysis_failed",
    END,
)


# Brand Guidelines -> Human Approval
builder.add_edge(
    "brand_guidelines",
    "brand_approval",
)

# Human Approval -> Wireframe or Brand Guidelines
builder.add_conditional_edges(
    "brand_approval",
    route_after_brand_approval,
    {
        "approved": "wireframe",
        "revise": "brand_guidelines",
    },
)

builder.add_node("website_generation", build_generation_graph())
builder.add_node("render_site", website_generator)
builder.add_node("quality_assurance", qa_agent)
builder.add_edge("wireframe", "website_generation")
builder.add_conditional_edges("website_generation", after_generation, ["render_site", END])
builder.add_edge("render_site", "quality_assurance")
builder.add_edge("quality_assurance", END)


# =====================================================
# CHECKPOINTING
# =====================================================

async def create_website_builder():

    checkpointer_context, checkpointer = (
        await create_checkpointer()
    )

    website_builder = builder.compile(
        checkpointer=checkpointer
    )

    return website_builder, checkpointer_context
