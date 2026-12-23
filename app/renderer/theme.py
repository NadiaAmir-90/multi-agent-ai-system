"""Compile the only stylesheet. Model strings never become arbitrary CSS rules."""

from pathlib import Path
import re

from app.schemas.design_schema import DesignSystem

FONTS = ("Georgia", "Arial", "Verdana", "Tahoma", "Garamond", "Helvetica")


def _font(name):
    return '"' + re.sub(r"[^\w -]", "", name) + '"'


def _shadow(raw, fallback):
    # A deliberately small shadow grammar. No URL functions or rule injection.
    pattern = (
        r"(?:-?(?:\d+(?:\.\d+)?px|0)\s+){2,4}(?:#[\da-fA-F]{3,8}|rgba?\([\d., %]+\))"
    )
    return raw if raw == "none" or re.fullmatch(pattern, raw) else fallback


def override_css(overrides):
    rules = []
    for key, values in sorted(overrides.items()):
        if not re.fullmatch(r"[\w-]+", key, re.ASCII) or not values:
            raise ValueError("Invalid element ID.")
        for prop, v in values.items():
            if not (
                (prop == "color" and re.fullmatch("#[0-9a-fA-F]{6}", v))
                or (prop == "font-family" and v in FONTS)
                or (
                    prop == "font-size"
                    and re.fullmatch(r"\d{2}px", v)
                    and 12 <= int(v[:-2]) <= 72
                )
            ):
                raise ValueError("Unsupported element style.")
        body = ";".join(f"{k}:{v}" for k, v in sorted(values.items()))
        rules.append(f"\n#el-{key}{{{body}}}\n")
    return "".join(rules)


def stylesheet(system: DesignSystem, overrides=None):
    p = system.palette
    rules = system.responsive
    steps = system.spacing_scale_px
    tokens = {
        "paper": p.background,
        "ink": p.text,
        "primary": p.primary,
        "on": p.on_primary,
        "accent": p.accent,
        "secondary": p.secondary or p.accent,
        "surface": p.surface or p.background,
        "title": _font(system.heading_font),
        "body": _font(system.body_font),
        "size": f"{system.body_size_px}px",
        "headline": f"{system.heading_size_px}px",
        "subheading": f"{system.subheading_size_px or 40}px",
        "card-title": f"{system.card_title_size_px or 24}px",
        "limit": f"{system.max_width_px}px",
        "radius": f"{min(system.radius_scale_px)}px",
        "small": _shadow(system.small_shadow, "0 2px 8px #00000012"),
        "large": _shadow(system.large_shadow, "0 6px 24px #00000020"),
        "section-gap": f"{rules.section_gap_px if rules else 52}px",
        "gutter": f"{rules.mobile_gutter_px if rules else 20}px",
        "tablet-columns": str(rules.tablet_columns if rules else 2),
    }
    for idx, n in enumerate(steps):
        tokens[f"space-{idx}"] = f"{n}px"
    tokens["gap"] = (
        f"var(--space-{min(range(len(steps)),key=lambda i:abs(steps[i]-18))})"
    )
    for idx, n in enumerate(system.radius_scale_px):
        tokens[f"radius-{idx}"] = f"{n}px"
    specs = {s.component.lower(): s for s in system.component_styles}
    defaults = {
        "button": (p.primary, p.on_primary, 14),
        "card": (p.surface or p.background, p.text, 24),
        "header": (p.background, p.text, 16),
        "footer": (p.text, p.background, 44),
    }
    for role, (bg, fg, pad) in defaults.items():
        style = specs.get(role)
        tokens[role + "-bg"] = style.background if style else bg
        tokens[role + "-fg"] = style.foreground if style else fg
        tokens[role + "-pad"] = f"{style.padding_px if style else pad}px"
        tokens[role + "-radius"] = (
            f"{style.radius_px}px"
            if style
            else ("0" if role in ("header", "footer") else "var(--radius)")
        )
        tokens[role + "-shadow"] = (
            f"var(--{style.shadow})" if style and style.shadow != "none" else "none"
        )
    base = Path(__file__).with_name("site.css").read_text(encoding="utf-8")
    base = base.replace(
        "/*tablet*/1024px", f"{rules.tablet_breakpoint_px if rules else 1024}px"
    )
    base = base.replace("/*mobile*/700px", f"{system.mobile_breakpoint_px}px")
    return (
        ":root{"
        + ";".join(f"--{k}:{v}" for k, v in tokens.items())
        + "}\n"
        + base
        + override_css(overrides or {})
    )
