from app.agents.execution_agents.generation import generate
from app.schemas.content_schema import ContentOutput
from app.system_prompts.content_prompt import CONTENT_SYSTEM_PROMPT

PROMPT = CONTENT_SYSTEM_PROMPT + """
Return exactly one page.
Use [] for empty items, paragraphs and ctas.
Never put key_points in the output.
Each section needs a heading.
Each item must have title and description. Supply a unique, stable item_id per item within a section using short slugs.
Record unknown facts in missing_information
instead of inventing them.
"""

async def content_agent(context):

    if context.get("page_task"):
        return await generate(context, PROMPT, ContentOutput)
    if not context.get("sitemap"):
        return await generate(
            context,
            CONTENT_SYSTEM_PROMPT,
            ContentOutput
        )

    pages = []
    gaps = []

    brand = context.get("brand_guidelines", {})

    for page in context["pages"]:

        pid = page["page_id"]

        try:

            result = await generate(
                dict(context, pages=[page]),
                PROMPT,
                ContentOutput
            )

            pages.extend(result.pages)
            gaps.extend(result.missing_information)

            continue

        except ValueError as error:

            warning = (
                f"DRAFT: {pid} needs copy review "
                f"({type(error).__name__})"
            )

            print(warning, flush=True)

            gaps.append(warning)

        # Fallback content from existing wireframe
        seo = page.get("seo_requirements") or {}

        description = (
            seo.get("meta_description_requirement")
            or page["page_purpose"]
        )

        sections = []

        for spec in page["sections"]:

            sid = spec["section_id"]

            heading = spec["section_name"]

            if sid == "hero":
                heading = brand.get("tagline") or heading

            sections.append(
                dict(
                    section_id=sid,
                    heading=heading,
                    paragraphs=[] if sections else [description],
                    ctas=[
                        dict(
                            label=c["label"],
                            destination_page_id=c.get(
                                "destination_page_id"
                            )
                        )
                        for c in spec["cta_requirements"]
                    ],
                    missing_information=[warning],
                )
            )

        pages.append(
            dict(
                page_id=pid,
                meta_title=(
                    seo.get("meta_title_requirement")
                    or page["page_name"]
                ),
                meta_description=description,
                sections=sections,
            )
        )

    return ContentOutput(
        pages=pages,
        missing_information=gaps
    )
