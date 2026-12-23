from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from app.schemas.generation_common import GenerationModel, Identifier, Text

HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
Pixels = Annotated[int, Field(ge=0)]


class Palette(GenerationModel):
    background: HexColor
    text: HexColor
    primary: HexColor
    on_primary: HexColor
    accent: HexColor
    secondary: HexColor | None = None
    surface: HexColor | None = None


class ComponentStyle(GenerationModel):
    component: Text
    background: HexColor
    foreground: HexColor
    padding_px: Pixels
    radius_px: Pixels
    shadow: Literal["none", "small", "large"]


class ResponsiveRules(GenerationModel):
    tablet_breakpoint_px: int = Field(ge=720, le=1600)
    mobile_gutter_px: int = Field(ge=12, le=32)
    tablet_columns: int = Field(ge=1, le=3)
    section_gap_px: int = Field(ge=24, le=120)


class DesignSystem(GenerationModel):
    palette: Palette
    heading_font: Text
    body_font: Text
    body_size_px: int = Field(gt=0)
    heading_size_px: int = Field(gt=0)
    spacing_scale_px: list[Pixels] = Field(min_length=1)
    radius_scale_px: list[Pixels] = Field(min_length=1)
    small_shadow: Text
    large_shadow: Text
    max_width_px: int = Field(gt=0)
    mobile_breakpoint_px: int = Field(gt=0)
    component_styles: list[ComponentStyle] = Field(min_length=1)

    # Existing saved documents lack these fields. Fresh plans require all of them.
    subheading_size_px: int | None = None
    card_title_size_px: int | None = None
    responsive: ResponsiveRules | None = None


class SitePalette(Palette):
    secondary: HexColor
    surface: HexColor


class GlobalDesignSystem(DesignSystem):
    palette: SitePalette
    body_size_px: int = Field(ge=16, le=20)
    heading_size_px: int = Field(ge=36, le=80)
    subheading_size_px: int = Field(ge=24, le=48)
    card_title_size_px: int = Field(ge=18, le=32)
    max_width_px: int = Field(ge=960, le=1600)
    mobile_breakpoint_px: int = Field(ge=480, le=850)
    responsive: ResponsiveRules

    @model_validator(mode="after")
    def coherent(self):
        roles = [c.component.lower() for c in self.component_styles]
        if len(set(roles)) != len(roles) or not {
            "header",
            "footer",
            "button",
            "card",
        } <= set(roles):
            raise ValueError(
                "A single specification for each shared component is required."
            )
        if self.responsive.tablet_breakpoint_px <= self.mobile_breakpoint_px:
            raise ValueError("Tablet breakpoint must exceed mobile.")
        if (
            not self.body_size_px
            <= self.card_title_size_px
            < self.subheading_size_px
            < self.heading_size_px
        ):
            raise ValueError("Invalid type hierarchy.")
        for scale in (self.spacing_scale_px, self.radius_scale_px):
            if sorted(set(scale)) != scale or max(scale) > 160:
                raise ValueError("Scales must be increasing and bounded.")
        if any(c.padding_px > 96 or c.radius_px > 128 for c in self.component_styles):
            raise ValueError("Unusable component dimensions.")
        return self


class ImagePlacement(GenerationModel):
    asset_id: Identifier
    placement: Text


class SectionDesign(GenerationModel):
    section_id: Identifier
    layout_type: Text
    component_order: list[Text] = Field(min_length=1)
    desktop_columns: int = Field(ge=1, le=12)
    mobile_columns: int = Field(ge=1, le=12)
    responsive_behavior: Text
    image_placements: list[ImagePlacement] = Field(default_factory=list)


class PageDesign(GenerationModel):
    page_id: Identifier
    sections: list[SectionDesign] = Field(min_length=1)


class DesignOutput(GenerationModel):
    design_system: DesignSystem
    pages: list[PageDesign] = Field(min_length=1)
