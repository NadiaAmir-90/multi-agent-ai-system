# # import os
# # from dotenv import load_dotenv
# # from langchain.chat_models import init_chat_model
# # load_dotenv()

# # def make_openrouter_llm(model_name: str):
# #     return init_chat_model(
# #         f"openai:{model_name}",
# #         base_url="https://openrouter.ai/api/v1",
# #         api_key=os.environ["OPENROUTER_API_KEY"],
# #         max_retries=2,
# #         max_tokens=16000,
# #         extra_body={"reasoning": {"effort": "none"}},
# #     )

# # llm = make_openrouter_llm("openrouter/free").with_fallbacks(
# #     [
# #         make_openrouter_llm("google/gemma-4-31b-it:free"),
# #         make_openrouter_llm("nvidia/nemotron-3-super-120b-a12b:free"),
# #         make_openrouter_llm("qwen/qwen3-next-80b-a3b-instruct:free"),
# #     ]
# # )
# # # print(llm)
# # # Dedicated LLM for structured output
# # structured_llm = make_openrouter_llm(
# #     "openai/gpt-4o-mini"
# # )



# import os
# from dotenv import load_dotenv
# from langchain.chat_models import init_chat_model

# load_dotenv()


# def make_openrouter_llm(model_name: str):
#     return init_chat_model(
#         f"openai:{model_name}",
#         base_url="https://openrouter.ai/api/v1",
#         api_key=os.environ["OPENROUTER_API_KEY"],
#         max_retries=2,
#         max_tokens=16000,
#         extra_body={"reasoning": {"effort": "none"}},
#     )


# # ---------------------------------
# # 1. Fast LLM
# # ---------------------------------

# fast_llm = make_openrouter_llm(
#     "google/gemma-4-31b-it:free"
# ).with_fallbacks(
#     [
#         make_openrouter_llm("openrouter/free"),
#         make_openrouter_llm("qwen/qwen3-next-80b-a3b-instruct:free"),
#     ]
# )


# # ---------------------------------
# # 2. Research LLM
# # ---------------------------------

# research_llm = make_openrouter_llm(
#     "nvidia/nemotron-3-ultra-550b-a55b:free"
# ).with_fallbacks(
#     [
#         make_openrouter_llm("qwen/qwen3-next-80b-a3b-instruct:free"),
#         make_openrouter_llm("openrouter/free"),
#     ]
# )


# # ---------------------------------
# # 3. Structured Output LLM
# # ---------------------------------

# structured_llm = make_openrouter_llm(
#     "openai/gpt-4o-mini"
# )


import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()

def make_groq_llm(model_name: str):
    return ChatGroq(
        model=model_name,
        api_key=os.getenv("GROQ_API_KEY"),
        temperature=0,
        max_tokens=8192,
        max_retries=2,
    )

# Lightweight tasks
fast_llm = make_groq_llm("openai/gpt-oss-20b")

# Research and complex analysis
research_llm = make_groq_llm("openai/gpt-oss-120b")

# Structured output
structured_llm = make_groq_llm("openai/gpt-oss-20b")