import os
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
load_dotenv()

def make_openrouter_llm(model_name: str):
    return init_chat_model(
        f"openai:{model_name}",
        base_url="https://openrouter.ai/api/v1",
        api_key=os.environ["OPENROUTER_API_KEY"],
        max_retries=2,
    )

llm = make_openrouter_llm("openrouter/free").with_fallbacks(
    [
        make_openrouter_llm("google/gemma-4-31b-it:free"),
        make_openrouter_llm("nvidia/nemotron-3-super-120b-a12b:free"),
        make_openrouter_llm("qwen/qwen3-next-80b-a3b-instruct:free"),
    ]
)
# print(llm)