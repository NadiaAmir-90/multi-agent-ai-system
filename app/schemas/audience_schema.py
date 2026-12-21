
# from pydantic import BaseModel, Field


# class CustomerDemographics(BaseModel):
#     age_range: str | None = None
#     income_level: str | None = None
#     occupation: list[str] = Field(default_factory=list)
#     education_level: str | None = None
#     geographic_location: str | None = None
#     lifestyle: list[str] = Field(default_factory=list)


# class CustomerPsychographics(BaseModel):
#     interests: list[str] = Field(default_factory=list)
#     values: list[str] = Field(default_factory=list)
#     preferences: list[str] = Field(default_factory=list)
#     motivations: list[str] = Field(default_factory=list)


# class CustomerBehavior(BaseModel):
#     purchasing_motivations: list[str] = Field(default_factory=list)
#     buying_frequency: str | None = None
#     price_sensitivity: str | None = None
#     purchasing_preferences: list[str] = Field(default_factory=list)
#     loyalty_factors: list[str] = Field(default_factory=list)


# class AudienceSegment(BaseModel):
#     segment_name: str
#     description: str
#     demographics: CustomerDemographics
#     psychographics: CustomerPsychographics
#     needs_and_expectations: list[str] = Field(default_factory=list)
#     pain_points: list[str] = Field(default_factory=list)
#     purchasing_behavior: CustomerBehavior
#     decision_making_factors: list[str] = Field(default_factory=list)


# class CommunicationChannel(BaseModel):
#     channel: str
#     purpose: str
#     reason: str


# class CustomerJourney(BaseModel):
#     awareness: str
#     interest: str
#     consideration: str
#     conversion: str
#     retention: str
#     advocacy: str


# class AudienceWebsiteRecommendations(BaseModel):
#     content_recommendations: list[str] = Field(default_factory=list)
#     design_preferences: list[str] = Field(default_factory=list)
#     website_features: list[str] = Field(default_factory=list)
#     calls_to_action: list[str] = Field(default_factory=list)


# class AudienceAnalysis(BaseModel):
#     business_name: str
#     business_location: str | None = None

#     primary_audience: AudienceSegment
#     secondary_audiences: list[AudienceSegment] = Field(
#         default_factory=list
#     )

#     communication_channels: list[CommunicationChannel] = Field(
#         default_factory=list
#     )

#     customer_journey: CustomerJourney

#     website_recommendations: AudienceWebsiteRecommendations

#     assumptions_and_missing_information: list[str] = Field(
#         default_factory=list
#     )




from pydantic import BaseModel, Field


class AudienceSegment(BaseModel):
    name: str
    description: str
    age_range: str
    location: str
    needs: list[str] = Field(max_length=4)
    pain_points: list[str] = Field(max_length=4)
    motivations: list[str] = Field(max_length=3)
    buying_behavior: str


class AudienceAnalysis(BaseModel):
    primary_audience: AudienceSegment
    secondary_audiences: list[AudienceSegment] = Field(max_length=2)

    preferred_channels: list[str] = Field(max_length=4)
    purchase_decision_factors: list[str] = Field(max_length=4)

    content_preferences: list[str] = Field(max_length=4)
    design_preferences: list[str] = Field(max_length=4)

    assumptions: list[str] = Field(max_length=3)
