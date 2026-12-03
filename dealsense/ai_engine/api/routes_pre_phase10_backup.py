import os
import sys
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, Body
from pydantic import BaseModel, Field

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ai_engine.recommendation.matching_engine import SmartMatchingEngine
from ai_engine.recommendation.explainability import compare_two_influencers
from ai_engine.intelligence.product_analyzer import analyze_product_requirements
from ai_engine.intelligence.influencer_analyzer import analyze_influencer_profile
from ai_engine.preprocessing.product_preprocessing import preprocess_product_input
from ai_engine.prediction.campaign_predictor import CampaignPerformancePredictor
from ai_engine.models.influencer_model import InfluencerPerformanceModel
from src.schemas import (
    ProductInput,
    RecommendationWeights,
    ProductAnalysisResponse
)

router = APIRouter()

# Initialize core engine components
engine = SmartMatchingEngine(
    dataset_path="ai_engine/datasets/processed/unified_influencers.json",
    nlp_model_path="ai_engine/artifacts/nlp_vectorizer.joblib"
)
predictor = CampaignPerformancePredictor()
perf_model = InfluencerPerformanceModel(
    model_path="ai_engine/artifacts/score_predictor.joblib",
    scaler_path="ai_engine/artifacts/scaler.joblib"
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


class CompareInfluencersRequest(BaseModel):
    influencer_id_a: str = Field(..., example="inf_1001")
    influencer_id_b: str = Field(..., example="inf_1002")
    product: ProductInput


class PredictCampaignRequest(BaseModel):
    influencer_id: Optional[str] = Field(None, example="inf_1001")
    influencer_profile: Optional[Dict[str, Any]] = None
    campaign_budget: Optional[float] = Field(50000.0, example=50000.0)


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
            "POST /recommend-influencers",
            "POST /compare-influencers",
            "POST /predict-campaign",
            "GET /health"
        ]
    }


@router.post("/analyze-product", summary="Product Intelligence Analysis")
def analyze_product_endpoint(product: ProductInput):
    """
    Extracts NLP keywords, detects target niches, and recommends optimal creator tiers.
    """
    analysis = analyze_product_requirements(product.model_dump())
    return analysis


@router.post("/analyze-influencer", summary="Influencer Intelligence Analysis")
def analyze_influencer_endpoint(payload: Dict[str, Any] = Body(...)):
    """
    Analyzes creator engagement health, quality score, and estimated rate card.
    """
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
        target_inf = payload

    analysis = analyze_influencer_profile(target_inf)
    predicted_perf = perf_model.predict_score(target_inf)
    analysis["predicted_performance_score"] = predicted_perf
    return analysis


@router.post("/recommend-influencers", summary="Smart Influencer Recommendation Engine")
def recommend_influencers_endpoint(request: RecommendationAPIRequest):
    """
    Ranks and recommends top influencers for product sellers using the 5-factor hybrid engine.
    """
    prod_dict = request.product.model_dump()
    if not prod_dict.get("cleaned_search_text"):
        prod_dict["cleaned_search_text"] = preprocess_product_input(prod_dict)["cleaned_search_text"]
    weights_dict = request.weights.model_dump() if request.weights else None

    try:
        recs = engine.recommend(
            product_profile=prod_dict,
            weights=weights_dict,
            top_k=request.top_k,
            strict_budget=request.strict_budget,
            preferred_tier=request.preferred_influencer_type or request.product.preferred_influencer_type,
            min_confidence=request.min_confidence
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "product": request.product.product_name,
        "brand": request.product.brand_name,
        "category": request.product.product_category,
        "total_evaluated": len(engine.influencers),
        "recommendations_count": len(recs),
        "recommendations": recs
    }


@router.post("/compare-influencers", summary="Head-to-Head Influencer Comparison")
def compare_influencers_endpoint(request: CompareInfluencersRequest):
    """
    Compares two influencers side-by-side for a specific product campaign.
    """
    prod_dict = request.product.model_dump()
    if not prod_dict.get("cleaned_search_text"):
        prod_dict["cleaned_search_text"] = preprocess_product_input(prod_dict)["cleaned_search_text"]

    inf_a = next((i for i in engine.influencers if i.get("influencer_id") == request.influencer_id_a), None)
    inf_b = next((i for i in engine.influencers if i.get("influencer_id") == request.influencer_id_b), None)

    if not inf_a or not inf_b:
        raise HTTPException(status_code=404, detail="One or both influencer IDs not found in dataset.")

    # Evaluate both using full recommendation pipeline
    try:
        recs_all = engine.recommend(product_profile=prod_dict, top_k=len(engine.influencers))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    eval_a = next((r for r in recs_all if r["influencer_id"] == request.influencer_id_a), None)
    eval_b = next((r for r in recs_all if r["influencer_id"] == request.influencer_id_b), None)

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
