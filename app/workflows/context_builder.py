
from typing import Any


def to_dict(value: Any) -> Any:
    """Convert Pydantic objects into dictionaries recursively."""
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")

    if isinstance(value, dict):
        return {
            key: to_dict(item)
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [to_dict(item) for item in value]

    return value


def build_shared_context(state: dict) -> dict:
    """
    Extract information that all generation agents need.
    """

    wireframe = to_dict(state["wireframe"])

    return {
        "business_information": state.get(
            "business_information", ""
        ),

        "website_overview": wireframe.get(
            "website_overview", {}
        ),

        "sitemap": wireframe.get("sitemap", []),

        "navigation": wireframe.get(
            "navigation", []
        ),

        "global_elements": wireframe.get(
            "global_elements", {}
        ),

        "brand_guidelines": to_dict(
            state.get("brand_guidelines", {})
        ),
    }


def build_content_context(state: dict) -> dict:
    """
    Build context specifically for the Content Agent.
    """

    wireframe = to_dict(state["wireframe"])
    shared_context = build_shared_context(state)

    pages = []

    for page in wireframe.get("page_wireframes", []):
        sections = []

        for section in page.get("sections", []):
            sections.append({
                "section_id": section["section_id"],
                "section_name": section.get("section_name"),
                "purpose": section.get("purpose"),

                "content_requirements": section.get(
                    "content_requirements", {}
                ),

                "cta_requirements": section.get(
                    "cta_requirements", []
                ),
            })

        pages.append({
            "page_id": page["page_id"],
            "page_name": page.get("page_name"),
            "page_purpose": page.get("page_purpose"),

            "seo_requirements": page.get(
                "seo_requirements", {}
            ),

            "sections": sections,
        })

    return {
        **shared_context,

        "niche_analysis": to_dict(
            state.get("niche_analysis", {})
        ),

        "audience_analysis": to_dict(
            state.get("audience_analysis", {})
        ),

        "seo_analysis": to_dict(
            state.get("seo_analysis", {})
        ),

        "pages": pages,
    }


def build_design_context(state: dict) -> dict:
    """
    Build context specifically for the Design Agent.
    """

    wireframe = to_dict(state["wireframe"])
    shared_context = build_shared_context(state)

    pages = []

    for page in wireframe.get("page_wireframes", []):
        sections = []

        for section in page.get("sections", []):
            sections.append({
                "section_id": section["section_id"],
                "section_name": section.get("section_name"),
                "purpose": section.get("purpose"),

                "components": section.get(
                    "components", []
                ),

                "design_requirements": section.get(
                    "design_requirements", {}
                ),

                # The Design Agent needs to know
                # where images will be placed.
                "image_placements": [
                    {
                        "asset_id": image["asset_id"],
                        "purpose": image.get("purpose"),
                        "preferred_aspect_ratio": image.get(
                            "preferred_aspect_ratio"
                        ),
                        "placement": image.get("placement"),
                    }
                    for image in section.get(
                        "image_requirements", []
                    )
                ],
            })

        pages.append({
            "page_id": page["page_id"],
            "page_name": page.get("page_name"),
            "page_purpose": page.get("page_purpose"),
            "sections": sections,
        })

    return {
        **shared_context,

        "audience_analysis": to_dict(
            state.get("audience_analysis", {})
        ),

        "competitor_analysis": to_dict(
            state.get("competitor_analysis", {})
        ),

        "pages": pages,
    }


def build_image_context(state: dict) -> dict:
    """
    Build context specifically for the Image Agent.
    """

    wireframe = to_dict(state["wireframe"])

    shared_context = build_shared_context(state)

    pages = []

    for page in wireframe.get("page_wireframes", []):
        sections = []

        for section in page.get("sections", []):
            image_requirements = section.get(
                "image_requirements", []
            )

            if not image_requirements:
                continue

            sections.append({
                "section_id": section["section_id"],
                "section_name": section.get("section_name"),
                "purpose": section.get("purpose"),

                "image_requirements": image_requirements,
            })

        if sections:
            pages.append({
                "page_id": page["page_id"],
                "page_name": page.get("page_name"),
                "page_purpose": page.get("page_purpose"),
                "sections": sections,
            })

    return {
        **shared_context,
        "pages": pages,
    }


def build_generation_contexts(state: dict) -> dict:
    """
    Build all three specialized contexts.
    """

    return {
        "content": build_content_context(state),
        "design": build_design_context(state),
        "image": build_image_context(state),
    }
