import asyncio
from langchain.agents import create_agent
from app.utils.llm import fast_llm, structured_llm
from app.schemas.niche_schema import NicheAnalysis
from app.system_prompts.niche_prompt import NICHE_SYSTEM_PROMPT
from app.tools.research import niche_search


# --------------------------------------------------
# NICHE RESEARCH AGENT
# --------------------------------------------------

niche_research_agent = create_agent(
    model=fast_llm,
    tools=[niche_search],
    system_prompt=NICHE_SYSTEM_PROMPT,
)


# --------------------------------------------------
# STRUCTURED OUTPUT LLM
# --------------------------------------------------

niche_structured_llm = structured_llm.with_structured_output(
    NicheAnalysis,
    method="json_schema",
    strict=True,
    include_raw=True,
)


# --------------------------------------------------
# STRUCTURED OUTPUT PROMPT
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
# RESEARCH CONTENT EXTRACTION
# --------------------------------------------------

def extract_research_content(research_result: dict) -> str:
    """
    Extract the final AI research response.

    If the agent does not provide a final text response,
    use available Tavily tool results as a fallback.
    """

    messages = research_result.get("messages", [])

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
# STRUCTURED OUTPUT HELPER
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

        from app.utils.usage import agent_scope
        with agent_scope("niche", attempt=2):
            structured_response = await niche_structured_llm.ainvoke(retry_messages)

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
# MAIN NICHE ANALYZER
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

    print("\nGenerating Structured Niche Analysis...")

    niche_result = await generate_structured_niche_analysis(
        business_information=business_information,
        research_content=research_content,
    )

    print("\nNiche Analysis Successfully Generated!")

    return niche_result


# --------------------------------------------------
# STANDALONE TEST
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
