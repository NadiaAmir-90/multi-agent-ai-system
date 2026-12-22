from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.schemas.generation_common import GenerationModel, Identifier, Text

HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
Pixels = Annotated[int, Field(ge=0)]


class Palette(GenerationModel):
    background: HexColor
    text: HexColor
    primary: HexColor
    on_primary: HexColor
    accent: HexColor


class ComponentStyle(GenerationModel):
    component: Text
    background: HexColor
    foreground: HexColor
    padding_px: Pixels
    radius_px: Pixels
    shadow: Literal["none", "small", "large"]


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
