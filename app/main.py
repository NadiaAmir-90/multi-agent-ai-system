
# import argparse
# import asyncio
# import json
# from uuid import uuid4

# from langgraph.types import Command

# from app.workflows.manager import create_website_builder, resume_build

# from app.database.agent_result_repository import (
#     agent_result_repository,
# )
# from app.workflows.website_generation import build_generation_graph


# # =====================================================
# # HELPER: PRINT RESULTS
# # =====================================================

# def print_result(title, result):

#     print(f"\n========== {title} ==========")

#     if result is None:
#         print("No result available.")
#         return

#     if hasattr(result, "model_dump_json"):

#         print(result.model_dump_json(indent=2))

#     else:

#         print(
#             json.dumps(
#                 result,
#                 indent=2,
#                 ensure_ascii=False,
#                 default=str,
#             )
#         )


# # =====================================================
# # MAIN
# # =====================================================

# async def main(resume_thread=None):

#     business_id = "rupa-bangles-001"

#     business_information = """
#     Business Name: Rupa Bangles

#     Business Niche: Fashion Jewelry & Traditional Bangles

#     Business Location: Dhaka, Bangladesh

#     Business Description:
#     Rupa Bangles sells traditional, handmade, and modern
#     fashionable bangles for women.

#     Business Goals:
#     Build brand awareness, attract local customers,
#     and increase online sales.
#     """

#     checkpointer_context = None
#     repository_opened = False

#     try:

#         # ---------------------------------------------
#         # 1. Initialize Agent Result Repository
#         # ---------------------------------------------

#         print("\nConnecting to Agent Result Repository...")

#         await agent_result_repository.open()

#         repository_opened = True

#         await agent_result_repository.initialize()

#         print("Agent Result Repository ready.")

#         # ---------------------------------------------
#         # 2. Initialize LangGraph Checkpointer
#         # ---------------------------------------------

#         print("\nInitializing Website Builder...")

#         website_builder, checkpointer_context = (
#             await create_website_builder()
#         )

#         print("Website Builder initialized.")

#         # ---------------------------------------------
#         # 3. Workflow Configuration
#         # ---------------------------------------------

#         # Stable ID across all runs for this business.
#         #
#         # This enables PostgreSQL result-cache reuse.

#         # New thread ID for this independent execution.
#         #
#         # Keep this same ID when resuming human approval.

#         thread_id = resume_thread or (
#             f"{business_id}-build-{uuid4().hex[:8]}"
#         )

#         config = {
#             "configurable": {
#                 "thread_id": thread_id,
#             }
#         }

#         print("\nBusiness ID:", business_id)
#         print("Workflow Thread ID:", thread_id)

#         # ---------------------------------------------
#         # 4. Initial Workflow Execution
#         # ---------------------------------------------

#         print("\nStarting Website Builder Workflow...")

#         initial_state = {
#             "business_id": business_id,
#             "business_information": business_information,
#         }

#         if resume_thread is not None:
#             result = await resume_build(website_builder, config, business_id)
#         else:
#             result = await website_builder.ainvoke(initial_state, config=config)

#         while result.get("__interrupt__"):

#             approval_data = result["__interrupt__"][0].value

#             print("\n========== BRAND GUIDELINES REVIEW ==========")

#             print_result(
#                "BRAND GUIDELINES",
#                 approval_data["brand_guidelines"],
#             )

#             print("\n=============================================")

#             choice = input(
#                 "\nApprove or Reject? (approve/reject): "
#             ).strip().lower()

#             if choice == "approve":

#                 resume_data = {
#                     "approved": True,
#                     "feedback": None,
#                 }

#             elif choice == "reject":

#                 feedback = input(
#                     "\nWhat changes would you like in the Brand Guidelines? "
#                 ).strip()

#                 if not feedback:
#                     print("Feedback is required. Please try again.")
#                     continue

#                 resume_data = {
#                     "approved": False,
#                     "feedback": feedback,
#                 }

#             else:

#                 print("Invalid choice. Please try again.")
#                 continue

#             result = await website_builder.ainvoke(
#                 Command(resume=resume_data),
#                 config=config,
#             )

#         # ---------------------------------------------
#         # 6. Display Final Results
#         # ---------------------------------------------

#         if result.get("analysis_error"):

#             print("\n========== ANALYSIS FAILED ==========")

#             print(result["analysis_error"])

#         elif result.get("generation_error"):
#             print(result["generation_error"])
#             print_result("GENERATION ERRORS", result["generation_errors"])
#         elif result.get("qa_report"):
#             report = result["qa_report"]
#             print("Static QA passed" if report["passed"] else "Static QA failed")
#             print_result("QA REPORT", report)
#             print("Website directory:", result["generated_website"]["directory"])
#         else:
#             print("Workflow ended without a QA report.")

#         if result.get("brand_guidelines"):

#             print_result(
#                 "BRAND GUIDELINES",
#                 result["brand_guidelines"],
#             )

#         if result.get("wireframe"):

#             print_result(
#                 "WEBSITE WIREFRAME",
#                 result["wireframe"],
#             )

#         print("\nWorkflow Thread ID:", thread_id)

#     # ---------------------------------------------
#     # 7. Close Database Connections
#     # ---------------------------------------------

#     finally:

#         if checkpointer_context is not None:

#             await checkpointer_context.__aexit__(
#                 None,
#                 None,
#                 None,
#             )

#         if repository_opened:

#             await agent_result_repository.close()

#         print("\nDatabase connections closed.")
    
#     final_state = result
#     generation_graph = build_generation_graph()

    

#     print("\n========== FINAL GENERATION STATE ==========")
#     print(result.get("generated_website"))


# # =====================================================
# # ENTRY POINT
# # =====================================================

# if __name__ == "__main__":
#     parser = argparse.ArgumentParser()
#     parser.add_argument("--resume-thread", help="Existing workflow thread ID")
#     args = parser.parse_args()
#     asyncio.run(
#         main(args.resume_thread),
#         loop_factory=asyncio.SelectorEventLoop
#     )


import argparse
from app.utils.usage import project_scope
import asyncio
import json
from uuid import uuid4

from langgraph.types import Command

from app.workflows.manager import create_website_builder, resume_build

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

        if resume_thread is not None:
            result = await resume_build(website_builder, config, business_id)
        else:
            result = await website_builder.ainvoke(initial_state, config=config)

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

        elif result.get("generation_error"):
            print(result["generation_error"])
            print_result("GENERATION ERRORS", result["generation_errors"])
        elif result.get("qa_report"):
            report = result["qa_report"]
            print("Static QA passed" if report["passed"] else "Static QA failed")
            print_result("QA REPORT", report)
            print("Website directory:", result["generated_website"]["directory"])
        else:
            print("Workflow ended without a QA report.")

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
    

    

    print("\n========== FINAL GENERATION STATE ==========")
    print(result.get("generated_website"))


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
