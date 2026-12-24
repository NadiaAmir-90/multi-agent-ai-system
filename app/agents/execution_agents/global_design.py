"""Create one validated site design before the parallel page workers start."""

import hashlib
import json
import logging
import re

from pydantic import ValidationError

from app.agents.execution_agents.generation import bind_model
from app.schemas.design_schema import GlobalDesignSystem
from app.system_prompts.global_design_prompt import GLOBAL_DESIGN_PROMPT
from app.utils.usage import metered
from app.graphs.generation_graphs.context_builder import build_design_context, to_dict
from app.graphs.state import WebsiteBuilderState

log = logging.getLogger(__name__)

# Field constraints are also enforced locally, including cross-field validators
# that a provider cannot infer from a JSON schema alone.
_RULES = """
Return one GlobalDesignSystem directly. No surrounding design_system or pages.
Supply all seven palette values as #RRGGBB: background, text, primary,
on_primary, accent, secondary, surface. Use the approved typography.
Use integers in pixels, e.g. body_size_px 16, card_title_size_px 22,
subheading_size_px 32, heading_size_px 56, max_width_px 1200,
mobile_breakpoint_px 700. In responsive use tablet_breakpoint_px 1024,
mobile_gutter_px 20, tablet_columns 2 and section_gap_px 56.
Use strictly increasing spacing_scale_px and radius_scale_px without repeats
or values above 160. For small_shadow and large_shadow use 'none' or a CSS
shadow string. component_styles is a list of four objects, one each for
header, footer, button and card. Each has component, background, foreground,
padding_px, radius_px and shadow. Component shadow is none, small or large.
"""

# Only these local messages may be logged for cross-field validation.
_COHERENCE = {
    "A single specification for each shared component is required.": "component_styles (missing or duplicate role)",
    "Tablet breakpoint must exceed mobile.": "responsive.tablet_breakpoint_px (must exceed mobile_breakpoint_px)",
    "Invalid type hierarchy.": "font sizes (body <= card title < subheading < heading)",
    "Scales must be increasing and bounded.": "spacing_scale_px or radius_scale_px (must increase, maximum 160)",
    "Unusable component dimensions.": "component_styles (padding or radius too large)",
}


def _issues(exc: ValidationError) -> str:
    """Report schema paths and error codes without input values or provider bodies."""
    details = []
    for error in exc.errors(include_input=False, include_url=False)[:6]:
        code = error["type"]
        # Extra properties can have arbitrary names supplied by a model.
        path = error["loc"][:-1] if code == "extra_forbidden" else error["loc"]
        field = ".".join(str(part) for part in path) or "root"
        if code == "value_error" and not path:
            reason = str(error.get("ctx", {}).get("error", ""))
            field = _COHERENCE.get(reason, field)
        details.append(f"{field} [{code}]")
    return ", ".join(details)


def _luminance(color):
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    ]
    return sum(c * weight for c, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


def _foreground(background, preferred):
    luminance = _luminance(background)
    low, high = sorted((luminance, _luminance(preferred)))
    if (high + 0.05) / (low + 0.05) >= 4.5:
        return preferred
    return "#000000" if luminance > 0.179 else "#FFFFFF"


def _brand_plan(brand) -> GlobalDesignSystem:
    """Use approved colors and fonts plus fixed layout values if the model plan fails."""
    colors = []
    for row in brand.get("color_palette") or []:
        if not isinstance(row, dict):
            continue
        value = str(row.get("hex_code", "")).strip().upper()
        if re.fullmatch(r"#[0-9A-F]{3}", value):
            value = "#" + "".join(x * 2 for x in value[1:])
        if re.fullmatch(r"#[0-9A-F]{6}", value):
            colors.append(
                (f"{row.get('name', '')} {row.get('purpose', '')}".lower(), value)
            )

    def pick(roles, default):
        return next((v for label, v in colors if re.search(roles, label)), default)

    first = colors[0][1] if colors else "#1C3948"
    primary = pick(r"\b(primary|main brand)\b", first)
    paper = pick(r"\b(background|canvas|paper|ivory|cream|white)\b", "#FFFFFF")
    accent = pick(
        r"\b(accent|highlight)\b",
        next((v for _, v in colors if v not in (primary, paper)), primary),
    )
    ink = _foreground(paper, pick(r"\b(text|ink|foreground)\b", "#202429"))
    on_primary = _foreground(primary, "#FFFFFF")
    typography = brand.get("typography") or {}

    def font(role, default):
        return str(typography.get(role) or "").strip() or default

    return GlobalDesignSystem.model_validate(
        dict(
            palette=dict(
                background=paper,
                text=ink,
                primary=primary,
                on_primary=on_primary,
                secondary=pick(r"\bsecondary\b", accent),
                accent=accent,
                surface=paper,
            ),
            heading_font=font("heading_font", "Georgia"),
            body_font=font("body_font", "Arial"),
            body_size_px=16,
            card_title_size_px=22,
            subheading_size_px=32,
            heading_size_px=56,
            spacing_scale_px=[4, 8, 12, 16, 24, 32, 48, 64],
            radius_scale_px=[6, 12, 20],
            small_shadow="0 2px 8px #00000012",
            large_shadow="0 8px 24px #00000020",
            max_width_px=1200,
            mobile_breakpoint_px=700,
            responsive=dict(
                tablet_breakpoint_px=1024,
                mobile_gutter_px=20,
                tablet_columns=2,
                section_gap_px=56,
            ),
            component_styles=[
                dict(
                    component=role,
                    background=bg,
                    foreground=fg,
                    padding_px=pad,
                    radius_px=radius,
                    shadow=shadow,
                )
                for role, bg, fg, pad, radius, shadow in (
                    ("header", paper, ink, 16, 0, "none"),
                    ("footer", primary, on_primary, 36, 0, "none"),
                    ("button", primary, on_primary, 14, 6, "none"),
                    ("card", paper, ink, 24, 12, "small"),
                )
            ],
        )
    )


async def plan_system(context):
    model = bind_model(GlobalDesignSystem)
    raw = await model.ainvoke(
        [
            ("system", GLOBAL_DESIGN_PROMPT + "\n" + _RULES),
            ("human", json.dumps(context, ensure_ascii=False, allow_nan=False)),
        ]
    )
    return GlobalDesignSystem.model_validate(raw)


@metered("global_design")
async def global_design(state: WebsiteBuilderState):
    if not state.get("business_id"):
        raise ValueError("Generation requires a business_id.")
    try:
        context = build_design_context(state)
    except ValidationError as exc:
        log.error(
            "Global design input failed validation (%s): %s", exc.title, _issues(exc)
        )
        raise
    context.pop("competitor_analysis", None)
    context.pop("audience_analysis", None)
    from app.database.memory import FIELDS, summaries

    reports = summaries({name: state.get(name + "_analysis") for name in FIELDS})
    key = hashlib.sha256(
        json.dumps(
            [state["business_id"], context, to_dict(state["wireframe"]), reports],
            sort_keys=True,
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    use_saved = key == state.get("design_plan_key") and bool(
        state.get("global_design_system")
    )
    source = "checkpoint" if use_saved else "model"
    try:
        if use_saved:
            plan = GlobalDesignSystem.model_validate(state["global_design_system"])
        else:
            # The structured client can raise inside ainvoke, before it returns.
            plan = await plan_system(context)
    except ValidationError as exc:
        if exc.title != GlobalDesignSystem.__name__:
            log.error(
                "Global design %s failed validation (%s): %s",
                source,
                exc.title,
                _issues(exc),
            )
            raise
        log.warning(
            "GlobalDesignSystem %s validation failed: %s. Using a validated layout based on the approved brand.",
            source,
            _issues(exc),
        )
        plan = _brand_plan(context["brand_guidelines"])
        source = "approved brand fallback"
    log.info("Global design ready (%s), %d pages", source, len(context["pages"]))
    return {
        "global_design_system": plan.model_dump(mode="json"),
        "design_plan_key": key,
        "generation_validated": False,
    }