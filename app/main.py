import argparse
from app.utils.usage import project_scope
import asyncio
import json
from uuid import uuid4
from langgraph.types import Command
from app.graphs.execution_graphs.manager import create_website_builder, resume_build
from app.database.agent_result_repository import (
    agent_result_repository,
)

# =====================================================
# HELPER: PRINT RESULTS
# =====================================================

def print_result(title, result):

    if result is None:
        return


# =====================================================
# MAIN
# =====================================================

async def main(resume_thread=None):

    business_id = "rupa-bangles-001"

    thread_id = resume_thread or f"{business_id}-build-{uuid4().hex[:8]}"
    async with project_scope(business_id, thread_id):
        await run_build(business_id, thread_id, resume_thread)


async def run_build(business_id, thread_id, resume_thread):
    business_information = """
    Business Name: Rupa Bangles

    Business Niche: Fashion Jewelry & Traditional Bangles

    Business Location: Dhaka, Bangladesh

    Business Description:
    Rupa Bangles sells traditional, handmade, and modern
    fashionable bangles for women.

    Business Goals:
    Build brand awareness, attract local customers,
    and increase online sales.
    """

    checkpointer_context = None
    repository_opened = False

    try:

        # ---------------------------------------------
        # 1. Initialize Agent Result Repository
        # ---------------------------------------------


        await agent_result_repository.open()

        repository_opened = True

        await agent_result_repository.initialize()


        # ---------------------------------------------
        # 2. Initialize LangGraph Checkpointer
        # ---------------------------------------------

        website_builder, checkpointer_context = (
            await create_website_builder()
        )


        # ---------------------------------------------
        # 3. Workflow Configuration
        # ---------------------------------------------

     

        config = {
            "configurable": {
                "thread_id": thread_id,
            }
        }

        # ---------------------------------------------
        # 4. Initial Workflow Execution
        # ---------------------------------------------

        initial_state = {
            "business_id": business_id,
            "business_information": business_information,
        }

        if resume_thread is not None:
            result = await resume_build(website_builder, config, business_id)
        else:
            result = await website_builder.ainvoke(initial_state, config=config)

        while result.get("__interrupt__"):

            approval_data = result["__interrupt__"][0].value

            print_result(
               "BRAND GUIDELINES",
                approval_data["brand_guidelines"],
            )

            choice = input(
                "\nApprove or Reject? (approve/reject): "
            ).strip().lower()

            if choice == "approve":

                resume_data = {
                    "approved": True,
                    "feedback": None,
                }

            elif choice == "reject":

                feedback = input(
                    "\nWhat changes would you like in the Brand Guidelines? "
                ).strip()

                if not feedback:
                    continue

                resume_data = {
                    "approved": False,
                    "feedback": feedback,
                }

            else:

                continue

            result = await website_builder.ainvoke(
                Command(resume=resume_data),
                config=config,
            )

        # ---------------------------------------------
        # 6. Display Final Results
        # ---------------------------------------------

        if result.get("analysis_error"):
            pass

        elif result.get("generation_error"):
            print_result("GENERATION ERRORS", result["generation_errors"])
        elif result.get("qa_report"):
            report = result["qa_report"]
            print_result("QA REPORT", report)
        else:
            pass

        if result.get("brand_guidelines"):

            print_result(
                "BRAND GUIDELINES",
                result["brand_guidelines"],
            )

        if result.get("wireframe"):

            print_result(
                "WEBSITE WIREFRAME",
                result["wireframe"],
            )

    # ---------------------------------------------
    # 7. Close Database Connections
    # ---------------------------------------------

    finally:

        if checkpointer_context is not None:

            await checkpointer_context.__aexit__(
                None,
                None,
                None,
            )

        if repository_opened:

            await agent_result_repository.close()


# =====================================================
# ENTRY POINT
# =====================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume-thread", help="Existing workflow thread ID")
    args = parser.parse_args()
    asyncio.run(
        main(args.resume_thread),
        loop_factory=asyncio.SelectorEventLoop
    )
