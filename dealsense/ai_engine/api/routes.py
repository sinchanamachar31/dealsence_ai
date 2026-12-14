import os
import sys
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, Body
from pydantic import BaseModel, Field

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ai_engine.recommendation.matching_engine import SmartMatchingEngine
from ai_engine.recommendation.campaign_optimizer import CampaignOptimizer
from ai_engine.recommendation.explainability import compare_two_influencers
from ai_engine.intelligence.audience_quality_analyzer import analyze_audience_quality
from ai_engine.intelligence.product_analyzer import analyze_product_requirements
from ai_engine.intelligence.influencer_analyzer import analyze_influencer_profile
from ai_engine.prediction.campaign_predictor import CampaignPerformancePredictor
from ai_engine.models.influencer_model import InfluencerPerformanceModel
from ai_engine.path_utils import resolve_dealsense_path
from src.schemas import (
    CampaignOptimizeAPIRequest,
    ProductInput,
    RecommendationWeights,
    ProductAnalysisResponse
)

router = APIRouter()

# Initialize core engine components cleanly regardless of working directory
engine = SmartMatchingEngine(
    dataset_path=resolve_dealsense_path(
        default_relative="ai_engine/datasets/processed/unified_influencers.json",
        env_var="DEALSENSE_DATASET_PATH",
    ),
    nlp_model_path=resolve_dealsense_path(
        default_relative="ai_engine/artifacts/nlp_vectorizer.joblib",
        env_var="DEALSENSE_NLP_MODEL_PATH",
    ),
)
predictor = CampaignPerformancePredictor()
optimizer = CampaignOptimizer(matching_engine=engine, performance_predictor=predictor)
perf_model = InfluencerPerformanceModel(
    model_path=resolve_dealsense_path(
        default_relative="ai_engine/artifacts/score_predictor.joblib",
        env_var="DEALSENSE_SCORE_MODEL_PATH",
    ),
    scaler_path=resolve_dealsense_path(
        default_relative="ai_engine/artifacts/scaler.joblib",
        env_var="DEALSENSE_SCALER_PATH",
    ),
)


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------

class RecommendationAPIRequest(BaseModel):
    product: ProductInput
    weights: Optional[RecommendationWeights] = None
    top_k: int = Field(10, ge=1, le=50)
    strict_budget: bool = False
    preferred_influencer_type: Optional[str] = "any"
    min_confidence: Optional[float] = None
    matching_mode: Optional[str] = "hybrid"
    semantic_weights: Optional[Dict[str, float]] = None


class CompareInfluencersRequest(BaseModel):
    influencer_id_a: str = Field(..., json_schema_extra={"example": "inf_1001"})
    influencer_id_b: str = Field(..., json_schema_extra={"example": "inf_1002"})
    product: ProductInput


class PredictCampaignRequest(BaseModel):
    influencer_id: Optional[str] = Field(None, json_schema_extra={"example": "inf_1001"})
    influencer_profile: Optional[Dict[str, Any]] = None
    campaign_budget: Optional[float] = Field(50000.0, json_schema_extra={"example": 50000.0})


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/health", summary="Health Check")
def health_status():
    return {
        "status": "healthy",
        "service": "DealSense AI Intelligent Recommendation Engine",
        "version": "2.0.0",
        "loaded_influencers": len(engine.influencers),
        "active_models": {
            "score_predictor": "Legacy Synthetic-Only Artifact (Retraining required on REAL campaign outcomes)",
            "nlp_vectorizer": "TF-IDF N-Gram Cosine Similarity",
            "campaign_predictor": "Experimental Heuristic Benchmarking"
        },
        "supported_endpoints": [
            "POST /analyze-product",
            "POST /analyze-influencer",
            "POST /analyze-audience-quality",
            "POST /recommend-influencers",
            "POST /compare-influencers",
            "POST /optimize-campaign",
            "POST /predict-campaign",
            "GET /health"
        ]
    }


@router.post("/analyze-product", summary="Product Intelligence Analysis")
def analyze_product_endpoint(product: ProductInput):
    """
    Extracts NLP keywords, detects target niches, and recommends optimal creator tiers.
    """
    analysis = analyze_product_requirements(product.model_dump(exclude_unset=True))
    return analysis


def _resolve_target_influencer(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Resolves a creator from dataset by ID/handle or validates a custom inline payload."""
    inf_id = payload.get("influencer_id")
    handle = payload.get("instagram_handle")
    target_inf = None

    if inf_id:
        for item in engine.influencers:
            if item.get("influencer_id") == inf_id:
                target_inf = item
                break
    elif handle:
        for item in engine.influencers:
            if item.get("instagram_handle") == handle:
                target_inf = item
                break

    if target_inf is None:
        has_custom_profile = any(
            k in payload for k in ("followers", "content_niche", "engagement_rate", "average_likes")
        )
        if (inf_id or handle) and not has_custom_profile:
            raise HTTPException(
                status_code=404,
                detail="Influencer ID or handle not found in dataset.",
            )
        if not has_custom_profile:
            raise HTTPException(
                status_code=400,
                detail="Provide a valid influencer_id, instagram_handle, or creator profile metrics.",
            )
        return payload
    return target_inf


@router.post("/analyze-influencer", summary="Influencer Intelligence Analysis")
def analyze_influencer_endpoint(payload: Dict[str, Any] = Body(...)):
    """
    Analyzes creator engagement health, quality score, and estimated rate card.
    """
    target_inf = _resolve_target_influencer(payload)
    anomaly_report = engine.anomaly_detector.analyze(target_inf)
    analysis = analyze_influencer_profile(target_inf, anomaly_report=anomaly_report)
    predicted_perf = perf_model.predict_score(target_inf)
    analysis["predicted_performance_score"] = predicted_perf
    return analysis


@router.post("/analyze-audience-quality", summary="Audience Authenticity & Quality Analysis")
def analyze_audience_quality_endpoint(payload: Dict[str, Any] = Body(...)):
    """
    Evaluates audience authenticity, engagement quality, demographic completeness,
    cross-metric consistency, and overall audience quality without treating missing data as fraud.
    """
    target_inf = _resolve_target_influencer(payload)
    weights = payload.get("weights")
    anomaly_report = engine.anomaly_detector.analyze(target_inf)
    try:
        return analyze_audience_quality(
            target_inf, anomaly_report=anomaly_report, weights=weights
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/analyze-performance", summary="Influencer Performance Intelligence Analysis")
def analyze_performance_endpoint(payload: Dict[str, Any] = Body(...)):
    """
    Evaluates the 8-metric Influencer Performance Intelligence profile and
    renormalized overall performance score with transparent provenance.
    """
    from ai_engine.intelligence.performance_intelligence import (
        analyze_influencer_performance_intelligence,
    )

    inline_profile = payload.get("influencer_profile")
    if isinstance(inline_profile, dict) and not (
        payload.get("influencer_id") or payload.get("instagram_handle")
    ):
        target_inf = inline_profile
    else:
        target_inf = _resolve_target_influencer(payload)

    anomaly_report = engine.anomaly_detector.analyze(target_inf)
    try:
        return analyze_influencer_performance_intelligence(
            target_inf,
            product=payload.get("product"),
            matching_engine=engine,
            cohort_influencers=engine.influencers,
            anomaly_report=anomaly_report,
            weights=payload.get("weights"),
            roi_assumptions=payload.get("roi_assumptions"),
            campaign_cost=payload.get("campaign_cost"),
            matching_mode=payload.get("matching_mode"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _prepare_enriched_product(product: ProductInput):
    """Runs Product NLP analyzer once and enriches product dict with full NLP outputs."""
    prod_dict = product.model_dump()
    has_explicit_budget = (
        "marketing_budget" in product.model_fields_set
        and prod_dict.get("marketing_budget") is not None
    )
    nlp_analysis = analyze_product_requirements(
        product.model_dump(exclude_unset=True)
    )
    prod_dict["tier_guidance_enabled"] = has_explicit_budget
    if not prod_dict.get("cleaned_search_text"):
        prod_dict["cleaned_search_text"] = nlp_analysis["cleaned_search_text"]
    prod_dict.setdefault("primary_influencer_niche", nlp_analysis["primary_influencer_niche"])
    prod_dict.setdefault("extracted_keywords", nlp_analysis["extracted_keywords"])
    prod_dict.setdefault("related_niches", nlp_analysis["related_niches"])
    prod_dict["campaign_objective"] = nlp_analysis["campaign_objective"]
    prod_dict["target_demographics"] = nlp_analysis["target_demographics"]
    prod_dict["nlp_target_audience_interests"] = nlp_analysis["target_audience_interests"]
    if has_explicit_budget:
        prod_dict.setdefault("recommended_influencer_tier", nlp_analysis["recommended_influencer_tier"])
    return prod_dict, nlp_analysis


@router.post("/recommend-influencers", summary="Smart Influencer Recommendation Engine")
def recommend_influencers_endpoint(request: RecommendationAPIRequest):
    """
    Ranks and recommends top influencers for product sellers using the 5-factor hybrid engine.
    """
    prod_dict, nlp_analysis = _prepare_enriched_product(request.product)
    weights_dict = request.weights.model_dump() if request.weights else None

    try:
        recs = engine.recommend(
            product_profile=prod_dict,
            weights=weights_dict,
            top_k=request.top_k,
            strict_budget=request.strict_budget,
            preferred_tier=request.preferred_influencer_type or request.product.preferred_influencer_type,
            min_confidence=request.min_confidence,
            matching_mode=request.matching_mode,
            semantic_weights=request.semantic_weights,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "product": request.product.product_name,
        "brand": request.product.brand_name,
        "category": request.product.product_category,
        "total_evaluated": len(engine.influencers),
        "recommendations_count": len(recs),
        "recommendations": recs,
        "product_nlp_summary": {
            "primary_influencer_niche": nlp_analysis["primary_influencer_niche"],
            "related_niches": nlp_analysis["related_niches"],
            "extracted_keywords": nlp_analysis["extracted_keywords"],
            "campaign_objective": nlp_analysis["campaign_objective"],
            "target_demographics": nlp_analysis["target_demographics"],
            "recommended_influencer_tier": (
                nlp_analysis["recommended_influencer_tier"]
                if prod_dict.get("recommended_influencer_tier")
                else None
            ),
            "semantic_matching_available": engine.semantic_matcher.available,
            "semantic_model_status": engine.semantic_matcher.status,
            "active_matching_mode": recs[0]["matching_mode"] if recs else (request.matching_mode or "hybrid"),
        },
    }


@router.post("/compare-influencers", summary="Head-to-Head Influencer Comparison")
def compare_influencers_endpoint(request: CompareInfluencersRequest):
    """
    Compares two influencers side-by-side for a specific product campaign.
    """
    prod_dict, _ = _prepare_enriched_product(request.product)

    inf_a = next((i for i in engine.influencers if i.get("influencer_id") == request.influencer_id_a), None)
    inf_b = next((i for i in engine.influencers if i.get("influencer_id") == request.influencer_id_b), None)

    if not inf_a or not inf_b:
        raise HTTPException(status_code=404, detail="One or both influencer IDs not found in dataset.")

    # Evaluate only the two requested creators for head-to-head comparison
    try:
        recs_pair = engine.recommend(
            product_profile=prod_dict,
            top_k=2,
            candidate_ids={request.influencer_id_a, request.influencer_id_b},
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    eval_a = next((r for r in recs_pair if r["influencer_id"] == request.influencer_id_a), None)
    eval_b = next((r for r in recs_pair if r["influencer_id"] == request.influencer_id_b), None)

    if not eval_a or not eval_b:
        raise HTTPException(status_code=500, detail="Failed to evaluate influencers against product.")

    comparison = compare_two_influencers(inf_a, eval_a, inf_b, eval_b)
    comparison["product_evaluated"] = request.product.product_name
    return comparison


@router.post("/predict-campaign", summary="Campaign Outcome Prediction")
def predict_campaign_endpoint(request: PredictCampaignRequest):
    """
    Provides clearly labeled experimental campaign outcome estimates (reach, interactions, clicks)
    and explains the data limitations preventing accurate ROI claims without private conversion logs.
    """
    target_inf = None
    if request.influencer_id:
        target_inf = next((i for i in engine.influencers if i.get("influencer_id") == request.influencer_id), None)
    elif request.influencer_profile:
        target_inf = request.influencer_profile

    if not target_inf:
        raise HTTPException(status_code=404, detail="Influencer ID or profile not provided or not found.")

    prediction = predictor.predict_campaign_performance(
        influencer=target_inf,
        campaign_budget=request.campaign_budget
    )
    return prediction


def _resolve_optimize_product(request: CampaignOptimizeAPIRequest) -> ProductInput:
    """Builds a validated ProductInput from either nested `product` or flat campaign fields."""
    if request.product is not None:
        data = request.product.model_dump()
        fields_set = set(request.product.model_fields_set)
    else:
        desc = (request.product_description or "").strip()
        cat = (request.product_category or "").strip()
        name = (request.product_name or cat or "Campaign Product").strip()
        if not desc or not cat:
            raise HTTPException(
                status_code=400,
                detail="Provide `product` or both non-empty `product_category` and `product_description`.",
            )
        data = {
            "product_name": name,
            "product_category": cat,
            "product_description": desc,
            "brand_name": (request.brand_name or "Generic").strip(),
        }
        fields_set = {"product_name", "product_category", "product_description", "brand_name"}

    aud = request.target_audience or {}
    if request.target_customer_age or aud.get("age_range") or aud.get("target_customer_age"):
        data["target_customer_age"] = request.target_customer_age or aud.get("target_customer_age") or aud.get("age_range")
    if request.target_customer_gender or aud.get("gender") or aud.get("target_customer_gender"):
        data["target_customer_gender"] = request.target_customer_gender or aud.get("target_customer_gender") or aud.get("gender")
    if request.target_location or aud.get("location") or aud.get("target_location"):
        data["target_location"] = request.target_location or aud.get("target_location") or aud.get("location")
    if request.target_customer_interests is not None or aud.get("interests") or aud.get("target_customer_interests"):
        data["target_customer_interests"] = (
            request.target_customer_interests
            if request.target_customer_interests is not None
            else (aud.get("target_customer_interests") or aud.get("interests") or [])
        )
    if request.marketing_budget is not None:
        data["marketing_budget"] = request.marketing_budget
        fields_set.add("marketing_budget")

    prod_model = ProductInput(**data)
    prod_model.__pydantic_fields_set__.update(fields_set)
    return prod_model


@router.post("/optimize-campaign", summary="Intelligent Multi-Influencer Campaign Optimizer")
def optimize_campaign_endpoint(request: CampaignOptimizeAPIRequest):
    """
    Selects the optimal, budget-constrained multi-influencer campaign combination with
    automatic budget allocation, tier diversity, Trust Radar warnings, and alternatives.
    """
    prod_model = _resolve_optimize_product(request)
    prod_dict, nlp_analysis = _prepare_enriched_product(prod_model)
    budget = request.marketing_budget if request.marketing_budget is not None else prod_dict.get("marketing_budget")

    try:
        plan = optimizer.optimize_campaign(
            product_profile=prod_dict,
            marketing_budget=budget,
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
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    plan["product_nlp_summary"] = {
        "primary_influencer_niche": nlp_analysis["primary_influencer_niche"],
        "related_niches": nlp_analysis["related_niches"],
        "extracted_keywords": nlp_analysis["extracted_keywords"],
        "semantic_matching_available": engine.semantic_matcher.available,
        "semantic_model_status": engine.semantic_matcher.status,
    }
    return plan
