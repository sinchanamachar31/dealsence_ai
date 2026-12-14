from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Product Schemas
# ---------------------------------------------------------------------------

class ProductInput(BaseModel):
    product_name: str = Field(..., json_schema_extra={"example": "Noise Pulse 2 Smartwatch"})
    product_category: str = Field(..., json_schema_extra={"example": "Technology & Gadgets"})
    product_description: str = Field(
        ...,
        json_schema_extra={"example": "Sleek fitness tracking smartwatch with Bluetooth calling, 1.85-inch display, 100 sports modes, and 10-day battery life."}
    )
    brand_name: str = Field(..., json_schema_extra={"example": "Noise"})
    target_customer_age: Optional[str] = Field("18-34", json_schema_extra={"example": "18-34"})
    target_customer_gender: Optional[str] = Field("all", json_schema_extra={"example": "all"})
    target_customer_interests: List[str] = Field(
        default_factory=list,
        json_schema_extra={"example": ["smartwatch", "fitness", "wearables", "tech gadgets", "bluetooth calling"]}
    )
    target_location: Optional[str] = Field("India", json_schema_extra={"example": "India"})
    marketing_budget: Optional[float] = Field(50000.0, json_schema_extra={"example": 50000.0})
    preferred_influencer_type: Optional[str] = Field("micro", json_schema_extra={"example": "micro"})
    campaign_objective: Optional[str] = Field("Brand Awareness", json_schema_extra={"example": "Brand Awareness"})
    campaign_goal: Optional[str] = Field(None, json_schema_extra={"example": "Product Launch"})


class ProductAnalysisResponse(BaseModel):
    product_name: str
    brand_name: str
    category: str
    extracted_keywords: List[str]
    detected_target_interests: List[str]
    budget_tier: str
    recommended_influencer_tier: str
    summary: str


# ---------------------------------------------------------------------------
# Influencer Schemas
# ---------------------------------------------------------------------------

class AudienceInfo(BaseModel):
    age_distribution: Optional[Dict[str, float]] = None
    gender_distribution: Optional[Dict[str, float]] = None
    top_interests: List[str] = Field(default_factory=list)
    location: Optional[str] = None


class InfluencerBase(BaseModel):
    influencer_id: str
    instagram_handle: str
    name: str
    platform: str = "Instagram"
    content_niche: str
    bio: Optional[str] = ""
    followers: int
    engagement_rate: float
    average_likes: Optional[int] = None
    average_comments: Optional[int] = None
    average_views: Optional[int] = None
    audience_age: Optional[Dict[str, float]] = None
    audience_gender_distribution: Optional[Dict[str, float]] = None
    audience_interests: List[str] = Field(default_factory=list)
    audience_location: Optional[str] = None
    previous_brand_collaborations: List[str] = Field(default_factory=list)
    estimated_collaboration_price: Optional[float] = None
    verified: bool = False
    fake_followers_pct: Optional[float] = 0.0


class MatchAutopsy(BaseModel):
    niche_score: float = Field(..., description="Semantic & niche similarity (0-100)")
    audience_score: float = Field(..., description="Target demographic & interest alignment (0-100)")
    engagement_score: float = Field(..., description="Engagement rate & organic reach quality (0-100)")
    budget_score: float = Field(..., description="Affordability & ROI potential (0-100)")
    location_score: float = Field(..., description="Geographical relevance (0-100)")
    weighted_contributions: Dict[str, float]
    primary_drivers: List[str]
    score_penalties: List[str]
    counterfactual_insight: str


class TrustRadar(BaseModel):
    evidence_confidence_score: float = Field(..., description="Confidence in profile completeness (0-100)")
    is_verified: bool
    data_freshness: str
    missing_fields: List[str]
    anomaly_flags: List[str]
    risk_level: str


class InfluencerRecommendation(BaseModel):
    influencer_id: str
    instagram_handle: str
    name: str
    profile_link: str
    followers: int
    follower_tier: str
    engagement_rate: float
    content_niche: str
    audience_information: AudienceInfo
    match_percentage: float
    estimated_collaboration_cost: Optional[float]
    cost_estimation_basis: str
    why_recommended: str
    strengths: List[str]
    possible_limitations: List[str]
    match_autopsy: MatchAutopsy
    trust_radar: TrustRadar


class RecommendationWeights(BaseModel):
    niche_weight: float = 0.30
    audience_weight: float = 0.25
    engagement_weight: float = 0.20
    budget_weight: float = 0.15
    location_weight: float = 0.10


class RecommendationRequest(BaseModel):
    product: ProductInput
    weights: Optional[RecommendationWeights] = None
    top_k: int = Field(10, ge=1, le=50)
    filter_budget: bool = True
    min_confidence: Optional[float] = Field(None, ge=0.0, le=100.0)


class RecommendationResponse(BaseModel):
    product_name: str
    brand_name: str
    total_candidates_evaluated: int
    recommendations_count: int
    recommendations: List[InfluencerRecommendation]


class InfluencerAnalysisResponse(BaseModel):
    influencer_id: str
    instagram_handle: str
    name: str
    followers: int
    tier: str
    engagement_rate: float
    engagement_status: str
    estimated_collaboration_cost: float
    cost_tier: str
    trust_radar: TrustRadar
    performance_score: float
    content_summary: str


class CampaignOptimizeAPIRequest(BaseModel):
    product: Optional[ProductInput] = None
    product_name: Optional[str] = None
    product_category: Optional[str] = None
    product_description: Optional[str] = None
    brand_name: Optional[str] = "Generic"
    target_audience: Optional[Dict[str, Any]] = None
    target_customer_age: Optional[str] = None
    target_customer_gender: Optional[str] = None
    target_customer_interests: Optional[List[str]] = None
    target_location: Optional[str] = None
    marketing_budget: Optional[float] = None
    campaign_objective: Optional[str] = "balanced_campaign"
    preferred_influencer_count: int = Field(5, ge=1, le=25)
    min_influencers: Optional[int] = Field(None, ge=1, le=25)
    max_influencers: Optional[int] = Field(None, ge=1, le=25)
    preferred_tiers: Optional[List[str]] = None
    tier_diversity: bool = True
    diversity_weight: float = Field(0.20, ge=0.0, le=1.0)
    exclude_high_risk: bool = False
    min_confidence: Optional[float] = Field(None, ge=0.0, le=100.0)
    matching_mode: Optional[str] = "hybrid"
    semantic_weights: Optional[Dict[str, float]] = None
    include_alternatives: bool = True
