
# from pydantic import BaseModel, Field


# class KeywordAnalysis(BaseModel):
#     keyword: str
#     search_intent: str = Field(
#         description="Informational, Navigational, Commercial, Transactional, or Local"
#     )
#     keyword_type: str = Field(
#         description="Primary, Secondary, Long-tail, or Local"
#     )
#     relevance: str
#     recommended_page: str
#     priority: str = Field(
#         description="High, Medium, or Low"
#     )


# class SearchIntentAnalysis(BaseModel):
#     intent_type: str
#     user_expectation: str
#     recommended_content: str


# class LocalSEOAnalysis(BaseModel):
#     location: str
#     local_keywords: list[str] = Field(default_factory=list)
#     local_search_opportunities: list[str] = Field(
#         default_factory=list
#     )
#     google_business_profile_recommendations: list[str] = Field(
#         default_factory=list
#     )
#     local_content_ideas: list[str] = Field(
#         default_factory=list
#     )


# class CompetitorSEOOpportunity(BaseModel):
#     opportunity: str
#     explanation: str
#     recommended_action: str


# class ContentRecommendation(BaseModel):
#     topic: str
#     content_type: str = Field(
#         description="Blog, Landing Page, FAQ, Guide, or Service Page"
#     )
#     target_keyword: str
#     search_intent: str
#     purpose: str


# class OnPageSEORecommendation(BaseModel):
#     page_name: str
#     primary_keyword: str
#     secondary_keywords: list[str] = Field(
#         default_factory=list
#     )
#     seo_title: str
#     meta_description: str
#     h1_heading: str
#     h2_heading_ideas: list[str] = Field(
#         default_factory=list
#     )
#     url_slug: str
#     image_alt_text_ideas: list[str] = Field(
#         default_factory=list
#     )
#     internal_linking_suggestions: list[str] = Field(
#         default_factory=list
#     )


# class TechnicalSEORecommendation(BaseModel):
#     area: str
#     recommendation: str
#     importance: str = Field(
#         description="High, Medium, or Low"
#     )


# class SEOActionPlan(BaseModel):
#     task: str
#     priority: str
#     expected_benefit: str
#     implementation_stage: str = Field(
#         description="Before launch or After launch"
#     )


# class SEOAnalysisReport(BaseModel):
#     business_name: str
#     business_niche: str
#     business_location: str

#     seo_overview: str

#     keyword_research: list[KeywordAnalysis] = Field(
#         default_factory=list
#     )

#     search_intent_analysis: list[SearchIntentAnalysis] = Field(
#         default_factory=list
#     )

#     local_seo: LocalSEOAnalysis

#     competitor_seo_opportunities: list[
#         CompetitorSEOOpportunity
#     ] = Field(default_factory=list)

#     content_recommendations: list[ContentRecommendation] = Field(
#         default_factory=list
#     )

#     on_page_seo_recommendations: list[
#         OnPageSEORecommendation
#     ] = Field(default_factory=list)

#     technical_seo_recommendations: list[
#         TechnicalSEORecommendation
#     ] = Field(default_factory=list)

#     seo_action_plan: list[SEOActionPlan] = Field(
#         default_factory=list
#     )

#     research_sources: list[str] = Field(
#         default_factory=list
#     )

#     assumptions_and_missing_information: list[str] = Field(
#         default_factory=list
#     )



from pydantic import BaseModel, Field


class Keyword(BaseModel):
    keyword: str
    search_intent: str
    recommended_page: str
    priority: str


class PageSEO(BaseModel):
    page_name: str
    primary_keyword: str
    secondary_keywords: list[str] = Field(max_length=3)
    seo_title: str
    meta_description: str


class SEOAnalysisReport(BaseModel):
    primary_keywords: list[Keyword] = Field(max_length=5)
    secondary_keywords: list[Keyword] = Field(max_length=5)

    page_seo: list[PageSEO] = Field(max_length=8)

    local_seo_keywords: list[str] = Field(max_length=4)
    content_ideas: list[str] = Field(max_length=4)

    technical_recommendations: list[str] = Field(max_length=4)
    assumptions: list[str] = Field(max_length=3)
