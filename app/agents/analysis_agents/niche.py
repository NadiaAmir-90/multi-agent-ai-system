# # # # import os
# # # # from dotenv import load_dotenv
# # # # load_dotenv()
# # # # from langchain.agents import create_agent
# # # # from app.system_prompts.niche_prompt import NICHE_SYSTEM_PROMPT
# # # # from tavily import TavilyClient
# # # # from langchain.tools import tool
# # # # from app.schemas.niche_schema import NicheAnalysis
# # # # from app.agents.analysis_agents.audience import audience_analyser
# # # # from app.utils.llm import llm

# # # # tavily = TavilyClient(
# # # #     api_key =os.getenv("TAVILY_API_KEY") 
# # # # )

# # # # @tool
# # # # def niche_search(query:str)->dict:
# # # #     """
# # # #     Search the web for business niche information,
# # # #     industry trends, market opportunities, and business models.
# # # #     """
# # # #     return tavily.search(
# # # #         query = query,
# # # #         search_depth = "advanced", #  controls the depth of Tavily's search. search the in-depth for most relevant results . 
# # # #         max_results=5
# # # #     )

# # # # agent = create_agent(
# # # #     model = llm ,
# # # #     tools = [niche_search],
# # # #     system_prompt = NICHE_SYSTEM_PROMPT 
# # # # )

# # # # # with_structured_output() : this method converted the output with predefined schema (pydantic class)
# # # # structured_llm = llm.with_structured_output(NicheAnalysis)
# # # # print("Enter business information : ")

# # # # user_lines =[]
# # # # while True :
# # # #     line =input()
# # # #     if line.strip().upper()=="END":
# # # #         break
# # # #     user_lines.append(line)

# # # # user_input = "\n".join(user_lines)

# # # # response = agent.invoke({
# # # #     "messages" :[{"role":"user", "content":user_input}]
# # # # })
# # # # response_content =response["messages"][-1].content
# # # # structured_response = structured_llm.invoke([
# # # #     {
# # # #         "role": "system",
# # # #         "content": """
# # # #         Convert the business niche research into the provided
# # # #         structured schema.

# # # #         Preserve the research findings.
# # # #         Do not invent statistics, facts or sources.
# # # #         Use null for unavailable optional information.
# # # #         Keep lists organized and concise.
# # # #         """
# # # #     },
# # # #     {
# # # #         "role": "user",
# # # #         "content": f"""
# # # #         Original business information:
# # # #         {user_input}

# # # #         Research report:
# # # #         {response_content}
# # # #         """
# # # #     }
# # # # ])
# # # # audience_response = audience_analyser(structured_response)
# # # # print(structured_response.model_dump_json(indent=2))
# # # # print(audience_response.model_dump_json(indent=2))import asyncio


# # # import os
# # # from dotenv import load_dotenv
# # # from tavily import TavilyClient
# # # from langchain.tools import tool
# # # from langchain.agents import create_agent
# # # from app.utils.llm import fast_llm
# # # from app.schemas.niche_schema import NicheAnalysis
# # # from app.system_prompts.niche_prompt import NICHE_SYSTEM_PROMPT

# # # load_dotenv()

# # # tavily = TavilyClient(
# # #     api_key=os.environ["TAVILY_API_KEY"]
# # # )


# # # @tool
# # # def niche_search(query: str) -> dict:
# # #     """Search for business niche information, industry trends,
# # #     market opportunities, and business models."""

# # #     return tavily.search(
# # #         query=query,
# # #         search_depth="advanced",
# # #         max_results=5
# # #     )


# # # niche_research_agent = create_agent(
# # #     model=fast_llm,
# # #     tools=[niche_search],
# # #     system_prompt=NICHE_SYSTEM_PROMPT
# # # )

# # # niche_structured_llm = fast_llm.with_structured_output(
# # #     NicheAnalysis,
# # #     method="json_mode",
# # #     include_raw=True
# # # )


# # # async def niche_analyzer(business_information: str ,revision_feedback: str | None = None,):

# # #     # Stage 1: Research using Tavily
# # #     research_result = await niche_research_agent.ainvoke({
# # #         "messages": [
# # #             {
# # #                 "role": "user",
# # #                 "content": business_information
# # #             }
# # #         ]
# # #     })

# # #     research_content = research_result["messages"][-1].content

# # #     # Stage 2: Convert research into Pydantic output
# # #     # structured_response = await niche_structured_llm.ainvoke([
# # #     #     {
# # #     #         "role": "system",
# # #     #         "content": """
# # #     #         Convert the business niche research into the
# # #     #         NicheAnalysis schema.

# # #     #         Preserve research findings.
# # #     #         Do not invent statistics, facts or sources.
# # #     #         Use null for unavailable optional information.
# # #     #         """
# # #     #     },
# # #     #     {
# # #     #         "role": "user",
# # #     #         "content": f"""
# # #     #         Original business information:
# # #     #         {business_information}

# # #     #         Research report:
# # #     #         {research_content}

# # #     #         Human feedback for revision:
# # #     #         {revision_feedback or "No revision requested. Perform the initial analysis."}

# # #     #         If feedback is provided, revise your previous analysis
# # #     #         according to it. Preserve correct findings and do not
# # #     #         invent unsupported information.

# # #     #         """
# # #     #     }
# # #     # ])
# # #     # return structured_response["parsed"]

# # #     structured_response = await niche_structured_llm.ainvoke([
# # #     {
# # #         "role": "system",
# # #         "content": """
# # #         Convert the business niche research into the
# # #         NicheAnalysis schema.

# # #         Preserve research findings.
# # #         Do not invent statistics, facts or sources.
# # #         Use null for unavailable optional information.
# # #         """
# # #     },
# # #     {
# # #         "role": "user",
# # #         "content": f"""
# # #         Original business information:
# # #         {business_information}

# # #         Research report:
# # #         {research_content}

# # #         Human feedback:
# # #         {revision_feedback or "No revision requested."}
# # #         """
# # #     }
# # #     ])

# # # # Debugging
# # #     print("\n========== STRUCTURED OUTPUT DEBUG ==========")

# # #     print("\nRAW RESPONSE:")
# # #     print(structured_response["raw"])

# # #     print("\nPARSED RESPONSE:")
# # #     print(structured_response["parsed"])

# # #     print("\nPARSING ERROR:")
# # #     print(structured_response["parsing_error"])

# # #     if structured_response["parsing_error"] is not None:
# # #       raise structured_response["parsing_error"]

# # #     return structured_response["parsed"]




# # # import os
# # # import asyncio
# # # import json
# # # from dotenv import load_dotenv
# # # from tavily import TavilyClient

# # # from langchain.tools import tool
# # # from langchain.agents import create_agent

# # # from app.utils.llm import fast_llm
# # # from app.schemas.niche_schema import NicheAnalysis
# # # from app.system_prompts.niche_prompt import NICHE_SYSTEM_PROMPT


# # # load_dotenv()


# # # # ==========================================
# # # # 1. Tavily Search Client
# # # # ==========================================

# # # tavily = TavilyClient(
# # #     api_key=os.environ["TAVILY_API_KEY"]
# # # )


# # # # ==========================================
# # # # 2. Niche Research Tool
# # # # ==========================================

# # # @tool
# # # def niche_search(query: str) -> dict:
# # #     """Search for business niche information, industry trends,
# # #     market opportunities, and business models."""

# # #     return tavily.search(
# # #         query=query,
# # #         search_depth="advanced",
# # #         max_results=5
# # #     )


# # # # ==========================================
# # # # 3. Niche Research Agent
# # # # ==========================================

# # # niche_research_agent = create_agent(
# # #     model=fast_llm,
# # #     tools=[niche_search],
# # #     system_prompt=NICHE_SYSTEM_PROMPT
# # # )


# # # # ==========================================
# # # # 4. Structured Output LLM
# # # # ==========================================

# # # niche_structured_llm = fast_llm.with_structured_output(
# # #     NicheAnalysis,
# # #     method="json_mode",
# # #     include_raw=True
# # # )


# # # # ==========================================
# # # # 5. Niche Analyzer
# # # # ==========================================

# # # async def niche_analyzer(
# # #     business_information: str,
# # #     revision_feedback: str | None = None
# # # ):

# # #     # --------------------------------------
# # #     # Stage 1: Research using Tavily
# # #     # --------------------------------------

# # #     research_result = await niche_research_agent.ainvoke({
# # #         "messages": [
# # #             {
# # #                 "role": "user",
# # #                 "content": business_information
# # #             }
# # #         ]
# # #     })

# # #     research_content = research_result["messages"][-1].content


# # #     # --------------------------------------
# # #     # Stage 2: Generate Structured Analysis
# # #     # --------------------------------------

# # #     structured_response = await niche_structured_llm.ainvoke([
# # #         {
# # #             "role": "system",
# # #             "content": """
# # #             You are a business niche analysis specialist.

# # #             Your task is to convert the provided business information
# # #             and research findings into a complete NicheAnalysis object.

# # #             Follow these rules:

# # #             1. Generate exactly one valid JSON object.
# # #             2. Follow every field and nested structure in the
# # #                NicheAnalysis schema.
# # #             3. Include every required field.
# # #             4. Do not return JSON Schema definitions.
# # #             5. Do not return Markdown or explanations outside JSON.
# # #             6. Preserve relevant findings from the research.
# # #             7. Never invent statistics, market figures, or sources.
# # #             8. Use null for unavailable optional information.
# # #             9. Use empty lists when no reliable list information
# # #                is available.
# # #             10. Keep recommendations relevant to the given business.

# # #             If human revision feedback is provided:

# # #             - Apply the requested changes.
# # #             - Preserve findings that are still correct.
# # #             - Do not unnecessarily rewrite unrelated sections.
# # #             - Do not introduce unsupported information.
# # #             """
# # #         },
# # #         {
# # #             "role": "user",
# # #             "content": f"""
# # #             BUSINESS INFORMATION:

# # #             {business_information}


# # #             TAVILY RESEARCH FINDINGS:

# # #             {research_content}


# # #             HUMAN REVISION FEEDBACK:

# # #             {revision_feedback or "No revision requested. Perform the initial analysis."}


# # #             Generate the complete NicheAnalysis structured output.
# # #             """
# # #         }
# # #     ])


# # #     # --------------------------------------
# # #     # Stage 3: Debugging
# # #     # --------------------------------------

# # #     print("\n========== NICHE STRUCTURED OUTPUT DEBUG ==========")

# # #     print("\nRAW RESPONSE:")
# # #     print(structured_response["raw"])

# # #     print("\nPARSED RESPONSE:")
# # #     print(structured_response["parsed"])

# # #     print("\nPARSING ERROR:")
# # #     print(structured_response["parsing_error"])


# # #     # --------------------------------------
# # #     # Stage 4: Validation
# # #     # --------------------------------------

# # #     if structured_response["parsing_error"] is not None:
# # #         raise structured_response["parsing_error"]

# # #     parsed_result = structured_response["parsed"]

# # #     if not isinstance(parsed_result, NicheAnalysis):
# # #         raise ValueError(
# # #             "Niche Analysis did not return a valid NicheAnalysis object."
# # #         )

# # #     return parsed_result


# # # # ==========================================
# # # # 6. Standalone Testing
# # # # ==========================================

# # # async def main():

# # #     business_information = """
# # #     Business Name: Rupa Bangles

# # #     Business Niche: Fashion Jewelry & Traditional Bangles

# # #     Business Location: Dhaka, Bangladesh

# # #     Business Description:
# # #     Rupa Bangles sells traditional, handmade, and modern
# # #     fashionable bangles for women.

# # #     Business Goals:
# # #     Build brand awareness, attract local customers,
# # #     and increase online sales.
# # #     """

# # #     result = await niche_analyzer(
# # #         business_information=business_information
# # #     )

# # #     print("\n========== NICHE ANALYSIS RESULT ==========\n")

# # #     print("Result type:", type(result))

# # #     print(result.model_dump_json(indent=2))


# # # if __name__ == "__main__":
# # #     asyncio.run(main())




# # import os
# # import json

# # from dotenv import load_dotenv
# # from tavily import TavilyClient

# # from langchain.tools import tool
# # from langchain.agents import create_agent

# # from app.utils.llm import fast_llm
# # from app.schemas.niche_schema import NicheAnalysis
# # from app.system_prompts.niche_prompt import NICHE_SYSTEM_PROMPT


# # load_dotenv()


# # # ==========================================
# # # 1. TAVILY SEARCH TOOL
# # # ==========================================

# # tavily_client = TavilyClient(
# #     api_key=os.getenv("TAVILY_API_KEY")
# # )


# # @tool
# # def niche_search(query: str) -> str:
# #     """
# #     Search the web for business niche, industry,
# #     market trends, products, and business opportunities.
# #     """

# #     response = tavily_client.search(
# #         query=query,
# #         search_depth="advanced",
# #         max_results=5,
# #     )

# #     return json.dumps(
# #         response.get("results", []),
# #         indent=2,
# #         ensure_ascii=False,
# #     )


# # # ==========================================
# # # 2. NICHE RESEARCH AGENT
# # # ==========================================

# # niche_research_agent = create_agent(
# #     model=fast_llm,
# #     tools=[niche_search],
# #     system_prompt=NICHE_SYSTEM_PROMPT,
# # )


# # # ==========================================
# # # 3. STRUCTURED OUTPUT LLM
# # # ==========================================

# # niche_structured_llm = fast_llm.with_structured_output(
# #     NicheAnalysis,
# #     method="json_mode",
# #     include_raw=True,
# # )


# # # ==========================================
# # # 4. NICHE ANALYZER
# # # ==========================================

# # async def niche_analyzer(
# #     business_information: str,
# #     revision_feedback: str | None = None,
# # ) -> NicheAnalysis:

# #     # --------------------------------------
# #     # STAGE 1: RESEARCH
# #     # --------------------------------------

# #     print("\nStarting Niche Research...")

# #     research_prompt = f"""
# #     Analyze the following business information.

# #     BUSINESS INFORMATION:
# #     {business_information}

# #     Research the following areas:

# #     1. Business industry and sub-industry.
# #     2. Industry characteristics.
# #     3. Current market trends.
# #     4. Common products and services.
# #     5. Primary and secondary revenue streams.
# #     6. Market positioning.
# #     7. Potential unique selling opportunities.
# #     8. Business opportunities and challenges.
# #     9. Recommended website type and functionalities.

# #     Use the niche_search tool to gather relevant information.

# #     Provide factual research findings in clear text.
# #     Do not generate JSON or a Pydantic schema.
# #     Do not invent market statistics or unsupported facts.
# #     """

# #     research_result = await niche_research_agent.ainvoke(
# #         {
# #             "messages": [
# #                 {
# #                     "role": "user",
# #                     "content": research_prompt,
# #                 }
# #             ]
# #         }
# #     )

# #     research_content = research_result["messages"][-1].content

# #     print("\nNiche Research Completed.")

# #     # --------------------------------------
# #     # STAGE 2: STRUCTURED OUTPUT
# #     # --------------------------------------

# #     print("\nGenerating Structured Niche Analysis...")

# #     # Get the exact JSON schema from your Pydantic model.
# #     schema_definition = json.dumps(
# #         NicheAnalysis.model_json_schema(),
# #         indent=2,
# #         ensure_ascii=False,
# #     )

# #     structured_system_prompt = f"""
# #     You are a professional business niche analysis specialist.

# #     Your task is to convert the provided business information
# #     and research findings into a complete NicheAnalysis object.

# #     STRICT OUTPUT REQUIREMENTS:

# #     1. Follow the provided Pydantic schema exactly.
# #     2. Use the exact field names from the schema.
# #     3. Preserve all snake_case field names.
# #     4. Do not convert field names into camelCase.
# #     5. Do not rename any fields.
# #     6. Include every required field.
# #     7. Do not omit nested objects or required lists.
# #     8. Do not add fields that are not in the schema.
# #     9. Return one valid JSON object.
# #     10. Do not include Markdown or explanations outside JSON.
# #     11. Do not invent unsupported facts or statistics.

# #     FIELD-SPECIFIC REQUIREMENTS:

# #     - business_overview must contain the complete business information.
# #     - industry_info must contain industry and sub-industry details.
# #     - business_model must identify revenue streams and cost structure.
# #     - products_and_services must contain relevant products or services.
# #     - market_positioning must describe the business's market position.
# #     - usp_opportunities must identify potential unique selling points.
# #     - website_recommendation must recommend a suitable website.
# #     - research_sources must contain available research source details.
# #     - assumptions_and_missing_information must identify uncertain
# #       or unavailable information.
# #     - next_steps_for_agents must provide a dictionary where each key
# #       is a downstream agent name and each value is a list of tasks
# #       or useful instructions for that agent.

# #     If information is unavailable, state reasonable assumptions
# #     rather than inventing specific facts.

# #     IMPORTANT:
# #     The following Pydantic schema is the exact output contract.
# #     Follow its field names and nested structure.

# #     PYDANTIC SCHEMA:

# #     {schema_definition}
# #     """

# #     structured_user_prompt = f"""
# #     BUSINESS INFORMATION:

# #     {business_information}

# #     RESEARCH FINDINGS:

# #     {research_content}

# #     HUMAN REVISION FEEDBACK:

# #     {revision_feedback or "No revision requested. Perform the initial analysis."}

# #     Generate the complete NicheAnalysis object.

# #     Follow the exact Pydantic schema provided in the system prompt.
# #     Apply the human revision feedback if it is provided.
# #     """

# #     structured_response = await niche_structured_llm.ainvoke(
# #         [
# #             {
# #                 "role": "system",
# #                 "content": structured_system_prompt,
# #             },
# #             {
# #                 "role": "user",
# #                 "content": structured_user_prompt,
# #             },
# #         ]
# #     )

# #     # --------------------------------------
# #     # STAGE 3: DEBUGGING AND VALIDATION
# #     # --------------------------------------

# #     print("\n========== NICHE STRUCTURED OUTPUT DEBUG ==========")

# #     print("\nRAW RESPONSE:")
# #     print(structured_response["raw"])

# #     print("\nPARSED RESPONSE:")
# #     print(structured_response["parsed"])

# #     print("\nPARSING ERROR:")
# #     print(structured_response["parsing_error"])

# #     if structured_response["parsing_error"] is not None:
# #         raise structured_response["parsing_error"]

# #     parsed_result = structured_response["parsed"]

# #     if not isinstance(parsed_result, NicheAnalysis):
# #         raise ValueError(
# #             "Niche Analysis did not return a valid NicheAnalysis object."
# #         )

# #     print("\nNiche Analysis Successfully Generated!")

# #     return parsed_result


# # # ==========================================
# # # 5. STANDALONE TEST
# # # ==========================================

# # async def main():

# #     business_information = """
# #     Business Name: Rupa Bangles

# #     Business Niche: Fashion Jewelry & Traditional Bangles

# #     Business Location: Dhaka, Bangladesh

# #     Business Description:
# #     Rupa Bangles sells traditional, handmade, and modern
# #     fashionable bangles for women.

# #     Business Goals:
# #     Build brand awareness, attract local customers,
# #     and increase online sales.
# #     """

# #     result = await niche_analyzer(
# #         business_information=business_information,
# #     )

# #     print("\n========== FINAL NICHE ANALYSIS ==========")

# #     print(result.model_dump_json(indent=2))

# #     print("\nResult type:", type(result))


# # if __name__ == "__main__":
# #     import asyncio

# #     asyncio.run(main())



# import asyncio
# import json
# import os

# from dotenv import load_dotenv
# from tavily import TavilyClient

# from langchain.agents import create_agent
# from langchain.tools import tool

# from app.utils.llm import fast_llm
# from app.schemas.niche_schema import NicheAnalysis
# from app.system_prompts.niche_prompt import NICHE_SYSTEM_PROMPT


# load_dotenv()


# # --------------------------------------------------
# # 1. TAVILY CLIENT
# # --------------------------------------------------

# tavily_client = TavilyClient(
#     api_key=os.getenv("TAVILY_API_KEY")
# )


# # --------------------------------------------------
# # 2. TAVILY SEARCH TOOL
# # --------------------------------------------------

# @tool
# def niche_search(query: str) -> str:
#     """
#     Search the web for industry, market, business,
#     product, and niche-related information.
#     """

#     try:
#         response = tavily_client.search(
#             query=query,
#             search_depth="advanced",
#             max_results=5,
#         )

#         results = response.get("results", [])

#         if not results:
#             return "No relevant search results were found."

#         formatted_results = []

#         for result in results:
#             formatted_results.append(
#                 f"""
#                 Title: {result.get("title", "N/A")}
#                 URL: {result.get("url", "N/A")}
#                 Content: {result.get("content", "N/A")}
#                 """
#             )

#         return "\n".join(formatted_results)

#     except Exception as e:
#         return f"Tavily search failed: {str(e)}"


# # --------------------------------------------------
# # 3. NICHE RESEARCH AGENT
# # --------------------------------------------------

# niche_research_agent = create_agent(
#     model=fast_llm,
#     tools=[niche_search],
#     system_prompt=NICHE_SYSTEM_PROMPT,
# )


# # --------------------------------------------------
# # 4. STRUCTURED OUTPUT LLM
# # --------------------------------------------------

# niche_structured_llm = fast_llm.with_structured_output(
#     NicheAnalysis,
#     method="json_mode",
#     strict = True ,
#     include_raw=True,
# )


# # --------------------------------------------------
# # 5. STRUCTURED OUTPUT PROMPTS
# # --------------------------------------------------

# NICHE_STRUCTURED_SYSTEM_PROMPT = """
# You are a Business Niche Analysis Generator.

# Convert the supplied business information and niche
# research report into the exact NicheAnalysis schema.

# Rules:

# - Use only information supported by the input.
# - Preserve user-provided business facts.
# - Do not invent products, services or statistics.
# - Use concise phrases instead of long explanations.
# - Generate no more than the schema's list limits.
# - Avoid repeating the same information in different fields.
# - Use assumptions only when necessary.
# - Do not add fields outside the schema.
# - Return one valid structured NicheAnalysis object.

# The output must be useful to the Audience, Competitor,
# SEO and Brand Agents.
# """

# # --------------------------------------------------
# # 6. STRUCTURED OUTPUT HELPER
# # --------------------------------------------------

# async def generate_structured_niche_analysis(
#     research_content: str,
# ) -> NicheAnalysis:

#     structured_messages = [
#         {
#             "role": "system",
#             "content": NICHE_STRUCTURED_SYSTEM_PROMPT,
#         },
#         {
#             "role": "user",
#             "content": f"""
#             Convert the following business research into
#             the required NicheAnalysis JSON object.

#             BUSINESS RESEARCH:

#             {research_content}
#             """,
#         },
#     ]

#     # First structured output attempt
#     structured_response = await niche_structured_llm.ainvoke(
#         structured_messages
#     )

#     print("\n========== NICHE STRUCTURED OUTPUT DEBUG ==========")

#     print("\nRAW RESPONSE:")
#     print(structured_response["raw"])

#     print("\nPARSED RESPONSE:")
#     print(structured_response["parsed"])

#     print("\nPARSING ERROR:")
#     print(structured_response["parsing_error"])

#     # --------------------------------------------------
#     #  Retry if structured output parsing fails
#     # --------------------------------------------------

#     if structured_response["parsing_error"] is not None:

#         print("\nStructured output failed. Retrying...")

#         retry_messages = structured_messages + [
#             {
#                 "role": "assistant",
#                 "content": structured_response["raw"].content,
#             },
#             {
#                 "role": "user",
#                 "content": """
#                 Your previous response was invalid.

#                 Correct the output and return exactly ONE
#                 valid JSON object.

#                 IMPORTANT:
#                 - Start with { and end with }.
#                 - Do not return a JSON array.
#                 - Do not put field names and colons in
#                   separate values.
#                 - Follow the provided Pydantic schema.
#                 - Include all required fields.
#                 - Do not include explanations or Markdown.
#                 - Return valid JSON only.
#                 """,
#             },
#         ]

#         structured_response = await niche_structured_llm.ainvoke(
#             retry_messages
#         )

#         print("\n========== NICHE RETRY DEBUG ==========")

#         print("\nRETRY RAW RESPONSE:")
#         print(structured_response["raw"])

#         print("\nRETRY PARSED RESPONSE:")
#         print(structured_response["parsed"])

#         print("\nRETRY PARSING ERROR:")
#         print(structured_response["parsing_error"])

#     # --------------------------------------------------
#     #  Final validation
#     # --------------------------------------------------

#     if structured_response["parsing_error"] is not None:
#         raise structured_response["parsing_error"]

#     parsed_result = structured_response["parsed"]

#     if not isinstance(parsed_result, NicheAnalysis):
#         raise ValueError(
#             "Niche Analysis did not return a valid "
#             "NicheAnalysis object."
#         )

#     return parsed_result


# # --------------------------------------------------
# # 7. MAIN NICHE ANALYZER
# # --------------------------------------------------

# async def niche_analyzer(
#     business_information: str,
#     revision_feedback: str | None = None,
# ) -> NicheAnalysis:

#     print("\nStarting Niche Research...")

#     research_prompt = f"""
#     Research the following business and its industry.

#     BUSINESS INFORMATION:

#     {business_information}

#     """

#     if revision_feedback:
#         research_prompt += f"""
#         HUMAN REVIEW FEEDBACK:

#         {revision_feedback}

#         Consider this feedback carefully when conducting
#         the research and preparing the findings.
#         """

#     # Stage 1: Research using Tavily
#     research_result = await niche_research_agent.ainvoke(
#         {
#             "messages": [
#                 {
#                     "role": "user",
#                     "content": research_prompt,
#                 }
#             ]
#         }
#     )

#     research_content = research_result["messages"][-1].content

#     if not research_content:
#         raise ValueError(
#             "Niche research agent returned empty research."
#         )

#     print("\nNiche Research Completed.")

#     # Stage 2: Generate structured Pydantic output
#     print("\nGenerating Structured Niche Analysis...")

#     niche_result = await generate_structured_niche_analysis(
#         research_content=research_content
#     )

#     print("\nNiche Analysis Successfully Generated!")

#     return niche_result


# # --------------------------------------------------
# # 8. STANDALONE TEST
# # --------------------------------------------------

# async def main():

#     business_information = """
#     Business Name: Rupa Bangles

#     Business Niche: Fashion Accessories and Bangles

#     Business Location: Dhaka, Bangladesh

#     Business Description:
#     Rupa Bangles sells fashionable and traditional bangles
#     for women, including stylish and affordable collections.

#     Business Goal:
#     Build brand awareness, attract customers, and increase
#     online sales through a professional business website.
#     """

#     result = await niche_analyzer(
#         business_information=business_information
#     )

#     print("\n========== FINAL NICHE ANALYSIS ==========")

#     print(result.model_dump_json(indent=2))

#     print("\nResult type:", type(result))


# if __name__ == "__main__":
#     asyncio.run(main())


import asyncio
import os

from dotenv import load_dotenv
from tavily import TavilyClient

from langchain.agents import create_agent
from langchain.tools import tool

from app.utils.llm import fast_llm, structured_llm
from app.schemas.niche_schema import NicheAnalysis
from app.system_prompts.niche_prompt import NICHE_SYSTEM_PROMPT


load_dotenv()


# --------------------------------------------------
# 1. TAVILY CLIENT
# --------------------------------------------------

tavily_api_key = os.getenv("TAVILY_API_KEY")

if not tavily_api_key:
    raise ValueError("TAVILY_API_KEY is missing.")

tavily_client = TavilyClient(api_key=tavily_api_key)


# --------------------------------------------------
# 2. TAVILY SEARCH TOOL
# --------------------------------------------------

@tool
def niche_search(query: str) -> str:
    """
    Search for relevant business niche and industry
    information using Tavily.
    """

    try:
        response = tavily_client.search(
            query=query,
            search_depth="advanced",
            max_results=3,
        )

        results = response.get("results", [])

        if not results:
            return "No relevant search results were found."

        formatted_results = []

        for result in results:
            formatted_results.append(
                f"""
Title: {result.get("title", "N/A")}
URL: {result.get("url", "N/A")}
Content: {result.get("content", "N/A")[:1200]}
"""
            )

        return "\n".join(formatted_results)

    except Exception as e:
        return f"Tavily search failed: {str(e)}"


# --------------------------------------------------
# 3. NICHE RESEARCH AGENT
# --------------------------------------------------

niche_research_agent = create_agent(
    model=fast_llm,
    tools=[niche_search],
    system_prompt=NICHE_SYSTEM_PROMPT,
)


# --------------------------------------------------
# 4. STRUCTURED OUTPUT LLM
# --------------------------------------------------

niche_structured_llm = structured_llm.with_structured_output(
    NicheAnalysis,
    method="json_schema",
    strict=True,
    include_raw=True,
)


# --------------------------------------------------
# 5. STRUCTURED OUTPUT PROMPT
# --------------------------------------------------

NICHE_STRUCTURED_SYSTEM_PROMPT = """
You are a Business Niche Analysis Generator.

Your task is to convert the supplied business information
and niche research into a valid JSON object.

IMPORTANT:
- Use exactly the field names defined in the Pydantic schema below.
- Do not rename, combine, or nest fields.
- Do not create additional fields.
- Every required field must be included.
- Keep all list fields within their maximum limits.
- Do not invent unsupported business facts.
- Use the original business information for business identity,
  niche, and location.
- Return only a valid JSON object.
- Do not include Markdown code fences or explanations.

Field requirements:

1. business_name: Business name.
2. business_niche: Business industry or niche.
3. location: Business location.
4. business_summary: Concise business description.
5. products_and_services: Maximum 8 items.
6. business_model: Business operating and revenue model.
7. target_market: Main target market.
8. market_positioning: Market positioning statement.
9. usp_opportunities: Maximum 3 items.
10. website_type: Recommended website type.
11. essential_pages: Maximum 8 items.
12. required_features: Maximum 5 items.
13. business_opportunities: Maximum 3 items.
14. industry_challenges: Maximum 3 items.
15. assumptions: Maximum 3 items.

Use the exact top-level field names above.
Do not combine business_model and target_market.
Do not combine market_positioning and usp_opportunities.
"""


# --------------------------------------------------
# 6. RESEARCH CONTENT EXTRACTION
# --------------------------------------------------

def extract_research_content(research_result: dict) -> str:
    """
    Extract the final AI research response.

    If the agent does not provide a final text response,
    use available Tavily tool results as a fallback.
    """

    messages = research_result.get("messages", [])

    print("\n========== NICHE RESEARCH DEBUG ==========")

    for index, message in enumerate(messages):
        print(f"\nMESSAGE {index}")
        print("TYPE:", type(message).__name__)
        print("CONTENT:", repr(message.content))
        print(
            "TOOL CALLS:",
            getattr(message, "tool_calls", None),
        )

    # First, find the last non-empty AI text response.
    for message in reversed(messages):

        if message.type != "ai":
            continue

        content = message.content

        if isinstance(content, str) and content.strip():
            return content.strip()

        # Some models return content as a list of blocks.
        if isinstance(content, list):
            text_parts = []

            for block in content:
                if isinstance(block, dict):
                    if block.get("type") == "text":
                        text_parts.append(block.get("text", ""))

            extracted_text = "\n".join(text_parts).strip()

            if extracted_text:
                return extracted_text

    # Fallback: collect successful Tavily tool responses.
    tool_results = []

    for message in messages:

        if message.type == "tool":
            content = message.content

            if isinstance(content, str) and content.strip():
                if not content.startswith("Tavily search failed:"):
                    tool_results.append(content)

    if tool_results:
        print("\nUsing Tavily tool results as research fallback.")
        return "\n\n".join(tool_results)

    raise ValueError(
        "Niche research agent returned no usable research. "
        "Check the research debug output."
    )


# --------------------------------------------------
# 7. STRUCTURED OUTPUT HELPER
# --------------------------------------------------

async def generate_structured_niche_analysis(
    business_information: str,
    research_content: str,
) -> NicheAnalysis:

    structured_messages = [
        {
            "role": "system",
            "content": NICHE_STRUCTURED_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": f"""
BUSINESS INFORMATION:
{business_information}

NICHE RESEARCH:
{research_content}

Convert both inputs into the required NicheAnalysis object.
Preserve the user's business information and use research
only where it is relevant.
""",
        },
    ]

    structured_response = await niche_structured_llm.ainvoke(
        structured_messages
    )

    print("\n========== NICHE STRUCTURED OUTPUT DEBUG ==========")

    print("\nRAW RESPONSE:")
    print(structured_response["raw"])

    print("\nPARSED RESPONSE:")
    print(structured_response["parsed"])

    print("\nPARSING ERROR:")
    print(structured_response["parsing_error"])

    # --------------------------------------------------
    # RETRY ON PARSING FAILURE
    # --------------------------------------------------

    if (
        structured_response["parsing_error"] is not None
        or structured_response["parsed"] is None
    ):

        print("\nStructured output failed. Retrying...")

        retry_messages = structured_messages + [
            {
                "role": "assistant",
                "content": structured_response["raw"].content or "",
            },
            {
                "role": "user",
                "content": f"""
The previous structured output was invalid.

Correct it and return exactly one valid NicheAnalysis object.

Validation error:
{structured_response["parsing_error"]}

Required field names:
{list(NicheAnalysis.model_fields.keys())}

Requirements:
- Follow the Pydantic schema exactly.
- Include all required fields.
- Respect every list limit.
- Do not return a JSON array.
- Do not add explanations or Markdown.
- Do not invent missing business facts.
- Return the corrected structured object only.
""",
            },
        ]

        structured_response = await niche_structured_llm.ainvoke(
            retry_messages
        )

        print("\n========== NICHE RETRY DEBUG ==========")
        print("\nRETRY RAW RESPONSE:")
        print(structured_response["raw"])

        print("\nRETRY PARSED RESPONSE:")
        print(structured_response["parsed"])

        print("\nRETRY PARSING ERROR:")
        print(structured_response["parsing_error"])

    # --------------------------------------------------
    # FINAL VALIDATION
    # --------------------------------------------------

    if (
        structured_response["parsing_error"] is not None
        or structured_response["parsed"] is None
    ):
        raise ValueError(
            "Niche structured output parsing failed."
        ) from structured_response["parsing_error"]

    parsed_result = structured_response["parsed"]

    if not isinstance(parsed_result, NicheAnalysis):
        raise ValueError(
            "Niche Analysis did not return a valid "
            "NicheAnalysis object."
        )

    return parsed_result


# --------------------------------------------------
# 8. MAIN NICHE ANALYZER
# --------------------------------------------------

async def niche_analyzer(
    business_information: str,
    revision_feedback: str | None = None,
) -> NicheAnalysis:

    print("\nStarting Niche Research...")

    research_prompt = f"""
Research the following business and its industry.

BUSINESS INFORMATION:
{business_information}
"""

    if revision_feedback:
        research_prompt += f"""

HUMAN REVIEW FEEDBACK:
{revision_feedback}

Consider this feedback when conducting the research.
Do not invent facts to satisfy the feedback.
"""

    # --------------------------------------------------
    # STAGE 1: NICHE RESEARCH
    # --------------------------------------------------

    research_result = await niche_research_agent.ainvoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": research_prompt,
                }
            ]
        }
    )

    research_content = extract_research_content(research_result)

    print("\nNiche Research Completed.")

    print("\n========== FINAL RESEARCH CONTENT ==========")
    print(research_content)

    # --------------------------------------------------
    # STAGE 2: STRUCTURED NICHE ANALYSIS
    # --------------------------------------------------

    print("\nGenerating Structured Niche Analysis...")

    niche_result = await generate_structured_niche_analysis(
        business_information=business_information,
        research_content=research_content,
    )

    print("\nNiche Analysis Successfully Generated!")

    return niche_result


# --------------------------------------------------
# 9. STANDALONE TEST
# --------------------------------------------------

async def main():

    business_information = """
Business Name: Rupa Bangles

Business Niche: Fashion Accessories and Bangles

Business Location: Dhaka, Bangladesh

Business Description:
Rupa Bangles sells fashionable and traditional bangles
for women, including stylish and affordable collections.

Business Goal:
Build brand awareness, attract customers, and increase
online sales through a professional business website.
"""

    result = await niche_analyzer(
        business_information=business_information
    )

    print("\n========== FINAL NICHE ANALYSIS ==========")
    print(result.model_dump_json(indent=2))

    print("\nResult type:", type(result))


if __name__ == "__main__":
    asyncio.run(main())
