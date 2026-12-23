"""Synthetic reports for the Rupa Bangles test, never used as real evidence."""

from app.schemas.audience_schema import AudienceAnalysis
from app.schemas.niche_schema import NicheAnalysis
from app.schemas.competitor_schema import CompetitorAnalysisReport
from app.schemas.seo_schema import SEOAnalysisReport


def examples(brief):
    keyword = "handmade bangles in Dhaka"
    return dict(
        niche=NicheAnalysis(
            business_name=brief.name,
            business_niche=brief.niche,
            location="Dhaka",
            business_summary=brief.description,
            products_and_services=["Bangles"],
            business_model="Retail",
            target_market="Local shoppers",
            market_positioning="Handcrafted",
            usp_opportunities=["Craft"],
            website_type="Catalogue",
            essential_pages=["Home"],
            required_features=[],
            business_opportunities=[],
            industry_challenges=[],
            assumptions=["Fixture"],
        ),
        audience=AudienceAnalysis(
            primary_audience=dict(
                name="Gift buyers",
                description="Buy local jewelry",
                age_range="Unknown",
                location="Dhaka",
                needs=["Sizes"],
                pain_points=["Unclear sizes"],
                motivations=["Gifts"],
                buying_behavior="Compares options",
            ),
            secondary_audiences=[],
            preferred_channels=[],
            purchase_decision_factors=["Size"],
            content_preferences=["Sizing help"],
            design_preferences=["Clear photos"],
            assumptions=["Fixture"],
        ),
        competitor=CompetitorAnalysisReport(
            direct_competitors=[
                dict(
                    name="Test shop",
                    website_url="https://example.invalid",
                    competitor_type="Direct",
                    positioning="Test",
                    strengths=[],
                    weaknesses=[],
                    website_features=[],
                )
            ],
            indirect_competitors=[],
            market_gaps=[],
            differentiation_opportunities=[],
            website_recommendations=[],
            assumptions=["Synthetic competitor and URL"],
        ),
        seo=SEOAnalysisReport(
            primary_keywords=[
                dict(
                    keyword=keyword,
                    search_intent="Commercial",
                    recommended_page="Home",
                    priority="High",
                )
            ],
            secondary_keywords=[],
            page_seo=[
                dict(
                    page_name="Home",
                    primary_keyword=keyword,
                    secondary_keywords=[],
                    seo_title=brief.name,
                    meta_description=brief.description,
                )
            ],
            local_seo_keywords=[keyword],
            content_ideas=[],
            technical_recommendations=[],
            assumptions=["Fixture"],
        ),
    )
