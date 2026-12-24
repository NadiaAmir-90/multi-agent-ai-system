
# from pydantic import BaseModel, Field


# class WebsiteOverview(BaseModel):
#     website_type: str
#     website_goal: str
#     target_audience_summary: str
#     design_direction: str


# class WebsitePage(BaseModel):
#     page_id: str = Field(description="Unique page identifier.")
#     page_name: str
#     url_slug: str
#     purpose: str
#     priority: str
#     parent_page: str | None = None


# class NavigationItem(BaseModel):
#     label: str
#     page_id: str
#     order: int


# class SEORequirements(BaseModel):
#     primary_keyword: str | None = None
#     secondary_keywords: list[str] = Field(default_factory=list)
#     search_intent: str | None = None
#     meta_title_requirement: str | None = None
#     meta_description_requirement: str | None = None


# class WireframeSection(BaseModel):
#     section_id: str
#     section_name: str
#     purpose: str
#     layout_description: str

#     components: list[str] = Field(default_factory=list)
#     content_requirements: list[str] = Field(default_factory=list)
#     image_requirements: list[str] = Field(default_factory=list)
#     cta_requirements: list[str] = Field(default_factory=list)

#     seo_requirements: SEORequirements = Field(
#         default_factory=SEORequirements
#     )


# class PageWireframe(BaseModel):
#     page_id: str
#     page_name: str
#     sections: list[WireframeSection] = Field(default_factory=list)


# class WireframeOutput(BaseModel):
#     website_overview: WebsiteOverview

#     sitemap: list[WebsitePage] = Field(default_factory=list)

#     navigation: list[NavigationItem] = Field(default_factory=list)

#     page_wireframes: list[PageWireframe] = Field(default_factory=list)

#     functional_requirements: list[str] = Field(default_factory=list)

#     assumptions: list[str] = Field(default_factory=list)

#     missing_information: list[str] = Field(default_factory=list)





from pydantic import BaseModel, Field, model_validator


# =====================================================
# WEBSITE OVERVIEW
# =====================================================

class WebsiteOverview(BaseModel):
    website_type: str
    website_goal: str
    target_audience_summary: str
    design_direction: str


# =====================================================
# SITEMAP
# =====================================================

class SitemapPage(BaseModel):
    page_id: str
    page_name: str
    url_slug: str
    purpose: str
    priority: str
    parent_page: str | None = None


# =====================================================
# NAVIGATION
# =====================================================

class NavigationItem(BaseModel):
    label: str
    page_id: str
    order: int


# =====================================================
# CONTENT REQUIREMENTS
# =====================================================

class ContentRequirements(BaseModel):
    content_type: str

    objective: str

    key_points: list[str] = Field(
        default_factory=list,
        max_length=8,
    )

    required_elements: list[str] = Field(
        default_factory=list,
        max_length=8,
    )

    approximate_word_count: int | None = None


# =====================================================
# DESIGN / LAYOUT REQUIREMENTS
# =====================================================

class DesignRequirements(BaseModel):
    layout_type: str

    composition: str

    visual_hierarchy: list[str] = Field(
        default_factory=list,
        max_length=5,
    )

    component_arrangement: str

    responsive_behavior: str


# =====================================================
# IMAGE REQUIREMENTS
# =====================================================

class ImageRequirement(BaseModel):
    asset_id: str

    purpose: str

    subject_description: str

    search_keywords: list[str] = Field(
        min_length=1,
        max_length=8,
    )

    visual_style: str

    preferred_aspect_ratio: str

    placement: str

    alt_text_guidance: str


# =====================================================
# CTA REQUIREMENTS
# =====================================================

class CTARequirement(BaseModel):
    label: str

    purpose: str

    destination_page_id: str | None = None


# =====================================================
# PAGE SEO REQUIREMENTS
# =====================================================

class PageSEORequirements(BaseModel):
    primary_keyword: str

    secondary_keywords: list[str] = Field(
        default_factory=list,
        max_length=5,
    )

    search_intent: str

    meta_title_requirement: str

    meta_description_requirement: str


# =====================================================
# WIREFRAME SECTION
# =====================================================

class WireframeSection(BaseModel):
    section_id: str

    section_name: str

    purpose: str

    components: list[str] = Field(
        min_length=1,
        max_length=10,
    )

    content_requirements: ContentRequirements

    design_requirements: DesignRequirements

    image_requirements: list[ImageRequirement] = Field(
        default_factory=list,
        max_length=8,
    )

    cta_requirements: list[CTARequirement] = Field(
        default_factory=list,
        max_length=5,
    )


# =====================================================
# PAGE WIREFRAME
# =====================================================

class PageWireframe(BaseModel):
    page_id: str

    page_name: str

    page_purpose: str

    seo_requirements: PageSEORequirements | None = None

    sections: list[WireframeSection] = Field(
        min_length=1,
        max_length=20,
    )


# =====================================================
# GLOBAL WEBSITE ELEMENTS
# =====================================================

class GlobalWebsiteElements(BaseModel):
    header_requirements: list[str] = Field(
        default_factory=list,
        max_length=8,
    )

    footer_requirements: list[str] = Field(
        default_factory=list,
        max_length=8,
    )

    shared_components: list[str] = Field(
        default_factory=list,
        max_length=15,
    )


# =====================================================
# FUNCTIONAL REQUIREMENTS
# =====================================================

class FunctionalRequirement(BaseModel):
    feature_id: str

    feature_name: str

    description: str

    page_ids: list[str] = Field(
        default_factory=list,
        max_length=10,
    )

    interaction_description: str

    priority: str


# =====================================================
# FINAL WIREFRAME OUTPUT
# =====================================================

class WireframeOutput(BaseModel):

    website_overview: WebsiteOverview

    sitemap: list[SitemapPage] = Field(
        min_length=1,
        max_length=20,
    )

    navigation: list[NavigationItem] = Field(
        default_factory=list,
        max_length=20,
    )

    global_elements: GlobalWebsiteElements

    page_wireframes: list[PageWireframe] = Field(
        min_length=1,
        max_length=20,
    )

    functional_requirements: list[FunctionalRequirement] = Field(
        default_factory=list,
        max_length=30,
    )

    assumptions: list[str] = Field(
        default_factory=list,
        max_length=10,
    )

    missing_information: list[str] = Field(
        default_factory=list,
        max_length=15,
    )

    # -------------------------------------------------
    # STRUCTURAL VALIDATION
    # -------------------------------------------------

    @model_validator(mode="after")
    def validate_wireframe_structure(self):

        sitemap_ids = [
            page.page_id
            for page in self.sitemap
        ]

        wireframe_ids = [
            page.page_id
            for page in self.page_wireframes
        ]

        # Unique sitemap pages
        if len(sitemap_ids) != len(set(sitemap_ids)):
            raise ValueError(
                "Duplicate page IDs found in sitemap."
            )

        # Every sitemap page must have a wireframe
        missing_pages = set(sitemap_ids) - set(wireframe_ids)

        if missing_pages:
            raise ValueError(
                "Missing page wireframes: "
                + ", ".join(sorted(missing_pages))
            )

        # No wireframes for undefined pages
        extra_pages = set(wireframe_ids) - set(sitemap_ids)

        if extra_pages:
            raise ValueError(
                "Undefined pages in page_wireframes: "
                + ", ".join(sorted(extra_pages))
            )

        # Exactly one wireframe per sitemap page
        if len(wireframe_ids) != len(set(wireframe_ids)):
            raise ValueError(
                "Duplicate page wireframes found."
            )

        # Parent references must be valid
        for page in self.sitemap:
            if (
                page.parent_page is not None
                and page.parent_page not in sitemap_ids
            ):
                raise ValueError(
                    f"Invalid parent page for {page.page_id}."
                )

        # Navigation must reference valid pages
        for item in self.navigation:
            if item.page_id not in sitemap_ids:
                raise ValueError(
                    f"Navigation references unknown page: "
                    f"{item.page_id}"
                )

        section_ids = []
        asset_ids = []

        # Validate sections and assets
        for page in self.page_wireframes:

            if not page.sections:
                raise ValueError(
                    f"Page {page.page_id} has no sections."
                )

            for section in page.sections:

                section_ids.append(section.section_id)

                for asset in section.image_requirements:
                    asset_ids.append(asset.asset_id)

        if len(section_ids) != len(set(section_ids)):
            raise ValueError(
                "Section IDs must be globally unique."
            )

        if len(asset_ids) != len(set(asset_ids)):
            raise ValueError(
                "Image asset IDs must be globally unique."
            )

        for page in self.page_wireframes:
            for section in page.sections:
                for cta in section.cta_requirements:
                    if cta.destination_page_id is not None and cta.destination_page_id not in sitemap_ids:
                        raise ValueError(f"Unknown CTA target for {section.section_id}.")
        # Functional requirement references
        for feature in self.functional_requirements:
            for page_id in feature.page_ids:

                if page_id not in sitemap_ids:
                    raise ValueError(
                        f"Feature '{feature.feature_name}' "
                        f"references unknown page '{page_id}'."
                    )

        return self
