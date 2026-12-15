"""Focused coverage for the public AI feature and recommendation paths."""

import json
from datetime import datetime, timezone

import pytest

from ai_engine.integration.instagram_adapter import adapt_instagram_creator, build_combined_creator_pool
from ai_engine.intelligence.audience_quality_analyzer import analyze_audience_quality
from ai_engine.prediction.campaign_predictor import CampaignPerformancePredictor
from ai_engine.recommendation.audience_matcher import evaluate_budget_fit, evaluate_observed_audience_fit
from ai_engine.recommendation.matching_engine import SmartMatchingEngine
from ai_engine.recommendation.campaign_optimizer import CampaignOptimizer
from backend.services.feature_adapter import adapt_db_creator_features, classify_freshness, normalize_engagement_rate_pct
from backend.services.instagram_ai_bridge import get_performance_model


PRODUCT = {
    "product_name": "Running shoes",
    "product_category": "Fitness & Health",
    "product_description": "Training shoes for runners",
    "budget": 0,
}
OBSERVED = {"available": True, "observed": True, "status": "observed"}


@pytest.mark.parametrize(
    ("basis", "price", "currency", "status", "eligible"),
    [
        ("quoted", 0, "INR", "exact", True),
        ("quoted", 1, "INR", "over", False),
        ("quoted", -1, "INR", "invalid", False),
        ("quoted", float("inf"), "INR", "invalid", False),
        ("quoted", "unknown", "INR", "invalid", False),
        ("quoted", 0, "USD", "currency_mismatch", False),
        ("estimated", 0, "INR", "exact", False),
        ("estimated", 0, None, "currency_unavailable", False),
        ("missing", None, None, "missing", False),
    ],
)
def test_budget_contract(basis, price, currency, status, eligible):
    profile = {
        "recommended_fee": price if basis == "quoted" else None,
        "estimated_collaboration_price": price if basis == "estimated" else None,
        "quoted_fee_status": basis,
        "fee_currency": currency,
    }
    evidence = evaluate_budget_fit(PRODUCT, profile)
    assert evidence["status"] == status
    assert evidence["strict_eligible"] is eligible


def test_adapter_rejects_foreign_listing_and_keeps_private_observations_out():
    raw = {
        "id": 5, "handle": "stable", "is_active": True, "is_demo_creator": "false",
        "engagement_rate": 0.008, "follower_count": False, "verified": "true",
        "created_at": "2026-12-09", "audience_interests": "Running",
        "grant_id": "private-grant", "authorized_observations": [{"body": "private-text"}],
    }
    listing = {"sim_creator_id": 6, "available_for_promo": True, "promotion_status": "available",
               "currency": "INR", "recommended_fee": 90}
    assert adapt_db_creator_features(raw, promotion_listing=listing).estimated_fee is None
    listing["sim_creator_id"] = 5
    typed = adapt_db_creator_features(raw, promotion_listing=listing)
    assert typed.estimated_fee == 90 and typed.recommended_fee is None
    assert typed.quoted_fee_status == "estimated"
    assert typed.feature_fields["estimated_collaboration_price"].status == "estimated"
    assert not typed.feature_fields["recommended_fee"].available
    record = adapt_instagram_creator(raw, [dict(media_type="video", likes=0, views="bad", comments_count=0)])
    assert record["influencer_id"] == "ig_sim_5"
    assert record["followers"] is None and record["verified"] is None and not record["is_demo_creator"]
    assert record["engagement_rate"] == 0.8
    assert record["photo_count"] == 0 and record["comment_count"] == 0
    assert record["average_views"] is None and record["latest_content_at"] is None
    assert not record["feature_fields"]["audience_interests"]["observed"]
    serialized = json.dumps(record)
    assert "private-grant" not in serialized and "private-text" not in serialized
    assert normalize_engagement_rate_pct(0.8, unit="percent") == 0.8


def test_timezones_and_archived_pool_paths():
    status, timestamp = classify_freshness(
        "2026-12-08T11:00:00+05:30", now=datetime(2026, 12, 8, 6, tzinfo=timezone.utc),
    )
    assert status == "fresh" and timestamp == "2026-12-08T05:30:00"
    assert adapt_instagram_creator({"id": 5, "handle": "archived", "is_active": "false"}) is None
    assert adapt_instagram_creator({"id": "bad", "is_active": True}) is None
    assert adapt_instagram_creator({"id": 5, "handle": "unknown"}) is None
    active = adapt_instagram_creator({"id": 5, "handle": "active", "is_active": True})
    assert build_combined_creator_pool([dict(active, eligible=False), active], [])["combined_count"] == 1


def test_observed_targeting_uses_partial_age_and_exact_location_and_tags():
    creator = {
        "audience_age": {"18-24": 70, "25-34": 30},
        "audience_gender_distribution": {"female": 100},
        "audience_location": {"Delhi, India": 70, "Mumbai, India": 30},
        "audience_interests": "trail running",
    }
    creator["feature_fields"] = {key: OBSERVED for key in creator}
    target = dict(PRODUCT, target_customer_age="22–24", target_customer_gender="male",
                  target_location="Chennai, India", target_customer_interests=["trail running", "running shoes"])
    score, fit = evaluate_observed_audience_fit(target, creator, baseline_score=12)
    assert fit["dimension_scores"] == {"age": 30, "interests": 50, "location": 0}
    assert fit["missing_fields"] == ["gender"] and fit["coverage"] == 0.75
    assert round(score, 2) == 26.67
    assert evaluate_observed_audience_fit(PRODUCT, creator, baseline_score=12)[0] == 12
    creator["feature_fields"] = {}
    assert evaluate_observed_audience_fit(target, creator, baseline_score=12)[1]["mode"] == "category_reach"


def test_observed_quality_ignores_seeded_fields_and_missing_anomaly():
    profile = {
        "audience_age": {"18-24": 45},
        "audience_interests": "Running",
        "fake_followers_pct": 105,
        "average_views": 200,
        "feature_fields": {"audience_age": OBSERVED, "fake_followers_pct": OBSERVED},
    }
    quality = analyze_audience_quality(profile, observed_only=True)
    assert quality["scores"]["overall_audience_quality"] is None
    assert quality["signal_breakdown"]["likes_comments_views"]["view_to_like_ratio"] is None
    assert quality["complementary_context"]["anomaly_risk_score"] is None
    assert quality["quality_band"].startswith("Insufficient Data")


def test_production_engine_uses_targeting_budget_and_cache_inputs(tmp_path):
    path = tmp_path / "empty.json"
    path.write_text("[]", encoding="utf-8")
    engine = SmartMatchingEngine(dataset_path=str(path), embedding_cache_path=None, enable_semantic=False)
    record = adapt_instagram_creator({"id": 5, "handle": "runner", "is_active": True,
                                       "niche": "Fitness", "bio": "Running shoes",
                                       "audience_age": {"18-24": 100}, "follower_count": 9000})
    product = dict(PRODUCT, target_customer_age="18-24")
    options = {"product_profile": product, "candidate_source": "instagram_backend",
               "matching_mode": "tfidf", "top_k": 5}
    original = engine.recommend(**options, external_candidates=[record])[0]
    assert original["audience_fit"]["mode"] == "category_reach"
    assert original["estimated_collaboration_cost"] is None
    assert "cost above campaign budget" not in original["reason"]
    assert engine.recommend(**options, external_candidates=[record], strict_budget=True) == []
    updated = dict(record, feature_fields={**record["feature_fields"], "audience_age": OBSERVED},
                   recommended_fee=0, fee_currency="INR", quoted_fee_status="quoted")
    result = engine.recommend(**options, external_candidates=[updated], strict_budget=True)[0]
    assert result["audience_fit"]["dimension_scores"] == {"age": 100}
    assert result["estimated_collaboration_cost"] == 0
    assert "match_autopsy" in result and "trust_radar" in result
    assert result["audience_quality"]["scoring_mode"] == "observed_only"
    assert engine.semantic_matcher.model is None

    optimizer = CampaignOptimizer(matching_engine=engine)
    campaign_options = dict(product_profile=product, matching_mode="tfidf", preferred_influencer_count=1,
                            candidate_source="instagram_backend", include_alternatives=False)
    unknown = optimizer.optimize_campaign(**campaign_options, external_candidates=[record])
    assert unknown["status"] == "no_feasible_combination"

    quoted = dict(updated, engagement_rate=3.0)
    free = optimizer.optimize_campaign(**campaign_options, external_candidates=[quoted])
    assert free["status"] == "optimized"
    assert free["total_allocated_budget"] == 0.0 and free["selected_count"] == 1


def test_prediction_unavailable_never_becomes_zero():
    model = get_performance_model()
    assert not model.available and model.predict_score({}) is None
    metrics = CampaignPerformancePredictor().predict_campaign_performance({})["estimated_metrics"]
    assert metrics["organic_reach_range"]["min"] is None
    assert metrics["estimated_cpm"] is None
