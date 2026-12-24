"""Workers return typed proposals. Only the writer receives a mutable candidate."""

import json
import re
from typing import Literal
from pydantic import Field
from app.agents.execution_agents.generation import bind_model
from app.agents.execution_agents.global_design import _brand_plan, _foreground
from app.renderer.theme import FONTS
from app.schemas.design_schema import GlobalDesignSystem
from app.schemas.edit_schema import Strict, Rejected, Clarify
from app.system_prompts.edit_prompt import EDIT_MANAGER_PROMPT, EDIT_SPECIALIST_PROMPT
from app.utils.usage import agent_scope
from app.web.styles import parse_style


class Intent(Strict):
    intent: Literal[
        "question", "clarification", "unchanged", "rewrite", "theme", "seo", "image"
    ]


class Wording(Strict):
    text: str | None = Field(default=None, max_length=2000)
    clarification: str | None = None


class Metadata(Strict):
    meta_title: str | None = Field(default=None, max_length=150)
    meta_description: str | None = Field(default=None, max_length=400)
    clarification: str | None = None


class Layout(Strict):
    layout: Literal["stack", "image-left", "image-right", "centered", "columns"]


class Photo(Strict):
    asset_id: str
    keywords: list[str] = Field(min_length=1, max_length=16)
    explicit_subject: bool


async def request(site, role, schema, inputs, page=None):
    from app.database.memory import evidence

    with agent_scope("edit_" + role, page):
        try:
            prompt = (
                EDIT_MANAGER_PROMPT if role == "manager" else EDIT_SPECIALIST_PROMPT
            )
            data = dict(
                message=site.request.message,
                task=role,
                evidence=evidence(site, role, page),
                **inputs,
            )
            raw = await bind_model(schema).ainvoke(
                [("system", prompt), ("human", json.dumps(data, ensure_ascii=False))]
            )
            return schema.model_validate(raw)
        except Exception as exc:
            raise Rejected(
                f"The {role} specialist could not return a valid proposal. Please retry."
            ) from exc


COLORS = {
    "dark green": "#195342",
    "forest green": "#195342",
    "dark blue": "#153b73",
    "green": "#15803d",
    "red": "#b42318",
    "blue": "#1d4ed8",
    "black": "#000000",
    "white": "#ffffff",
    "gold": "#b68b33",
    "purple": "#67358f",
    "orange": "#c45000",
    "pink": "#b8326e",
    "teal": "#075c61",
    "navy": "#142e52",
    "gray": "#555555",
}
STYLE = re.compile(
    r"(?<![\w#])(?:#[a-f0-9]{6}|\d+px|"
    + "|".join([*COLORS, *FONTS, "smaller", "larger", "bigger", "reset"])
    + r")\b",
    re.I,
)


def styling(site, change):
    text = change.value.lower()
    if any(t in text for t in (";", "{", "}", "url(", "<", ">", "javascript:")):
        raise Clarify("Use a font, size, hex color or reset.")
    values = STYLE.findall(text)
    if not values:
        raise Clarify("Choose a supported font, a size from 12px to 72px, or a color.")
    current = (site.job.get("_styles") or {}).get(change.target, {})
    rule = {}
    for value in values:
        if value in ("smaller", "larger", "bigger"):
            system = site.results["design"]["design_system"]
            row = site.registry[change.target]
            base = system["body_size_px"]
            if row["role"] in ("heading", "page-heading"):
                base = (
                    system["heading_size_px"]
                    if row["page"] == site.home
                    else system.get("subheading_size_px") or 40
                )
            size = int(current["font-size"][:-2]) if "font-size" in current else base
            value = (
                str(max(12, min(72, size + (-4 if value == "smaller" else 4)))) + "px"
            )
        try:
            part = parse_style(COLORS.get(value, value))
        except ValueError as exc:
            raise Clarify(str(exc)) from exc
        if rule.keys() & part.keys() or ("reset" in values and len(values) > 1):
            raise Clarify("Please choose one value for each style property.")
        rule.update(part)
    return rule


def safe_text(text):
    if not text or not text.strip() or re.search(r"<[^>]*>|javascript:", text, re.I):
        raise Rejected("The proposed wording must be plain text.")
    return text.strip()


def check_theme(theme, styles, registry):
    p = theme.palette
    parts = {x.component.lower(): x for x in theme.component_styles}
    pairs = [(p.background, p.text), (p.surface, p.text), (p.primary, p.on_primary)]
    pairs.extend((c.background, c.foreground) for c in parts.values())
    if any(_foreground(bg, fg) != fg for bg, fg in pairs):
        raise Clarify(
            "Those theme colors would make text hard to read. Choose a different palette."
        )
    for key, rule in styles.items():
        color = rule.get("color")
        if not color:
            continue
        target = registry.get(key, {})
        role = target.get("role", "")
        component = target.get("section") if target.get("page") == "site" else None
        if role.startswith("cta-"):
            component = "button"
        if role.startswith("item-"):
            component = "card"
        background = parts[component].background if component in parts else p.background
        if _foreground(background, color) != color:
            raise Clarify(
                f"The new theme conflicts with the color on {key}. Reset or change that color first."
            )


async def design(site, change):
    if site.job["mode"] == "live":
        theme = await request(
            site,
            "design",
            GlobalDesignSystem,
            dict(
                current_design=site.results["design"]["design_system"],
                requirements="One shared design with header, footer, button and card. Ensure readable foregrounds and preserve responsive scales.",
            ),
        )
    else:
        if not re.search("dark|luxur|premium|light|bright", change.value, re.I):
            raise Clarify("In demo mode choose a dark, luxurious or light theme.")
        theme = _brand_plan(site.doc["brand_guidelines"])
        if not re.search(r"light|bright", change.value, re.I):
            theme.palette = type(theme.palette)(
                background="#121D1C",
                surface="#192826",
                text="#FFF7E6",
                primary="#EBCB89",
                on_primary="#172320",
                accent="#D3AC70",
                secondary="#223B36",
            )
            theme.heading_font = "Garamond"
        p = theme.palette
        for component in theme.component_styles:
            if component.component == "button":
                component.background, component.foreground = p.primary, p.on_primary
            else:
                component.background, component.foreground = p.surface, p.text
    theme = GlobalDesignSystem.model_validate(theme.model_dump())
    check_theme(theme, site.job.get("_styles") or {}, site.registry)
    return theme


async def propose(site, change):
    if change.kind in ("add_page", "add_section"):
        from app.agents.edit_agents.edit_structure import generate_addition

        return await generate_addition(site, change)
    live = site.job["mode"] == "live"
    name = site.doc["brand_guidelines"]["brand_name"]
    if change.kind == "image":
        asset = site.asset(change.target)
        if asset.get("source", "placeholder") != "placeholder":
            raise Clarify(
                "This image has a fixed source. Select a replaceable stock photo."
            )
        subject = change.value.strip(" .")
        if re.fullmatch(
            r"(?:a |an )?(?:different|another|new)(?: one| image| photo)?",
            subject,
            re.I,
        ):
            subject = ""
        return Photo(
            asset_id=asset["asset_id"],
            keywords=[subject] if subject else asset["search_keywords"],
            explicit_subject=bool(subject),
        )
    if change.kind == "style":
        return styling(site, change)
    if change.kind == "theme":
        return await design(site, change)
    if change.kind == "layout":
        return Layout(layout=change.value)
    if change.kind == "rewrite":
        parent, field = site.field(change.target)
        old = parent[field]
        if live:
            result = await request(
                site,
                "content",
                Wording,
                dict(
                    current_text=old,
                    role=site.registry[change.target]["role"],
                    brand_voice=site.doc["brand_guidelines"].get("brand_voice"),
                ),
                change.page,
            )
        else:
            if re.search(r"short|concise", change.value, re.I):
                text = " ".join(old.split()[: max(1, len(old.split()) // 2)])
            elif (
                change.page == site.home
                and site.registry[change.target]["role"] == "heading"
            ):
                text = (
                    f"Discover {name}"
                    if "discover" not in old.lower()
                    else f"Welcome to {name}"
                )
            else:
                text = f"Discover {old[0].lower()+old[1:]}"
            result = Wording(text=text)
        if result.clarification:
            raise Clarify(
                "Please provide the missing facts or the exact replacement wording."
            )
        return Wording(text=safe_text(result.text))
    if change.kind == "seo":
        page = site.page(change.page)
        if live and not change.value:
            result = await request(
                site,
                "seo",
                Metadata,
                dict(fields=change.fields, current={k: page[k] for k in change.fields}),
                change.page,
            )
        else:
            intro = next(
                (p for s in page["sections"] for p in s.get("paragraphs", [])), name
            )
            label = site.pages[change.page]
            result = Metadata(
                meta_title=f"{name} — {label} | {site.job['brief']['niche']}"[:150],
                meta_description=f"Explore {label.lower()} at {name}. {intro}"[:260],
            )
            if change.value:
                result = Metadata(**{change.fields[0]: change.value})
        if result.clarification:
            raise Clarify("What details should the page metadata include?")
        return Metadata(**{k: safe_text(getattr(result, k)) for k in change.fields})
    return None
