from typing import Any, TypedDict


class WebsiteBuilderState(TypedDict, total=False):
    # User input
    business_information: str

    # Analysis results
    niche_analysis: Any
    audience_analysis: Any
    competitor_analysis: Any
    seo_analysis: Any

    # Human approval
    analysis_approved: bool
    analysis_feedback: str | None

    # Execution results
    brand_guidelines: Any
    wireframe: Any