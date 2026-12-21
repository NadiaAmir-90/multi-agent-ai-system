
# from pydantic import BaseModel, Field


# class CompetitorOverview(BaseModel):
#     competitor_name: str
#     website_url: str | None = None
#     location: str | None = None
#     competitor_type: str = Field(
#         description="Direct or indirect competitor"
#     )
#     business_description: str
#     products_and_services: list[str] = Field(
#         default_factory=list
#     )
#     target_customers: list[str] = Field(
#         default_factory=list
#     )
#     market_positioning: str | None = None
#     unique_selling_points: list[str] = Field(
#         default_factory=list
#     )


# class CompetitorStrengths(BaseModel):
#     strengths: list[str] = Field(
#         default_factory=list,
#         description="Evidence-supported competitor strengths"
#     )


# class CompetitorWeaknesses(BaseModel):
#     weaknesses: list[str] = Field(
#         default_factory=list,
#         description="Observed weaknesses with supporting evidence"
#     )


# class CompetitorWebsiteAnalysis(BaseModel):
#     website_structure: str | None = None
#     navigation: str | None = None
#     design_and_user_experience: str | None = None
#     product_service_presentation: str | None = None
#     calls_to_action: list[str] = Field(
#         default_factory=list
#     )
#     website_features: list[str] = Field(
#         default_factory=list
#     )
#     mobile_experience: str | None = None
#     trust_signals: list[str] = Field(
#         default_factory=list
#     )


# class CompetitorAnalysis(BaseModel):
#     competitor: CompetitorOverview
#     strengths: CompetitorStrengths
#     weaknesses: CompetitorWeaknesses
#     website_analysis: CompetitorWebsiteAnalysis
#     research_sources: list[str] = Field(
#         default_factory=list,
#         description="URLs supporting the competitor findings"
#     )


# class MarketGapAnalysis(BaseModel):
#     opportunity: str
#     explanation: str
#     potential_business_advantage: str


# class CompetitiveRecommendations(BaseModel):
#     differentiation_strategies: list[str] = Field(
#         default_factory=list
#     )
#     website_recommendations: list[str] = Field(
#         default_factory=list
#     )
#     recommended_features: list[str] = Field(
#         default_factory=list
#     )
#     customer_experience_improvements: list[str] = Field(
#         default_factory=list
#     )


# class CompetitorAnalysisReport(BaseModel):
#     business_name: str
#     business_niche: str
#     business_location: str

#     direct_competitors: list[CompetitorAnalysis] = Field(default_factory=list,max_length=5,description="At most 5 competitors")

#     indirect_competitors: list[CompetitorAnalysis] = Field(default_factory=list, max_length=5,description="At most 2 competitors")

#     market_gaps: list[MarketGapAnalysis] = Field(
#         default_factory=list
#     )

#     competitive_recommendations: CompetitiveRecommendations

#     assumptions_and_missing_information: list[str] = Field(
#         default_factory=list
#     )




from pydantic import BaseModel, Field


class Competitor(BaseModel):
    name: str
    website_url: str | None = None
    competitor_type: str
    positioning: str
    strengths: list[str] = Field(max_length=3)
    weaknesses: list[str] = Field(max_length=3)
    website_features: list[str] = Field(max_length=4)


class CompetitorAnalysisReport(BaseModel):
    direct_competitors: list[Competitor] = Field(max_length=3)
    indirect_competitors: list[Competitor] = Field(max_length=2)

    market_gaps: list[str] = Field(max_length=4)
    differentiation_opportunities: list[str] = Field(max_length=4)
    website_recommendations: list[str] = Field(max_length=4)

    assumptions: list[str] = Field(max_length=3)
