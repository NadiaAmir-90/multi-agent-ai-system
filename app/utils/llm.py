# # # import os
# # # from dotenv import load_dotenv
# # # from langchain.chat_models import init_chat_model
# # # load_dotenv()

# # # def make_openrouter_llm(model_name: str):
# # #     return init_chat_model(
# # #         f"openai:{model_name}",
# # #         base_url="https://openrouter.ai/api/v1",
# # #         api_key=os.environ["OPENROUTER_API_KEY"],
# # #         max_retries=2,
# # #         max_tokens=16000,
# # #         extra_body={"reasoning": {"effort": "none"}},
# # #     )

# # # llm = make_openrouter_llm("openrouter/free").with_fallbacks(
# # #     [
# # #         make_openrouter_llm("google/gemma-4-31b-it:free"),
# # #         make_openrouter_llm("nvidia/nemotron-3-super-120b-a12b:free"),
# # #         make_openrouter_llm("qwen/qwen3-next-80b-a3b-instruct:free"),
# # #     ]
# # # )
# # # # print(llm)
# # # # Dedicated LLM for structured output
# # # structured_llm = make_openrouter_llm(
# # #     "openai/gpt-4o-mini"
# # # )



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


# # # ---------------------------------
# # # 1. Fast LLM
# # # ---------------------------------

# # fast_llm = make_openrouter_llm(
# #     "google/gemma-4-31b-it:free"
# # ).with_fallbacks(
# #     [
# #         make_openrouter_llm("openrouter/free"),
# #         make_openrouter_llm("qwen/qwen3-next-80b-a3b-instruct:free"),
# #     ]
# # )


# # # ---------------------------------
# # # 2. Research LLM
# # # ---------------------------------

# # research_llm = make_openrouter_llm(
# #     "nvidia/nemotron-3-ultra-550b-a55b:free"
# # ).with_fallbacks(
# #     [
# #         make_openrouter_llm("qwen/qwen3-next-80b-a3b-instruct:free"),
# #         make_openrouter_llm("openrouter/free"),
# #     ]
# # )


# # # ---------------------------------
# # # 3. Structured Output LLM
# # # ---------------------------------

# # structured_llm = make_openrouter_llm(
# #     "openai/gpt-4o-mini"
# # )


# # import os
# # from dotenv import load_dotenv
# # from langchain_groq import ChatGroq

# # load_dotenv()

# # def make_groq_llm(model_name: str):
# #     return ChatGroq(
# #         model=model_name,
# #         api_key=os.getenv("GROQ_API_KEY"),
# #         temperature=0,
# #         max_tokens=8192,
# #         max_retries=2,
# #     )

# # # Lightweight tasks
# # fast_llm = make_groq_llm("openai/gpt-oss-20b")

# # # Research and complex analysis
# # research_llm = make_groq_llm("openai/gpt-oss-120b")

# # # Structured output
# # structured_llm = make_groq_llm("openai/gpt-oss-20b")


# import os
# from dotenv import load_dotenv
# from langchain_groq import ChatGroq

# load_dotenv()

# GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# if not GROQ_API_KEY:
#     raise ValueError("GROQ_API_KEY is missing from environment variables")


# def make_groq_llm(
#     model_name: str,
#     max_tokens: int = 2048,
#     temperature: float = 0,
# ):
#     return ChatGroq(
#         model=model_name,
#         api_key=GROQ_API_KEY,
#         temperature=temperature,
#         max_tokens=max_tokens,
#         max_retries=1,
#         timeout=60,
#     )


# # Lightweight tasks: simple reasoning and agent coordination
# fast_llm = make_groq_llm(
#     model_name="openai/gpt-oss-20b",
#     max_tokens=2048,
# )


# # Research and complex analysis
# research_llm = make_groq_llm(
#     model_name="openai/gpt-oss-120b",
#     max_tokens=4096,
# )

# # Structured output: Pydantic schemas and JSON generation
# structured_llm = make_groq_llm(
#     model_name="openai/gpt-oss-20b",
#     max_tokens=4096,
# )



import os
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

if not OPENROUTER_API_KEY:
    raise ValueError("OPENROUTER_API_KEY is missing from environment variables")


def make_openrouter_llm(
    model_name: str,
    max_tokens: int = 2048,
    temperature: float = 0,
):
    return init_chat_model(
        f"openai:{model_name}",
        base_url="https://openrouter.ai/api/v1",
        api_key=OPENROUTER_API_KEY,
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=1,
        timeout=60,
    )


# Lightweight tasks: simple reasoning and agent coordination
fast_llm = make_openrouter_llm(
    model_name="google/gemma-4-31b-it:free",
    max_tokens=2048,
).with_fallbacks(
    [
        make_openrouter_llm(
            "qwen/qwen3-next-80b-a3b-instruct:free",
            max_tokens=2048,
        ),
        make_openrouter_llm(
            "openrouter/free",
            max_tokens=2048,
        ),
    ]
)


# Research and complex analysis
research_llm = make_openrouter_llm(
    model_name="nvidia/nemotron-3-super-120b-a12b:free",
    max_tokens=4096,
).with_fallbacks(
    [
        make_openrouter_llm(
            "qwen/qwen3-next-80b-a3b-instruct:free",
            max_tokens=4096,
        ),
        make_openrouter_llm(
            "openrouter/free",
            max_tokens=4096,
        ),
    ]
)


# Structured output: Pydantic schemas and JSON generation
structured_llm = make_openrouter_llm(
    model_name="openai/gpt-4o-mini",
    max_tokens=4096,
)
