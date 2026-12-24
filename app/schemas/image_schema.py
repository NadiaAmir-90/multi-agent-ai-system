from typing import Literal
from urllib.parse import quote

from pydantic import Field, HttpUrl, model_validator

from app.schemas.generation_common import GenerationModel, Identifier, Text


class ImageAsset(GenerationModel):
    page_id: Identifier
    section_id: Identifier
    asset_id: Identifier
    description: Text = Field(description="Intended image subject for sourcing.")
    search_keywords: list[Text] = Field(min_length=1)
    alt_text: Text = Field(description="Describe the intended replacement image.")
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    source: Literal["placeholder", "uploaded", "external"] = "placeholder"
    source_url: HttpUrl | None = None

    @model_validator(mode="after")
    def validate_source(self):
        if self.source == "placeholder":
            if self.source_url is not None:
                raise ValueError("Placeholder URLs are generated locally.")
        elif self.source_url is None or self.source_url.host in {
            "picsum.photos",
            "www.picsum.photos",
        }:
            raise ValueError("Real assets require a non-placeholder URL.")
        return self

    @property
    def resolved_url(self) -> str:
        if self.source_url is not None:
            return str(self.source_url)
        seed = quote("asset-" + self.asset_id, safe="")
        return f"https://picsum.photos/seed/{seed}/{self.width}/{self.height}"

    @property
    def preview_src(self) -> str:
        """Use an offline subject label instead of an unrelated stock photo."""
        if self.source != "placeholder":
            return self.resolved_url
        from html import escape

        subject = escape(" ".join(self.search_keywords[0].split())[:34])
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 360">'
            '<rect width="600" height="360" fill="#f4f1ed"/>'
            '<text x="300" y="185" text-anchor="middle" font-size="23" '
            f'fill="#50473c">{subject}</text></svg>'
        )
        return "data:image/svg+xml," + quote(svg, safe="")

    @property
    def rendered_alt(self) -> str:
        if self.source == "placeholder":
            return "Placeholder image"
        return self.alt_text


class ImageOutput(GenerationModel):
    assets: list[ImageAsset]
