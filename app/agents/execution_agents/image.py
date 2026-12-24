"""Plan image metadata. Only the renderer may obtain photo bytes."""

from typing import Any
from app.agents.execution_agents.generation import generate
from app.schemas.image_schema import ImageAsset, ImageOutput
from app.system_prompts.image_prompt import IMAGE_SYSTEM_PROMPT


async def image_agent(context: dict[str, Any]) -> ImageOutput:
    if context.get("pages") == []:
        return ImageOutput(assets=[])
    requested = {
        (page["page_id"], section["section_id"], spec["asset_id"]): spec
        for page in context["pages"]
        for section in page.get("sections", [])
        for spec in section.get("image_requirements", [])
    }
    if context.get("page_task") and not requested:
        return ImageOutput(assets=[])
    try:
        result = await generate(context, IMAGE_SYSTEM_PROMPT, ImageOutput)
    except ValueError:
        if context.get("page_task") or not requested:
            raise
        result = ImageOutput(assets=[])
    if any(asset.source != "placeholder" for asset in result.assets):
        raise ValueError("No verified image sources were provided.")
    if context.get("page_task") or not requested:
        return result
    by_id = {(a.page_id, a.section_id, a.asset_id): a for a in result.assets}
    assets = []
    for key, spec in requested.items():
        if key in by_id:
            assets.append(by_id[key])
            continue
        # Preserve the approved slot even when a model omits an image.
        page, section, asset = key
        tags = [t.strip() for t in spec["search_keywords"] if t.strip()] or [
            "photography"
        ]
        assets.append(
            ImageAsset(
                page_id=page,
                section_id=section,
                asset_id=asset,
                description=spec["subject_description"].strip() or tags[0],
                alt_text=spec["alt_text_guidance"].strip() or tags[0],
                search_keywords=tags,
                width=960,
                height=800,
            )
        )
    return ImageOutput(assets=assets)
