
from pydantic import BaseModel, Field


class WebsiteOverview(BaseModel):
    website_type: str
    website_goal: str
    target_audience_summary: str
    design_direction: str


class WebsitePage(BaseModel):
    page_id: str = Field(description="Unique page identifier.")
    page_name: str
    url_slug: str
    purpose: str
    priority: str
    parent_page: str | None = None


class NavigationItem(BaseModel):
    label: str
    page_id: str
    order: int


class SEORequirements(BaseModel):
    primary_keyword: str | None = None
    secondary_keywords: list[str] = Field(default_factory=list)
    search_intent: str | None = None
    meta_title_requirement: str | None = None
    meta_description_requirement: str | None = None


class WireframeSection(BaseModel):
    section_id: str
    section_name: str
    purpose: str
    layout_description: str

    components: list[str] = Field(default_factory=list)
    content_requirements: list[str] = Field(default_factory=list)
    image_requirements: list[str] = Field(default_factory=list)
    cta_requirements: list[str] = Field(default_factory=list)

    seo_requirements: SEORequirements = Field(
        default_factory=SEORequirements
    )


class PageWireframe(BaseModel):
    page_id: str
    page_name: str
    sections: list[WireframeSection] = Field(default_factory=list)


class WireframeOutput(BaseModel):
    website_overview: WebsiteOverview

    sitemap: list[WebsitePage] = Field(default_factory=list)

    navigation: list[NavigationItem] = Field(default_factory=list)

    page_wireframes: list[PageWireframe] = Field(default_factory=list)

    functional_requirements: list[str] = Field(default_factory=list)

    assumptions: list[str] = Field(default_factory=list)

    missing_information: list[str] = Field(default_factory=list)
