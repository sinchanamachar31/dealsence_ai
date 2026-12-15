"""Instagram-to-DealSense AI integration router."""

from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.sim_db import get_sim_db
from backend.models.sim_models import SimCreator
from backend.services.instagram_ai_bridge import (
    _resolve_candidate_for_ai,
    adapt_creator_for_ai,
    adapt_creators_for_ai,
    analyze_instagram_creator_with_ai,
    analyze_product_with_ai,
    compare_instagram_creators,
    get_matching_engine,
    is_engine_initialized,
    list_unified_creators,
    load_instagram_creators,
    optimize_instagram_campaign,
    predict_instagram_campaign,
    recommend_instagram_creators,
    resolve_instagram_creator,
)

router = APIRouter(
    prefix="/api/instagram",
    tags=["Instagram AI Integration"],
)


class InstagramProductInput(BaseModel):
    product_name: str = Field(..., min_length=1)
    product_category: str = Field(..., min_length=1)
    product_description: str = Field(..., min_length=1)
    brand_name: str = Field(default="Generic")
    target_customer_age: Optional[str] = Field(default="18-34")
    target_customer_gender: Optional[str] = Field(default="all")
    target_customer_interests: List[str] = Field(default_factory=list)
    target_location: Optional[str] = Field(default="India")
    marketing_budget: Optional[float] = Field(default=None, ge=0)
    budget: Optional[float] = Field(default=None, ge=0)
    preferred_influencer_type: Optional[str] = Field(default="any")
    campaign_objective: Optional[str] = Field(default="Brand Awareness")
    campaign_goal: Optional[str] = Field(default=None)


class InstagramRecommendationWeights(BaseModel):
    niche_weight: float = 0.30
    audience_weight: float = 0.25
    engagement_weight: float = 0.20
    budget_weight: float = 0.15
    location_weight: float = 0.10


class InstagramRecommendRequest(BaseModel):
    product: InstagramProductInput
    weights: Optional[InstagramRecommendationWeights] = None
    top_k: Optional[int] = Field(default=None, ge=1, le=5000)
    page: Optional[int] = Field(default=None, ge=1)
    page_size: Optional[int] = Field(default=None, ge=1, le=200)
    strict_budget: bool = False
    preferred_influencer_type: Optional[str] = "any"
    min_confidence: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    candidate_ids: Optional[List[str]] = None
    matching_mode: Optional[str] = "hybrid"
    semantic_weights: Optional[Dict[str, float]] = None
    candidate_source: Literal["instagram_backend", "combined", "synthetic_dataset"] = "combined"
    demo_only: Optional[bool] = None
    niche: Optional[str] = None
    search: Optional[str] = None
    limit: Optional[int] = Field(default=None, ge=1, le=5000)


class InstagramAnalyzeCreatorRequest(BaseModel):
    weights: Optional[Dict[str, float]] = None
    candidate_source: Literal["instagram_backend", "combined", "synthetic_dataset"] = "combined"


class InstagramCompareRequest(BaseModel):
    creator_a: str = Field(..., min_length=1)
    creator_b: str = Field(..., min_length=1)
    product: InstagramProductInput
    weights: Optional[InstagramRecommendationWeights] = None
    matching_mode: Optional[str] = "hybrid"
    semantic_weights: Optional[Dict[str, float]] = None
    candidate_source: Literal["instagram_backend", "combined", "synthetic_dataset"] = "combined"


class InstagramOptimizeCampaignRequest(BaseModel):
    product: Optional[InstagramProductInput] = None
    product_name: Optional[str] = None
    product_category: Optional[str] = None
    product_description: Optional[str] = None
    brand_name: Optional[str] = "Generic"
    target_audience: Optional[Dict[str, Any]] = None
    target_customer_age: Optional[str] = None
    target_customer_gender: Optional[str] = None
    target_location: Optional[str] = None
    target_customer_interests: Optional[List[str]] = None
    marketing_budget: Optional[float] = Field(default=None)
    campaign_objective: Optional[str] = "balanced_campaign"
    preferred_influencer_count: int = Field(default=3, ge=1, le=15)
    min_influencers: Optional[int] = Field(default=None, ge=1, le=15)
    max_influencers: Optional[int] = Field(default=None, ge=1, le=15)
    preferred_tiers: Optional[List[str]] = None
    tier_diversity: bool = True
    diversity_weight: float = Field(default=0.20, ge=0.0, le=1.0)
    exclude_high_risk: bool = False
    min_confidence: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    matching_mode: Optional[str] = "hybrid"
    semantic_weights: Optional[Dict[str, float]] = None
    include_alternatives: bool = True
    candidate_pool_ids: Optional[List[str]] = None
    candidate_source: Literal["instagram_backend", "combined", "synthetic_dataset"] = "combined"
    demo_only: Optional[bool] = None
    niche: Optional[str] = None
    limit: Optional[int] = Field(default=None, ge=1, le=5000)


class InstagramPredictCampaignRequest(BaseModel):
    handle_or_id: Optional[str] = None
    influencer_id: Optional[str] = None
    instagram_handle: Optional[str] = None
    influencer_profile: Optional[Dict[str, Any]] = None
    campaign_budget: Optional[float] = Field(default=None)
    candidate_source: Literal["instagram_backend", "combined", "synthetic_dataset"] = "combined"


def _extract_product_dict(product: InstagramProductInput) -> Dict[str, Any]:
    product_dict = product.model_dump()
    if (
        "marketing_budget" not in product.model_fields_set
        and "budget" not in product.model_fields_set
    ):
        product_dict["marketing_budget"] = None
    elif product_dict.get("marketing_budget") is None and product_dict.get("budget") is not None:
        product_dict["marketing_budget"] = product_dict["budget"]
    return product_dict


def _resolve_optimize_product_dict(request: InstagramOptimizeCampaignRequest) -> Dict[str, Any]:
    if request.product is not None:
        data = _extract_product_dict(request.product)
    else:
        desc = (request.product_description or "").strip()
        cat = (request.product_category or "").strip()
        name = (request.product_name or cat or "Campaign Product").strip()
        if not desc or not cat:
            raise HTTPException(
                status_code=400,
                detail="Provide 'product' or both non-empty 'product_category' and 'product_description'.",
            )
        data = {
            "product_name": name,
            "product_category": cat,
            "product_description": desc,
            "brand_name": (request.brand_name or "Generic").strip(),
            "target_customer_age": "18-34",
            "target_customer_gender": "all",
            "target_customer_interests": [],
            "target_location": "India",
            "marketing_budget": None,
        }

    aud = request.target_audience or {}
    if request.target_customer_age or aud.get("age_range") or aud.get("target_customer_age"):
        data["target_customer_age"] = (
            request.target_customer_age
            or aud.get("target_customer_age")
            or aud.get("age_range")
        )
    if request.target_customer_gender or aud.get("gender") or aud.get("target_customer_gender"):
        data["target_customer_gender"] = (
            request.target_customer_gender
            or aud.get("target_customer_gender")
            or aud.get("gender")
        )
    if request.target_location or aud.get("location") or aud.get("target_location"):
        data["target_location"] = (
            request.target_location
            or aud.get("target_location")
            or aud.get("location")
        )
    if (
        request.target_customer_interests is not None
        or aud.get("interests")
        or aud.get("target_customer_interests")
    ):
        data["target_customer_interests"] = (
            request.target_customer_interests
            if request.target_customer_interests is not None
            else (aud.get("target_customer_interests") or aud.get("interests") or [])
        )
    if request.marketing_budget is not None:
        data["marketing_budget"] = request.marketing_budget
    return data


@router.get("/health")
def instagram_integration_health(
    warmup: bool = Query(default=False),
    sim_db: Session = Depends(get_sim_db),
):
    """Check Instagram simulation creator availability and DealSense AI readiness."""
    creator_count = sim_db.query(SimCreator).count()
    active_creator_count = sim_db.query(SimCreator).filter(SimCreator.is_active.is_(True)).count()
    initialized = is_engine_initialized()
    if warmup and not initialized:
        engine = get_matching_engine()
        initialized = True
    elif initialized:
        engine = get_matching_engine()
    else:
        engine = None

    return {
        "status": "ok",
        "instagram_creators": creator_count,
        "active_instagram_creators": active_creator_count,
        "engine_initialized": initialized,
        "dataset_influencers": len(engine.influencers) if engine is not None else 0,
        "semantic_matching_available": engine.semantic_matcher.available if engine is not None else False,
        "semantic_model_status": engine.semantic_matcher.status if engine is not None else "lazy_unloaded",
    }


@router.get("/creators")
def list_adapted_instagram_creators(
    candidate_source: Literal["instagram_backend", "combined", "synthetic_dataset"] = Query(
        default="instagram_backend"
    ),
    niche: Optional[str] = Query(default=None),
    is_demo: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: Optional[int] = Query(default=None, ge=1),
    page_size: Optional[int] = Query(default=None, ge=1, le=200),
    limit: Optional[int] = Query(default=None, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
    sim_db: Session = Depends(get_sim_db),
):
    """Return normalized creators for Instagram backend or combined/synthetic pool."""
    if (
        candidate_source == "instagram_backend"
        and page is None
        and page_size is None
        and offset == 0
    ):
        creators = load_instagram_creators(
            sim_db=sim_db,
            niche=niche,
            is_demo=is_demo,
            search=search,
            limit=limit,
        )
        adapted = adapt_creators_for_ai(creators)
        return {
            "candidate_source": "instagram_backend",
            "count": len(adapted),
            "creators": adapted,
        }
    return list_unified_creators(
        sim_db=sim_db,
        candidate_source=candidate_source,
        niche=niche,
        is_demo=is_demo,
        search=search,
        page=page,
        page_size=page_size,
        limit=limit,
        offset=offset,
    )


@router.get("/creator-pool")
def get_unified_creator_pool(
    candidate_source: Literal["instagram_backend", "combined", "synthetic_dataset"] = Query(
        default="combined"
    ),
    niche: Optional[str] = Query(default=None),
    is_demo: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    sim_db: Session = Depends(get_sim_db),
):
    """Return the unified normalized creator pool (combined by default) with pagination and source counts."""
    return list_unified_creators(
        sim_db=sim_db,
        candidate_source=candidate_source,
        niche=niche,
        is_demo=is_demo,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/creators/{handle_or_id}")
def get_adapted_instagram_creator(
    handle_or_id: str,
    candidate_source: Literal["instagram_backend", "combined", "synthetic_dataset"] = Query(
        default="combined"
    ),
    sim_db: Session = Depends(get_sim_db),
):
    """Return one creator (Simulated Instagram or Synthetic) normalized into the common DealSense AI schema."""
    creator = _resolve_candidate_for_ai(sim_db, handle_or_id, candidate_source=candidate_source)
    if creator is None:
        raise HTTPException(status_code=404, detail="Creator not found.")
    return creator


@router.post("/creators/{handle_or_id}/analyze")
def analyze_instagram_creator(
    handle_or_id: str,
    payload: Optional[InstagramAnalyzeCreatorRequest] = None,
    sim_db: Session = Depends(get_sim_db),
):
    """Run DealSense AI creator intelligence, audience quality, and performance score."""
    weights = payload.weights if payload is not None else None
    candidate_source = payload.candidate_source if payload is not None else "combined"
    try:
        analysis = analyze_instagram_creator_with_ai(
            sim_db=sim_db,
            handle_or_id=handle_or_id,
            weights=weights,
            candidate_source=candidate_source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if analysis is None:
        raise HTTPException(status_code=404, detail="Creator not found.")
    return analysis


@router.post("/analyze-product")
def analyze_instagram_product(product: InstagramProductInput):
    """Run DealSense AI Product NLP analysis for campaign keywords, niches, and tier guidance."""
    product_dict = _extract_product_dict(product)
    try:
        return analyze_product_with_ai(product_dict)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/recommend")
def recommend_for_instagram_creators(
    request: InstagramRecommendRequest,
    sim_db: Session = Depends(get_sim_db),
):
    """Rank Instagram backend creators (or combined/synthetic pool) for a product campaign."""
    product_dict = _extract_product_dict(request.product)
    weights_dict = request.weights.model_dump() if request.weights else None

    try:
        response = recommend_instagram_creators(
            sim_db=sim_db,
            product_data=product_dict,
            candidate_source=request.candidate_source,
            top_k=request.top_k,
            strict_budget=request.strict_budget,
            preferred_influencer_type=request.preferred_influencer_type,
            min_confidence=request.min_confidence,
            candidate_ids=request.candidate_ids,
            matching_mode=request.matching_mode,
            weights=weights_dict,
            semantic_weights=request.semantic_weights,
            demo_only=request.demo_only,
            niche=request.niche,
            limit=request.limit,
            page=request.page,
            page_size=request.page_size,
            search=request.search,
        )
        if sim_db.get_bind().dialect.name == "postgresql":
            response["recommendation_basis"] = "discovery_only"
            response["authorized_demand_evidence"] = False
        return response
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/compare")
def compare_creators_endpoint(
    request: InstagramCompareRequest,
    sim_db: Session = Depends(get_sim_db),
):
    """Compare two creators head-to-head for a campaign using DealSense AI."""
    product_dict = _extract_product_dict(request.product)
    weights_dict = request.weights.model_dump() if request.weights else None
    try:
        return compare_instagram_creators(
            sim_db=sim_db,
            creator_a=request.creator_a,
            creator_b=request.creator_b,
            product_data=product_dict,
            candidate_source=request.candidate_source,
            weights=weights_dict,
            matching_mode=request.matching_mode,
            semantic_weights=request.semantic_weights,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/optimize-campaign")
def optimize_instagram_campaign_endpoint(
    request: InstagramOptimizeCampaignRequest,
    sim_db: Session = Depends(get_sim_db),
):
    """Optimize a budget-constrained multi-influencer campaign using Instagram creators."""
    product_dict = _resolve_optimize_product_dict(request)
    try:
        return optimize_instagram_campaign(
            sim_db=sim_db,
            product_data=product_dict,
            marketing_budget=request.marketing_budget,
            campaign_objective=request.campaign_objective,
            preferred_influencer_count=request.preferred_influencer_count,
            min_influencers=request.min_influencers,
            max_influencers=request.max_influencers,
            preferred_tiers=request.preferred_tiers,
            tier_diversity=request.tier_diversity,
            diversity_weight=request.diversity_weight,
            exclude_high_risk=request.exclude_high_risk,
            min_confidence=request.min_confidence,
            matching_mode=request.matching_mode,
            semantic_weights=request.semantic_weights,
            include_alternatives=request.include_alternatives,
            candidate_pool_ids=request.candidate_pool_ids,
            candidate_source=request.candidate_source,
            demo_only=request.demo_only,
            niche=request.niche,
            limit=request.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/predict-campaign")
def predict_instagram_campaign_endpoint(
    request: InstagramPredictCampaignRequest,
    sim_db: Session = Depends(get_sim_db),
):
    """Predict heuristic campaign reach, engagement, link clicks, and performance score."""
    identifier = request.handle_or_id or request.influencer_id or request.instagram_handle
    try:
        return predict_instagram_campaign(
            sim_db=sim_db,
            handle_or_id=identifier,
            influencer_profile=request.influencer_profile,
            campaign_budget=request.campaign_budget,
            candidate_source=request.candidate_source,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


from pydantic import BaseModel as _PerfBaseModel, Field as _PerfField


class InstagramPerformanceIntelligenceRequest(_PerfBaseModel):
    handle_or_id: Optional[str] = None
    influencer_id: Optional[str] = None
    instagram_handle: Optional[str] = None
    influencer_profile: Optional[Dict[str, Any]] = None
    product: Optional[Dict[str, Any]] = None
    weights: Optional[Dict[str, float]] = None
    roi_assumptions: Optional[Dict[str, Any]] = None
    campaign_cost: Optional[float] = None
    candidate_source: str = "combined"
    matching_mode: Optional[str] = "hybrid"
    top_n: int = _PerfField(default=10, ge=1, le=100)
    niche: Optional[str] = None
    demo_only: Optional[bool] = None
    limit: Optional[int] = _PerfField(default=None, ge=1, le=200)


@router.post(
    "/creators/{handle_or_id}/performance-intelligence",
    summary="Run 8-metric Performance Intelligence for a specific creator",
)
def creator_performance_intelligence_endpoint(
    handle_or_id: str,
    request: Optional[InstagramPerformanceIntelligenceRequest] = None,
    sim_db: Session = Depends(get_sim_db),
):
    """Evaluate historical engagement, audience quality, content relevance, consistency, reach, interactions, scenario ROI, and confidence."""
    from backend.services.instagram_ai_bridge import analyze_influencer_performance_with_ai

    req = request or InstagramPerformanceIntelligenceRequest()
    try:
        return analyze_influencer_performance_with_ai(
            sim_db=sim_db,
            handle_or_id=handle_or_id,
            influencer_profile=req.influencer_profile,
            product_data=req.product,
            weights=req.weights,
            roi_assumptions=req.roi_assumptions,
            campaign_cost=req.campaign_cost,
            candidate_source=req.candidate_source,
            matching_mode=req.matching_mode,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/performance-intelligence",
    summary="Evaluate 8-metric Performance Intelligence for one creator or a ranked candidate pool",
)
def performance_intelligence_endpoint(
    request: InstagramPerformanceIntelligenceRequest,
    sim_db: Session = Depends(get_sim_db),
):
    """Evaluate a specific creator or rank synthetic/Instagram/combined pools by Performance Intelligence."""
    from backend.services.instagram_ai_bridge import (
        analyze_influencer_performance_with_ai,
        evaluate_performance_intelligence_pool,
    )

    identifier = request.handle_or_id or request.influencer_id or request.instagram_handle
    try:
        if identifier or request.influencer_profile is not None:
            return analyze_influencer_performance_with_ai(
                sim_db=sim_db,
                handle_or_id=identifier,
                influencer_profile=request.influencer_profile,
                product_data=request.product,
                weights=request.weights,
                roi_assumptions=request.roi_assumptions,
                campaign_cost=request.campaign_cost,
                candidate_source=request.candidate_source,
                matching_mode=request.matching_mode,
            )
        return evaluate_performance_intelligence_pool(
            sim_db=sim_db,
            product_data=request.product,
            weights=request.weights,
            roi_assumptions=request.roi_assumptions,
            campaign_cost=request.campaign_cost,
            candidate_source=request.candidate_source,
            matching_mode=request.matching_mode,
            top_n=request.top_n,
            niche=request.niche,
            demo_only=request.demo_only,
            limit=request.limit,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
