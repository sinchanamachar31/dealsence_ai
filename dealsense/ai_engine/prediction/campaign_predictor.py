from typing import Dict, Any, Optional

from ai_engine.recommendation.audience_matcher import evaluate_budget_fit
from backend.services.feature_adapter import nonnegative_number


class CampaignPerformancePredictor:
    """
    Campaign performance estimation module.
    
    Adheres strictly to project governance:
    - Never fabricates post-campaign conversion or ROI numbers without real ground truth.
    - Provides a clearly labeled experimental baseline based on follower tier and engagement rate.
    - Explicitly documents data limitations and what additional tracking is needed for true ROI modeling.
    """

    # Industry benchmarks for Instagram feed & story reach ratios by follower tier:
    # Nano: 25% - 40% organic impression reach
    # Micro: 15% - 28% organic impression reach
    # Macro: 8% - 16% organic impression reach
    # Mega: 4% - 9% organic impression reach
    TIER_REACH_RATIOS = {
        "nano": (0.25, 0.40),
        "micro": (0.15, 0.28),
        "macro": (0.08, 0.16),
        "mega": (0.04, 0.09)
    }

    # Industry benchmark Instagram sticker/bio click-through rates (CTR): ~1.0% to 1.8%
    BENCHMARK_CTR = (0.008, 0.018)

    def predict_campaign_performance(
        self,
        influencer: Dict[str, Any],
        campaign_budget: Optional[float] = None
    ) -> Dict[str, Any]:
        followers = nonnegative_number(influencer.get("followers"))
        tier = influencer.get("follower_tier")
        er = nonnegative_number(influencer.get("engagement_rate"))
        reach_ratios = self.TIER_REACH_RATIOS.get(tier)
        est_min_reach = est_max_reach = est_min_clicks = est_max_clicks = None
        est_min_engagements = est_max_engagements = None
        if followers is not None and reach_ratios is not None:
            est_min_reach = int(followers * reach_ratios[0])
            est_max_reach = int(followers * reach_ratios[1])
            est_min_clicks = int(est_min_reach * self.BENCHMARK_CTR[0])
            est_max_clicks = int(est_max_reach * self.BENCHMARK_CTR[1])
        if followers is not None and er is not None:
            est_interactions = followers * er / 100.0
            est_min_engagements = int(est_interactions * 0.85)
            est_max_engagements = int(est_interactions * 1.25)

        price = evaluate_budget_fit({"budget": campaign_budget, "budget_currency": "INR"}, influencer)
        cost = price["fee"] if price["fee_currency"] == "INR" else None
        est_cpm = None
        cpm_assessment = "Comparable price and estimated reach required"
        if cost is not None and est_max_reach:
            avg_reach = (est_min_reach + est_max_reach) / 2.0
            est_cpm = round(cost / avg_reach * 1000.0, 2)
            cpm_assessment = f"INR {est_cpm:,.2f} per 1,000 estimated impressions ({price['basis']})"

        return {
            "influencer_id": influencer.get("influencer_id"),
            "instagram_handle": influencer.get("instagram_handle"),
            "prediction_type": "EXPERIMENTAL_HEURISTIC_ESTIMATE",
            "historical_campaign_data_status": "UNAVAILABLE_IN_PUBLIC_DATASET",
            "estimated_metrics": {
                "organic_reach_range": {
                    "min": est_min_reach,
                    "max": est_max_reach,
                    "basis": "Follower-tier reach heuristic" if est_max_reach is not None else "Follower count or tier unavailable"
                },
                "total_interactions_range": {
                    "min": est_min_engagements,
                    "max": est_max_engagements,
                    "basis": f"Profile engagement rate ({er}%)" if er is not None else "Engagement rate unavailable"
                },
                "link_clicks_range": {
                    "min": est_min_clicks,
                    "max": est_max_clicks,
                    "basis": "Industry standard Instagram click-through rate (0.8% - 1.8%)"
                },
                "estimated_cpm": est_cpm,
                "cpm_assessment": cpm_assessment
            },
            "conversion_and_roi_statement": {
                "direct_conversions": "CANNOT_ACCURATELY_PREDICT",
                "campaign_roi": "CANNOT_ACCURATELY_PREDICT",
                "reason": (
                    "Sales conversion rates and financial ROI depend heavily on landing page conversion rate, "
                    "product pricing, and checkout friction. Meta/Instagram Graph API strictly prohibits public access "
                    "to private post-campaign conversion data."
                ),
                "data_required_for_supervised_roi_model": [
                    "UTM tracking link click & bounce logs",
                    "E-commerce pixel conversion events (Add to Cart, Purchase)",
                    "Post-campaign affiliate coupon redemption records",
                    "Historical seller gross margin & customer acquisition cost (CAC)"
                ]
            }
        }
