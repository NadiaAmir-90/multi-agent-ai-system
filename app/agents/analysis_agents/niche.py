# import os
# from dotenv import load_dotenv
# load_dotenv()
# from langchain.agents import create_agent
# from app.system_prompts.niche_prompt import NICHE_SYSTEM_PROMPT
# from tavily import TavilyClient
# from langchain.tools import tool
# from app.schemas.niche_schema import NicheAnalysis
# from app.agents.analysis_agents.audience import audience_analyser
# from app.utils.llm import llm

# tavily = TavilyClient(
#     api_key =os.getenv("TAVILY_API_KEY") 
# )

# @tool
# def niche_search(query:str)->dict:
#     """
#     Search the web for business niche information,
#     industry trends, market opportunities, and business models.
#     """
#     return tavily.search(
#         query = query,
#         search_depth = "advanced", #  controls the depth of Tavily's search. search the in-depth for most relevant results . 
#         max_results=5
#     )

# agent = create_agent(
#     model = llm ,
#     tools = [niche_search],
#     system_prompt = NICHE_SYSTEM_PROMPT 
# )

# # with_structured_output() : this method converted the output with predefined schema (pydantic class)
# structured_llm = llm.with_structured_output(NicheAnalysis)
# print("Enter business information : ")

# user_lines =[]
# while True :
#     line =input()
#     if line.strip().upper()=="END":
#         break
#     user_lines.append(line)

# user_input = "\n".join(user_lines)

# response = agent.invoke({
#     "messages" :[{"role":"user", "content":user_input}]
# })
# response_content =response["messages"][-1].content
# structured_response = structured_llm.invoke([
#     {
#         "role": "system",
#         "content": """
#         Convert the business niche research into the provided
#         structured schema.

#         Preserve the research findings.
#         Do not invent statistics, facts or sources.
#         Use null for unavailable optional information.
#         Keep lists organized and concise.
#         """
#     },
#     {
#         "role": "user",
#         "content": f"""
#         Original business information:
#         {user_input}

#         Research report:
#         {response_content}
#         """
#     }
# ])
# audience_response = audience_analyser(structured_response)
# print(structured_response.model_dump_json(indent=2))
# print(audience_response.model_dump_json(indent=2))

import os
from dotenv import load_dotenv
from tavily import TavilyClient
from langchain.tools import tool
from langchain.agents import create_agent
from app.utils.llm import llm
from app.schemas.niche_schema import NicheAnalysis
from app.system_prompts.niche_prompt import NICHE_SYSTEM_PROMPT

load_dotenv()

tavily = TavilyClient(
    api_key=os.environ["TAVILY_API_KEY"]
)


@tool
def niche_search(query: str) -> dict:
    """Search for business niche information, industry trends,
    market opportunities, and business models."""

    return tavily.search(
        query=query,
        search_depth="advanced",
        max_results=5
    )


niche_research_agent = create_agent(
    model=llm,
    tools=[niche_search],
    system_prompt=NICHE_SYSTEM_PROMPT
)

niche_structured_llm = llm.with_structured_output(NicheAnalysis)


async def niche_analyzer(business_information: str):

    # Stage 1: Research using Tavily
    research_result = await niche_research_agent.ainvoke({
        "messages": [
            {
                "role": "user",
                "content": business_information
            }
        ]
    })

    research_content = research_result["messages"][-1].content

    # Stage 2: Convert research into Pydantic output
    structured_response = await niche_structured_llm.ainvoke([
        {
            "role": "system",
            "content": """
            Convert the business niche research into the
            NicheAnalysis schema.

            Preserve research findings.
            Do not invent statistics, facts or sources.
            Use null for unavailable optional information.
            """
        },
        {
            "role": "user",
            "content": f"""
            Original business information:
            {business_information}

            Research report:
            {research_content}
            """
        }
    ])

    return structured_response