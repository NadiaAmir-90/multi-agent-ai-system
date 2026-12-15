from pydantic import BaseModel, Field


class ResearchSource(BaseModel):
    title: str = Field(description="Title of the research source")
    publisher: str = Field(description="Website or publisher name")
    url: str | None = Field(default=None, description="Source URL")
    publication_year: int | None = None


class BusinessOverview(BaseModel):
    business_name: str
    business_niche: str
    location: str
    description: str
    business_goal: str


class IndustryInfo(BaseModel):
    industry: str
    sub_industry: str
    characteristics: list[str]
    market_trends: list[str]


class BusinessModel(BaseModel):
    primary_revenue_streams: list[str]
    secondary_revenue_streams: list[str]
    cost_structure: list[str]


class WebsiteRecommendation(BaseModel):
    website_type: str
    essential_pages: list[str]
    recommended_functionalities: list[str]


class NicheAnalysis(BaseModel):
    business_overview: BusinessOverview
    industry_info: IndustryInfo
    business_model: BusinessModel

    products_and_services: list[str]
    market_positioning: list[str]
    usp_opportunities: list[str]

    website_recommendation: WebsiteRecommendation

    business_opportunities: list[str]
    industry_challenges: list[str]

    research_sources: list[ResearchSource]
    assumptions_and_missing_information: list[str]

    next_steps_for_agents: dict[str, list[str]]