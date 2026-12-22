from pydantic import Field, model_validator

from app.schemas.generation_common import GenerationModel, Identifier, Text


class ContentCTA(GenerationModel):
    label: Text
    destination_page_id: Identifier | None = None


class ContentItem(GenerationModel):
    """A product, service, FAQ or other repeated component."""

    item_id: Identifier | None = None
    title: Text
    description: Text


class SectionContent(GenerationModel):
    section_id: Identifier
    heading: Text | None = None
    subheading: Text | None = None
    paragraphs: list[Text] = Field(default_factory=list)
    items: list[ContentItem] = Field(default_factory=list)
    ctas: list[ContentCTA] = Field(default_factory=list)
    missing_information: list[Text] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_copy_or_gap(self):
        keys = [item.item_id or str(i) for i, item in enumerate(self.items)]
        if len(set(keys)) != len(keys):
            raise ValueError("Repeated item IDs in a section")
        if not any(
            (
                self.heading,
                self.subheading,
                self.paragraphs,
                self.items,
                self.ctas,
                self.missing_information,
            )
        ):
            raise ValueError("Provide section copy or identify missing information.")
        return self


class PageContent(GenerationModel):
    page_id: Identifier
    meta_title: Text
    meta_description: Text
    sections: list[SectionContent] = Field(min_length=1)


class ContentOutput(GenerationModel):
    pages: list[PageContent] = Field(min_length=1)
    missing_information: list[Text] = Field(default_factory=list)
