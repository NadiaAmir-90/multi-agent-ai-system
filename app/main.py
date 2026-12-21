
import asyncio
import json
from uuid import uuid4

from langgraph.types import Command

from app.workflows.manager import create_website_builder

from app.database.agent_result_repository import (
    agent_result_repository,
)


# =====================================================
# HELPER: PRINT RESULTS
# =====================================================

def print_result(title, result):

    print(f"\n========== {title} ==========")

    if result is None:
        print("No result available.")
        return

    if hasattr(result, "model_dump_json"):

        print(result.model_dump_json(indent=2))

    else:

        print(
            json.dumps(
                result,
                indent=2,
                ensure_ascii=False,
                default=str,
            )
        )


# =====================================================
# MAIN
# =====================================================

async def main():

    business_id = "rupa-bangles-001"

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

        print("\nConnecting to Agent Result Repository...")

        await agent_result_repository.open()

        repository_opened = True

        await agent_result_repository.initialize()

        print("Agent Result Repository ready.")

        # ---------------------------------------------
        # 2. Initialize LangGraph Checkpointer
        # ---------------------------------------------

        print("\nInitializing Website Builder...")

        website_builder, checkpointer_context = (
            await create_website_builder()
        )

        print("Website Builder initialized.")

        # ---------------------------------------------
        # 3. Workflow Configuration
        # ---------------------------------------------

        # Stable ID across all runs for this business.
        #
        # This enables PostgreSQL result-cache reuse.

        # New thread ID for this independent execution.
        #
        # Keep this same ID when resuming human approval.

        thread_id = (
            f"{business_id}-build-{uuid4().hex[:8]}"
        )

        config = {
            "configurable": {
                "thread_id": thread_id,
            }
        }

        print("\nBusiness ID:", business_id)
        print("Workflow Thread ID:", thread_id)

        # ---------------------------------------------
        # 4. Initial Workflow Execution
        # ---------------------------------------------

        print("\nStarting Website Builder Workflow...")

        initial_state = {
            "business_id": business_id,
            "business_information": business_information,
        }

        result = await website_builder.ainvoke(
            initial_state,
            config=config,
        )

        # ---------------------------------------------
        # 5. Human Approval Loop
        # ---------------------------------------------

        while result.get("__interrupt__"):

            approval_data = result["__interrupt__"][0].value

            print("\n========== BRAND GUIDELINES REVIEW ==========")

            print_result(
               "BRAND GUIDELINES",
                approval_data["brand_guidelines"],
            )

            print("\n=============================================")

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
                    print("Feedback is required. Please try again.")
                    continue

                resume_data = {
                    "approved": False,
                    "feedback": feedback,
                }

            else:

                print("Invalid choice. Please try again.")
                continue

            result = await website_builder.ainvoke(
                Command(resume=resume_data),
                config=config,
            )

        # ---------------------------------------------
        # 6. Display Final Results
        # ---------------------------------------------

        if result.get("analysis_error"):

            print("\n========== ANALYSIS FAILED ==========")

            print(result["analysis_error"])

        else:

            print("\n========== WORKFLOW COMPLETED ==========")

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

        print("\nWorkflow Thread ID:", thread_id)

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

        print("\nDatabase connections closed.")


# =====================================================
# ENTRY POINT
# =====================================================

if __name__ == "__main__":

    asyncio.run(main())
