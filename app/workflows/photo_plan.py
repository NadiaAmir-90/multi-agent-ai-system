"""Complete a wireframe's visual slots before any generation workers see it."""

import re
from app.schemas.wireframe_schema import WireframeOutput, ImageRequirement


def wants_photos(info: str) -> bool:
    return not re.search(
        r"\b(?:no (?:stock )?(?:images?|photos?|pictures?)|without (?:any )?(?:images?|photos?|pictures?)|text[- ]only)\b",
        info,
        re.I,
    )


def niche(info):
    line = re.search(r"(?im)^(?:business )?niche\s*:\s*([^\n|]+)", info)
    return line.group(1).strip() if line else ""


def complete_photo_plan(raw, info):
    wire = WireframeOutput.model_validate(raw).model_copy(deep=True)
    used = {
        a.asset_id
        for p in wire.page_wireframes
        for s in p.sections
        for a in s.image_requirements
    }
    home = next((p.page_id for p in wire.sitemap if not p.url_slug.strip("/")), None)
    home = home or next(
        (p.page_id for p in wire.sitemap if p.page_id.casefold() == "home"),
        wire.sitemap[0].page_id,
    )
    topic = niche(info) or wire.website_overview.website_type or "business"
    for page in wire.page_wireframes:
        if not wants_photos(info):
            for section in page.sections:
                section.image_requirements = []
            continue
        if page.page_id == home:
            section = page.sections[0]
        elif re.search(
            r"\b(about|services?|products?|shop|collection|portfolio|gallery|menu|rooms?|destinations?)\b",
            (page.page_id + " " + page.page_name).replace("_", " "),
            re.I,
        ):
            if any(s.image_requirements for s in page.sections):
                continue
            section = next(
                (
                    s
                    for s in page.sections
                    if not re.search("filter|sort|search|form", s.section_name, re.I)
                ),
                None,
            )
            if section is None:
                continue
        else:
            continue
        if section.image_requirements:
            continue
        key = f"{section.section_id}-photo"
        while key in used:
            key += "-2"
        used.add(key)
        section.image_requirements.append(
            ImageRequirement(
                asset_id=key,
                purpose=section.purpose,
                subject_description=f"{topic}, {section.section_name}",
                search_keywords=[topic],
                visual_style="Editorial photography",
                preferred_aspect_ratio="4:3",
                placement="Beside section copy",
                alt_text_guidance="Describe the selected illustrative photograph.",
            )
        )
        if len(section.components) < 10 and not any(
            "image" in c.lower() for c in section.components
        ):
            section.components.append("Image")
    return wire
