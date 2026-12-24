"""Plan one addition or reorder, never rebuild the approved sitemap."""

import asyncio
from copy import deepcopy
import re
from app.schemas.content_schema import ContentOutput, PageContent
from app.schemas.design_schema import PageDesign
from app.schemas.edit_schema import Strict, Change, Clarify, Rejected
from app.schemas.image_schema import ImageOutput
from app.schemas.wireframe_schema import PageWireframe, SitemapPage
from app.graphs.generation_graphs.generation_validation import MAX_ATTEMPTS
from app.graphs.generation_graphs.page_generation import dispatch_pages, run_leaf
from app.graphs.execution_graphs.page_plan import page_key
from app.graphs.execution_graphs.photo_plan import wants_photos
from app.graphs.generation_graphs.website_generation import AGENT_REGISTRY


class Addition(Strict):
    page: PageWireframe
    content: PageContent
    layout: PageDesign
    images: ImageOutput
    sitemap: SitemapPage | None = None


def unique(base, used):
    name = base
    i = 2
    while name in used:
        name = f"{base}-{i}"
        i += 1
    return name


def page_request(site, text):
    match = re.fullmatch(
        r"(?:please\s+)?(?:create|add|build|make)\s+(?:(?:an?|new|the)\s+)*([\w &'-]{1,70}?)\s+page(?:\s+(?:using|with|for|in)\s+.+)?[.!]?",
        text,
        re.I,
    )
    if not match:
        return
    name = " ".join(match[1].split())
    if re.search(r"\b(section|above|below|before|after|on the|to the)\b", name, re.I):
        return
    alias = page_key(name)
    for pid, label in site.pages.items():
        if alias in (page_key(label), page_key(pid)) or (
            pid == site.home and alias == "home"
        ):
            return site.plan(
                intent="unchanged",
                scope="page",
                evidence=["page:" + pid],
                clarification=f"{label} already exists. What would you like to edit on it?",
            )
    if len(site.pages) >= 20:
        raise Clarify("This website has reached the 20-page limit.")
    if re.search(r"testimonials?|reviews?", name, re.I):
        raise Clarify(
            "Please provide verified customer quotes before adding a reviews page."
        )
    return Change(kind="add_page", page=unique(alias, site.pages), value=name)


def section_request(site, text):
    prefix = re.match(
        r"^(?:please\s+)?(add|create|insert|move|remove|delete)\s+(.+)$",
        text.strip().rstrip(".!"),
        re.I,
    )
    if not prefix:
        return
    verb, rest = prefix[1].lower(), prefix[2]
    if re.search(r"\bpage\b", rest, re.I) and not re.search(
        r"\b(section|below|above|before|after|testimonials?)\b", rest, re.I
    ):
        raise Clarify("Please specify a new page name or an existing section to edit.")
    rest = re.sub(r"^(?:(?:an?|new|the)\s+)+", "", rest, flags=re.I)
    rest, _, details = rest.partition(":")
    pid = site.page_target(rest)
    specs = site.page(pid, "wire")["sections"]
    position = "last"
    anchor = ""
    location = re.search(r"\s+(above|below|after|before)\s+(.+)$", rest, re.I)
    if location:
        anchor = site.named_section(pid, location[2])
        if not anchor:
            raise Clarify("Which existing section should this go next to?")
        position = "after" if location[1].lower() in ("below", "after") else "before"
        rest = rest[: location.start()]
    elif re.search(r"\b(first|top|beginning)\b", rest, re.I):
        position = "first"
    adding = verb in ("add", "create", "insert")
    if not adding:
        row = site.registry.get(site.selected, {})
        sid = site.named_section(pid, rest) or row.get("section")
        if not sid or (row and sid != row["section"]) or sid == anchor:
            raise Clarify(
                "Which section should I move or remove? Select the section or give its name."
            )
        if (
            "section" not in rest.lower()
            and verb != "move"
            and row.get("kind") != "section"
        ):
            raise Clarify("Please explicitly name the section to remove.")
        site.section(pid, sid)
        if verb != "move" and len(specs) == 1:
            raise Clarify(
                "A page needs at least one section. Add another section first."
            )
        if (
            verb == "move"
            and not location
            and not re.search(r"\b(first|top|beginning|last|bottom|end)\b", rest, re.I)
        ):
            raise Clarify("Where should this section go?")
        return Change(
            kind="move_section" if verb == "move" else "remove_section",
            page=pid,
            section=sid,
            position=position,
            anchor=anchor,
        )
    if len(specs) >= 20:
        raise Clarify("This page has reached the 20-section limit.")
    name = re.split(r"\s+(?:on|to|in|at|for)\s+", rest, 1, flags=re.I)[0].strip()
    name = re.sub(r"\s+section$", "", name, flags=re.I)
    if not re.fullmatch(r"[\w &'-]{1,70}", name) or name.lower() == "section":
        raise Clarify("Please give the new section a name.")
    if re.search("testimonials?|reviews?", name, re.I) and not details.strip():
        raise Clarify(
            "Please supply an approved customer quote, for example “Add testimonials below the homepage hero: [your verified quote]”."
        )
    if any(name.casefold() == s["section_name"].casefold() for s in specs):
        raise Clarify(
            "A section with this name already exists. Choose a new name or edit the existing one."
        )
    ids = {s["section_id"] for p in site.wire["page_wireframes"] for s in p["sections"]}
    sid = unique(page_key(name), ids)
    return Change(
        kind="add_section",
        page=pid,
        section=sid,
        value=name,
        content=details.strip(),
        position=position,
        anchor=anchor,
    )


def specification(site, change):
    new_page = change.kind == "add_page"
    name = change.value
    pid = change.page
    niche = site.job["brief"]["niche"]
    used = {
        s["section_id"] for p in site.wire["page_wireframes"] for s in p["sections"]
    }
    sid = change.section or unique(pid + "-cover", used)
    used = {a["asset_id"] for a in site.results["image"]["assets"]}
    images = []
    gallery = "gallery" in name.lower()
    if (new_page or gallery) and wants_photos(site.job["brief"]["description"]):
        for i in range(3 if gallery else 1):
            key = unique(sid + "-photo", used)
            used.add(key)
            images.append(
                dict(
                    asset_id=key,
                    purpose=name,
                    subject_description=f"{niche} {name}",
                    search_keywords=[niche],
                    visual_style="Editorial",
                    preferred_aspect_ratio="4:3",
                    placement="Cover" if i == 0 else "Gallery",
                    alt_text_guidance="Describe the selected photo",
                )
            )
    purpose = f"{name} for {site.pages.get(pid,name)}"
    return PageWireframe.model_validate(
        dict(
            page_id=pid,
            page_name=site.pages.get(pid, name),
            page_purpose=purpose,
            sections=[
                dict(
                    section_id=sid,
                    section_name=name,
                    purpose=purpose,
                    components=["heading", "paragraph"] + (["image"] if images else []),
                    content_requirements=dict(
                        content_type="text",
                        objective=purpose,
                        key_points=[change.content] if change.content else [],
                        required_elements=["heading"],
                    ),
                    design_requirements=dict(
                        layout_type="grid",
                        composition="balanced",
                        component_arrangement="side",
                        responsive_behavior="Stack on mobile",
                    ),
                    image_requirements=images,
                )
            ],
        )
    )


def offline_workers(site, change):
    async def content(ctx):
        page = ctx["pages"][0]
        spec = page["sections"][0]
        name = change.value
        brand = site.doc["brand_guidelines"]
        text = change.content or brand.get("brand_positioning") or brand["brand_name"]
        heading = (
            name if change.kind == "add_section" else f'{name} at {brand["brand_name"]}'
        )
        return ContentOutput.model_validate(
            dict(
                pages=[
                    dict(
                        page_id=change.page,
                        meta_title=heading,
                        meta_description=text,
                        sections=[
                            dict(
                                section_id=spec["section_id"],
                                heading=heading,
                                paragraphs=[text],
                            )
                        ],
                    )
                ]
            )
        )

    async def design(ctx):
        s = ctx["pages"][0]["sections"][0]
        return PageDesign.model_validate(
            dict(
                page_id=change.page,
                sections=[
                    dict(
                        section_id=s["section_id"],
                        layout_type="grid",
                        component_order=s["components"],
                        desktop_columns=2,
                        mobile_columns=1,
                        responsive_behavior="Stack",
                        image_placements=[
                            dict(asset_id=a["asset_id"], placement=a["placement"])
                            for a in s["image_placements"]
                        ],
                    )
                ],
            )
        )

    async def image(ctx):
        return ImageOutput.model_validate(
            dict(
                assets=[
                    dict(
                        page_id=change.page,
                        section_id=s["section_id"],
                        asset_id=a["asset_id"],
                        width=960,
                        height=800,
                        description=a["subject_description"],
                        search_keywords=a["search_keywords"],
                        alt_text=a["alt_text_guidance"],
                    )
                    for s in ctx["pages"][0]["sections"]
                    for a in s["image_requirements"]
                ]
            )
        )

    return dict(content=content, design=design, image=image)


async def generate_addition(site, change):
    from app.database.memory import evidence

    spec = specification(site, change)
    wire = deepcopy(site.wire)
    entry = None
    if change.kind == "add_page":
        entry = SitemapPage(
            page_id=change.page,
            page_name=change.value,
            url_slug="/" + change.page,
            purpose=spec.page_purpose,
            priority="Secondary",
        )
        wire["sitemap"].append(entry.model_dump())
        wire["page_wireframes"].append(spec.model_dump())
    else:
        # Generate just the new section, retaining the complete sitemap for link validation.
        wire["page_wireframes"] = [
            spec.model_dump() if p["page_id"] == change.page else p
            for p in wire["page_wireframes"]
        ]
    workers = (
        AGENT_REGISTRY if site.job["mode"] == "live" else offline_workers(site, change)
    )
    if change.content:
        # Never let a model paraphrase a supplied testimonial.
        workers = {**workers, "content": offline_workers(site, change)["content"]}
    state = dict(
        wireframe=wire,
        business_id=site.job["id"],
        brand_approved=True,
        brand_guidelines=site.doc["brand_guidelines"],
        design_plan_key=str(site.request.request_id),
        business_information=site.doc["brand_guidelines"].get("brand_positioning", ""),
        global_design_system=site.results["design"]["design_system"],
        page_tasks={},
    )
    have_assets = bool(spec.sections[0].image_requirements)
    for attempt in range(MAX_ATTEMPTS):
        sends = dispatch_pages(state, only={change.page})
        if isinstance(sends, str):
            break
        todo = []
        for send in sends:
            if not have_assets and send.arg["generation_worker_name"] == "image":
                continue
            send.arg["generation_context"]["approved_evidence"] = evidence(
                site, send.arg["generation_worker_name"], change.page
            )
            todo.append(run_leaf(send.arg, workers))
        if not todo:
            break
        for row in await asyncio.gather(*todo):
            state["page_tasks"].update(row["page_tasks"])
    outputs = {
        r["agent_name"]: r["result"]
        for r in state["page_tasks"].values()
        if "result" in r
    }
    if len(outputs) != 2 + int(have_assets):
        raise Rejected("A new page or section failed validation. Retry this addition.")
    return Addition(
        page=spec,
        content=outputs["content"]["pages"][0],
        layout=outputs["design"],
        images=outputs.get("image", {"assets": []}),
        sitemap=entry,
    )


def apply_structure(site, c, addition, styles):
    pid = c.page
    wire = site.wire
    results = site.results
    assets = results["image"]["assets"]
    if c.kind == "add_page":
        wire["sitemap"].append(addition.sitemap.model_dump())
        wire["page_wireframes"].append(addition.page.model_dump())
        for role, model in (("design", addition.layout), ("content", addition.content)):
            results[role]["pages"].append(model.model_dump())
        assets.extend(addition.images.model_dump()["assets"])
        nav = wire.setdefault("navigation", [])
        if 0 < len(nav) < 4:
            nav.append(
                dict(page_id=pid, label=c.value, order=max(n["order"] for n in nav) + 1)
            )
        return f"Added the {c.value} page"
    groups = [
        site.page(pid, role)["sections"] for role in ("wire", "content", "design")
    ]
    sid = c.section
    if c.kind == "remove_section":
        for rows in groups:
            rows[:] = [s for s in rows if s["section_id"] != sid]
        assets[:] = [a for a in assets if a["section_id"] != sid]
        for key, row in site.registry.items():
            if row["page"] == pid and row["section"] == sid:
                styles.pop(key, None)
        return f"Removed {sid}"
    if addition:
        items = [
            m.sections[0].model_dump()
            for m in (addition.page, addition.content, addition.layout)
        ]
        assets.extend(addition.images.model_dump()["assets"])
    else:
        items = [site.section(pid, sid, role) for role in ("wire", "content", "design")]
        for rows, item in zip(groups, items, strict=True):
            rows.remove(item)
    for rows, item in zip(groups, items, strict=True):
        idx = 0 if c.position == "first" else len(rows)
        if c.anchor:
            idx = next(
                i for i, s in enumerate(rows) if s["section_id"] == c.anchor
            ) + int(c.position == "after")
        rows.insert(idx, item)
    return ("Added " if addition else "Moved ") + sid
