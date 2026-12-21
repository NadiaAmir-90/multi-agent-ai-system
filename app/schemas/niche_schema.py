# from pydantic import BaseModel, Field


# class ResearchSource(BaseModel):
#     title: str = Field(description="Title of the research source")
#     publisher: str = Field(description="Website or publisher name")
#     url: str | None = Field(default=None, description="Source URL")
#     publication_year: int | None = None


# class BusinessOverview(BaseModel):
#     business_name: str
#     business_niche: str
#     location: str
#     description: str
#     business_goal: str


# class IndustryInfo(BaseModel):
#     industry: str
#     sub_industry: str
#     characteristics: list[str]
#     market_trends: list[str]


# class BusinessModel(BaseModel):
#     primary_revenue_streams: list[str]
#     secondary_revenue_streams: list[str]
#     cost_structure: list[str]


# class WebsiteRecommendation(BaseModel):
#     website_type: str
#     essential_pages: list[str]
#     recommended_functionalities: list[str]


# class NicheAnalysis(BaseModel):
#     business_overview: BusinessOverview
#     industry_info: IndustryInfo
#     business_model: BusinessModel

#     products_and_services: list[str]
#     market_positioning: list[str]
#     usp_opportunities: list[str]

#     website_recommendation: WebsiteRecommendation

#     business_opportunities: list[str]
#     industry_challenges: list[str]

#     research_sources: list[ResearchSource]
#     assumptions_and_missing_information: list[str]

#     next_steps_for_agents: dict[str, list[str]]



from pydantic import BaseModel, Field


class NicheAnalysis(BaseModel):
    business_name: str
    business_niche: str
    location: str
    business_summary: str

    products_and_services: list[str] = Field(max_length=8)
    business_model: str
    target_market: str

    market_positioning: str
    usp_opportunities: list[str] = Field(max_length=3)

    website_type: str
    essential_pages: list[str] = Field(max_length=8)
    required_features: list[str] = Field(max_length=5)

    business_opportunities: list[str] = Field(max_length=3)
    industry_challenges: list[str] = Field(max_length=3)

    assumptions: list[str] = Field(max_length=3)
