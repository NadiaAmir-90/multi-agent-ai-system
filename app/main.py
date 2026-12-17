# # import asyncio
# # from app.workflows.manager import manager_agent

# # async def main():
# #     print("Enter business information:")

# #     user_lines = []
# #     while True:
# #         line = input()
# #         if line.strip().upper() == "END":
# #             break
# #         user_lines.append(line)

# #     business_information = "\n".join(user_lines)
# #     results = await manager_agent(business_information)
    
# #     for agent_name, report in results.items():

# #         print(f"\n{'=' * 50}")
# #         print(agent_name.upper())
# #         print("=" * 50)
# #         print(report.model_dump_json(indent=2))

# # if __name__ == "__main__":
# #     asyncio.run(main())

# import asyncio
# from app.workflows.manager import manager_agent

# async def main():

#     print("start running mulit-agent-ai-system .....")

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

#     result = await manager_agent(business_information)

#     print("\n===== BRAND GUIDELINES =====")

#     audience = result["audience_analysis"]

#     print(audience.model_dump_json(indent=2))

# if __name__ == "__main__":
#     asyncio.run(main())

#  for the human in the loop 


import asyncio

from langgraph.types import Command

from app.workflows.manager import create_website_builder


async def main():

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

    # Initialize the graph and PostgreSQL checkpointer.
    website_builder, checkpointer_context = (
        await create_website_builder()
    )

    try:

        # Every workflow run needs its own thread ID.
        config = {
            "configurable": {
                "thread_id": "rupa-bangles-001"
            }
        }

        result = await website_builder.ainvoke(
            {
                "business_information": business_information,
            },
            config=config,
        )

        # Handle the human approval checkpoint.
        while result.get("__interrupt__"):

            approval_data = result["__interrupt__"][0].value

            print("\n========== ANALYSIS REPORTS ==========")

            print("\nNICHE ANALYSIS:")
            print(approval_data["niche_analysis"])

            print("\nAUDIENCE ANALYSIS:")
            print(approval_data["audience_analysis"])

            print("\nCOMPETITOR ANALYSIS:")
            print(approval_data["competitor_analysis"])

            print("\nSEO ANALYSIS:")
            print(approval_data["seo_analysis"])

            print("\n======================================")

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
                    "\nWhy are you rejecting the analysis? "
                    "Enter your feedback: "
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

        print("\n========== WORKFLOW COMPLETED ==========")

        if result.get("brand_guidelines"):
            print("\nBRAND GUIDELINES:")
            print(
                result["brand_guidelines"].model_dump_json(indent=2)
            )

        wireframe = result.get("wireframe")

        if wireframe:
            print("\n========== WEBSITE WIREFRAME ==========")
            print(wireframe.model_dump_json(indent=2))

    finally:
        # Close PostgreSQL connection after workflow execution.
        await checkpointer_context.__aexit__(None, None, None)


if __name__ == "__main__":
    asyncio.run(main())