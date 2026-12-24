from typing import Any

from app.schemas.wireframe_schema import WireframeOutput
from app.graphs.state import WebsiteBuilderState


def to_dict(value: Any) -> Any:
    """Normalize live models and data restored from checkpoints."""
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {key: to_dict(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_dict(item) for item in value]
    return value


def _wireframe(state: WebsiteBuilderState) -> dict:
    raw = state.get("wireframe")
    if raw is None:
        raise ValueError("Generation requires a wireframe.")
    return WireframeOutput.model_validate(raw).model_dump(mode="json")


def _shared(state: WebsiteBuilderState, wireframe: dict) -> dict:
    brand = to_dict(state.get("brand_guidelines"))
    if not isinstance(brand, dict) or not brand:
        raise ValueError("Generation requires brand guidelines.")
    if state.get("brand_approved") is False:
        raise ValueError("Brand guidelines have not been approved.")
    return {
        "business_information": state.get("business_information", ""),
        "brand_guidelines": brand,
        **_pick(
            wireframe,
            "website_overview",
            "sitemap",
            "navigation",
            "global_elements",
            "assumptions",
            "missing_information",
        ),
    }


def build_shared_context(state: WebsiteBuilderState) -> dict:
    return _shared(state, _wireframe(state))


def _pick(data: dict, *keys: str) -> dict:
    return {key: data[key] for key in keys if key in data}


def _pages(wireframe: dict, worker: str) -> list[dict]:
    pages = []
    for page in wireframe["page_wireframes"]:
        item = _pick(page, "page_id", "page_name", "page_purpose")
        if worker == "content":
            item["seo_requirements"] = page["seo_requirements"]
        if worker != "image":
            item["functional_requirements"] = [
                feature
                for feature in wireframe["functional_requirements"]
                if page["page_id"] in feature["page_ids"]
            ]

        sections = []
        for section in page["sections"]:
            images = section["image_requirements"]
            if worker == "image" and not images:
                continue
            part = _pick(section, "section_id", "section_name", "purpose")
            if worker == "image":
                part["image_requirements"] = images
            else:
                part.update(
                    _pick(
                        section,
                        "components",
                        "cta_requirements",
                        f"{worker}_requirements",
                    )
                )
                if worker == "design":
                    part["image_placements"] = [
                        _pick(
                            image,
                            "asset_id",
                            "purpose",
                            "preferred_aspect_ratio",
                            "placement",
                        )
                        for image in images
                    ]
            sections.append(part)
        if sections:
            pages.append({**item, "sections": sections})
    return pages


def _context(
    state: WebsiteBuilderState, wireframe: dict, shared: dict, worker: str
) -> dict:
    context = {**shared, "pages": _pages(wireframe, worker)}
    brand = shared["brand_guidelines"]
    if worker == "image":
        context.pop("navigation")
        context.pop("global_elements")
        context.pop("sitemap")
        context["brand_guidelines"] = _pick(
            brand,
            "brand_name",
            "target_audience",
            "brand_personality",
            "color_palette",
            "imagery_style",
            "visual_direction",
            "logo_direction",
        )
        return context

    # Keep unscoped features separate without assigning them to every page.
    context["unscoped_functional_requirements"] = [
        feature
        for feature in wireframe["functional_requirements"]
        if not feature["page_ids"]
    ]
    context["audience_analysis"] = to_dict(state.get("audience_analysis", {}))
    if worker == "content":
        context["brand_guidelines"] = _pick(
            brand,
            "brand_name",
            "brand_positioning",
            "unique_value_proposition",
            "target_audience",
            "brand_personality",
            "brand_voice",
            "tone",
            "tagline",
            "key_messages",
            "cta_style",
        )
        context["niche_analysis"] = to_dict(state.get("niche_analysis", {}))
        context["seo_analysis"] = to_dict(state.get("seo_analysis", {}))
    else:
        context["competitor_analysis"] = to_dict(state.get("competitor_analysis", {}))
    return context


def _single(state: WebsiteBuilderState, worker: str) -> dict:
    wireframe = _wireframe(state)
    return _context(state, wireframe, _shared(state, wireframe), worker)


def build_content_context(state: WebsiteBuilderState) -> dict:
    return _single(state, "content")


def build_design_context(state: WebsiteBuilderState) -> dict:
    return _single(state, "design")


def build_image_context(state: WebsiteBuilderState) -> dict:
    return _single(state, "image")


def build_generation_contexts(state: WebsiteBuilderState) -> dict:
    wireframe = _wireframe(state)
    shared = _shared(state, wireframe)
    return {
        worker: _context(state, wireframe, shared, worker)
        for worker in ("content", "design", "image")
    }


def page_contexts(state, *, only=None):
    """Yield isolated role-specific data. Do not replicate research reports across pages."""
    from copy import deepcopy
    from app.database.memory import FIELDS, ROLE_RESEARCH, summaries

    wire = _wireframe(state)
    shared = _shared(state, wire)
    reports = summaries({name: state.get(name + "_analysis") for name in FIELDS})
    shared["sitemap"] = [
        _pick(p, "page_id", "page_name", "url_slug") for p in wire["sitemap"]
    ]
    for page in wire["page_wireframes"]:
        if only is not None and page["page_id"] not in only:
            continue
        single = {**wire, "page_wireframes": [page]}
        for role in ("content", "design", "image"):
            ctx = _context({}, single, shared, role)
            for key in (
                "niche_analysis",
                "competitor_analysis",
                "audience_analysis",
                "seo_analysis",
                "assumptions",
            ):
                ctx.pop(key, None)
            # An empty image plan still belongs to a particular page.
            if not ctx["pages"]:
                ctx["pages"] = [
                    {
                        **_pick(page, "page_id", "page_name", "page_purpose"),
                        "sections": [],
                    }
                ]
            if role == "content":
                sections = {s["section_id"]: s for s in page["sections"]}
                for item in ctx["pages"][0]["sections"]:
                    spec = sections[item["section_id"]]
                    item["images"] = [
                        _pick(a, "asset_id", "purpose")
                        for a in spec["image_requirements"]
                    ]
            ctx.update(
                page_task=True,
                sitemap=shared["sitemap"],
                global_elements=shared["global_elements"],
                global_design_system=state["global_design_system"],
            )
            relevant = {name: reports[name][:400] for name in ROLE_RESEARCH[role] if name in reports}
            if relevant:
                ctx["research_notes"] = relevant
            yield page, role, deepcopy(ctx)
