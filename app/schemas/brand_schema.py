# # app/schemas/brand_schema.py

# from pydantic import BaseModel, Field


# class BrandOverview(BaseModel):
#     brand_name: str
#     mission: str
#     vision: str
#     purpose: str
#     core_values: list[str]


# class BrandPositioning(BaseModel):
#     positioning_statement: str
#     unique_value_proposition: str
#     target_audience: str
#     brand_promise: str
#     competitive_differentiation: list[str]


# class BrandPersonality(BaseModel):
#     personality_traits: list[str]
#     brand_archetype: str
#     explanation: str


# class BrandVoice(BaseModel):
#     voice_description: str
#     tone: list[str]
#     communication_style: str
#     language_recommendations: list[str]
#     words_to_use: list[str]
#     words_to_avoid: list[str]


# class BrandMessaging(BaseModel):
#     primary_tagline: str
#     alternative_taglines: list[str]
#     key_messages: list[str]
#     elevator_pitch: str


# class ColorPalette(BaseModel):
#     color_name: str
#     hex_code: str
#     purpose: str
#     usage_guidelines: str


# class Typography(BaseModel):
#     font_role: str
#     font_recommendation: str
#     reason: str
#     usage: str


# class VisualIdentity(BaseModel):
#     logo_concept: str
#     imagery_style: str
#     illustration_style: str
#     iconography_style: str
#     visual_mood: str


# class WebsiteDesignDirection(BaseModel):
#     overall_direction: str
#     layout_recommendations: list[str]
#     user_experience_recommendations: list[str]
#     call_to_action_style: str
#     responsive_design_notes: list[str]


# class BrandGuidelines(BaseModel):
#     brand_overview: BrandOverview
#     brand_positioning: BrandPositioning
#     brand_personality: BrandPersonality
#     brand_voice: BrandVoice
#     brand_messaging: BrandMessaging
#     color_palette: list[ColorPalette]
#     typography: list[Typography]
#     visual_identity: VisualIdentity
#     website_design_direction: WebsiteDesignDirection
#     assumptions: list[str] = Field(default_factory=list)
#     missing_information: list[str] = Field(default_factory=list)



from pydantic import BaseModel, Field


class BrandColor(BaseModel):
    name: str
    hex_code: str
    purpose: str


class BrandTypography(BaseModel):
    heading_font: str
    body_font: str


class BrandGuidelines(BaseModel):
    brand_name: str
    brand_positioning: str
    unique_value_proposition: str

    target_audience: str
    brand_personality: list[str] = Field(max_length=4)

    brand_voice: str
    tone: list[str] = Field(max_length=4)

    tagline: str
    key_messages: list[str] = Field(max_length=3)

    color_palette: list[BrandColor] = Field(max_length=5)
    typography: BrandTypography

    logo_direction: str
    imagery_style: str
    visual_direction: str

    website_design_direction: str
    cta_style: str
