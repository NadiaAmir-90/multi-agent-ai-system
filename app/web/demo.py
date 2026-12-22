"""Local templates for UI testing. No research, API calls or database access."""

import re
from app.workflows.intake import Brief
from app.workflows.photo_plan import wants_photos
from app.workflows.generation_validation import validate_generation_outputs
from app.agents.execution_agents.website_generator import render_website
from app.agents.execution_agents.qa import inspect_website

EXAMPLE = Brief(
    name="Rupa Bangles",
    niche="Jewelry",
    description="Handcrafted bangles from Dhaka, pairing traditional details with the ease of everyday wear.",
)


def jewelry(brief):
    return re.search(r"\b(bangles?|jewell?ery|bracelets?)\b", brief.information(), re.I)


def draft(brief, feedback="", previous=None):
    previous = previous or {}
    colors = {
        "green": "#195342",
        "blue": "#153B73",
        "teal": "#075C61",
        "purple": "#573476",
        "pink": "#91305C",
        "red": "#942F28",
        "black": "#191919",
    }
    color = next((v for k, v in colors.items() if k in feedback.lower()), None)
    if not color:
        color = (
            previous.get("color_palette")
            or [{"hex_code": "#76243F" if jewelry(brief) else "#18534F"}]
        )[0]["hex_code"]
    tagline = previous.get(
        "tagline",
        (
            "Wear your heritage with style."
            if jewelry(brief)
            else "Welcome to " + brief.name
        ),
    )
    match = re.search(r"(?i)tagline\s*:\s*(.+)", feedback)
    if match:
        tagline = match[1].strip()
    font = previous.get("typography", {}).get("heading_font", "Georgia")
    if "sans" in feedback.lower():
        font = "Arial"
    elif "serif" in feedback.lower():
        font = "Georgia"
    return dict(
        brand_name=brief.name,
        tagline=tagline,
        brand_positioning=brief.description,
        unique_value_proposition=brief.description,
        target_audience=brief.niche + " customers",
        brand_personality=["Warm", "Considered"],
        brand_voice="Warm and clear",
        tone=["Friendly"],
        key_messages=[tagline],
        logo_direction="Interlocking circles",
        imagery_style="Natural light",
        visual_direction="Editorial",
        website_design_direction="Split hero with a simple navigation bar",
        cta_style="Solid primary color",
        typography=dict(heading_font=font, body_font="Arial"),
        color_palette=[
            dict(name=n, hex_code=c, purpose=n)
            for n, c in [
                ("Primary", color),
                ("Accent", "#BD8550"),
                ("Canvas", "#FFFEFB"),
                ("Text", "#2B2025"),
            ]
        ],
    )


def template(bid, brief, brand):
    shop = bool(jewelry(brief))
    offerings = "shop" if shop else "services"
    label = "Shop" if shop else "Services"
    pages = {
        "home": "Home",
        offerings: label,
        "about": "About",
        "contact": "Contact",
        "faq": "FAQ",
    }
    system = dict(
        palette=dict(
            zip(
                ("primary", "accent", "background", "text"),
                [c["hex_code"] for c in brand["color_palette"]],
            ),
            on_primary="#FFFFFF",
        ),
        **brand["typography"],
        body_size_px=16,
        heading_size_px=66,
        spacing_scale_px=[8, 16, 32],
        radius_scale_px=[6],
        small_shadow="none",
        large_shadow="none",
        max_width_px=1200,
        mobile_breakpoint_px=700,
        component_styles=[
            dict(
                component="card",
                background="#FFFFFF",
                foreground="#231E23",
                padding_px=20,
                radius_px=6,
                shadow="none",
            )
        ]
    )
    wire = dict(
        website_overview=dict(
            website_type=brief.niche,
            website_goal=brief.description,
            target_audience_summary=brand["target_audience"],
            design_direction=brand["visual_direction"],
        ),
        global_elements={},
        sitemap=[],
        page_wireframes=[],
        navigation=[],
        missing_information=["Confirm contact details before publishing."],
    )
    assets = []
    results = dict(
        content=dict(pages=[]),
        design=dict(design_system=system, pages=[]),
        image=dict(assets=assets),
    )
    for order, (pid, name) in enumerate(pages.items(), 1):
        wire["sitemap"].append(
            dict(
                page_id=pid,
                page_name=name,
                url_slug="/" if pid == "home" else "/" + pid,
                purpose=name,
                priority="High",
            )
        )
        wire["navigation"].append(dict(page_id=pid, label=name, order=order))
        specs, copy, layouts = [], [], []
        wire["page_wireframes"].append(
            dict(page_id=pid, page_name=name, page_purpose=name, sections=specs)
        )
        results["content"]["pages"].append(
            dict(
                page_id=pid,
                meta_title=name + " | " + brief.name,
                meta_description=brief.description,
                sections=copy,
            )
        )
        results["design"]["pages"].append(dict(page_id=pid, sections=layouts))

        def add(sid, title, paragraph="", link=None, image=False, items=()):
            images = []
            placements = []
            image = image and wants_photos(brief.information())
            if image:
                key = sid + "-photo"
                images.append(
                    dict(
                        asset_id=key,
                        search_keywords=[brief.niche],
                        purpose=title,
                        subject_description=title,
                        visual_style="Natural",
                        preferred_aspect_ratio="4:3",
                        placement="side",
                        alt_text_guidance=title,
                    )
                )
                assets.append(
                    dict(
                        page_id=pid,
                        section_id=sid,
                        asset_id=key,
                        description=title,
                        search_keywords=[brief.niche],
                        alt_text=title,
                        width=960,
                        height=800,
                    )
                )
                placements.append(dict(asset_id=key, placement="side"))
            ctas = [dict(label=link[0], destination_page_id=link[1])] if link else []
            parts = ["heading"] + (["image"] if image else [])
            specs.append(
                dict(
                    section_id=sid,
                    section_name=title,
                    purpose=title,
                    components=parts,
                    image_requirements=images,
                    cta_requirements=[dict(**c, purpose=c["label"]) for c in ctas],
                    content_requirements=dict(
                        content_type="text",
                        objective=title,
                        required_elements=["heading"],
                    ),
                    design_requirements=dict(
                        layout_type="grid",
                        composition="balanced",
                        component_arrangement="side",
                        responsive_behavior="Stack",
                    ),
                )
            )
            copy.append(
                dict(
                    section_id=sid,
                    heading=title,
                    paragraphs=[paragraph] if paragraph else [],
                    ctas=ctas,
                    items=[
                        dict(item_id=k, title=t, description=d) for k, t, d in items
                    ],
                )
            )
            layouts.append(
                dict(
                    section_id=sid,
                    layout_type="grid",
                    component_order=parts,
                    desktop_columns=2,
                    mobile_columns=1,
                    responsive_behavior="Stack",
                    image_placements=placements,
                )
            )

        if pid == "home":
            add(
                "hero",
                brand["tagline"],
                brief.description,
                ("Explore collection" if shop else "Explore services", offerings),
                True,
            )
            if shop:
                add(
                    "collection",
                    "The collection",
                    items=[
                        (
                            "classic",
                            "Everyday gold",
                            "Slender bangles for a subtle, layered look.",
                        ),
                        (
                            "occasion",
                            "Festive color",
                            "Rich enamel and jewel tones for celebrations.",
                        ),
                        (
                            "silver",
                            "Sculpted silver",
                            "Textured details with a bright finish.",
                        ),
                    ],
                )
            else:
                add(
                    "discover",
                    "Get to know us",
                    brief.description,
                    ("Our story", "about"),
                )
        elif pid == "shop":
            add(
                "classic",
                "Everyday gold",
                "A single fine bangle or a matching stack. Choose the balance that feels like you.",
                ("Ask about sizing", "contact"),
                True,
            )
            add(
                "occasion",
                "Festive color",
                "Deep reds and greens set against a warm gold finish.",
                image=True,
            )
        elif pid == "services":
            add(
                "offerings",
                brief.niche,
                brief.description,
                ("Get in touch", "contact"),
                image=True,
            )
        elif pid == "about":
            add(
                "craft", "Our story", brief.description, ("Contact us", "contact"), True
            )
        elif pid == "contact":
            addresses = re.findall(r"[\w.+-]+@[\w.-]+\.\w+", brief.description)
            add(
                "reach",
                "Get in touch",
                (
                    addresses[0]
                    if addresses
                    else "Contact details will be available here soon."
                ),
                ("Read our FAQ", "faq"),
            )
        else:
            add(
                "faq-list",
                "Common questions",
                items=[
                    ("who", "What does " + brief.name + " offer?", brief.description),
                    (
                        "help",
                        "Where can I find contact information?",
                        "See the Contact page for updates.",
                    ),
                ],
            )
    state = dict(
        business_id=bid,
        business_information=brief.information(),
        brand_guidelines=brand,
        brand_approved=True,
        wireframe=wire,
        generation_results=results,
    )
    state.update(validate_generation_outputs(state))
    return state


def build(bid, brief, brand):
    state = template(bid, brief, brand)
    state["generated_website"] = render_website(state)
    state["qa_report"] = inspect_website(state).model_dump(mode="json")
    return state
