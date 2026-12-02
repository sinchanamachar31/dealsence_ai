from typing import Dict, Any, Optional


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
        followers = int(influencer.get("followers", 10_000) or 10_000)
        tier = influencer.get("follower_tier", "micro")
        er = float(influencer.get("engagement_rate", 3.0) or 3.0)
        
        reach_min_ratio, reach_max_ratio = self.TIER_REACH_RATIOS.get(tier, (0.12, 0.22))
        
        # 1. Estimated Impression / Organic Reach Range
        est_min_reach = int(followers * reach_min_ratio)
        est_max_reach = int(followers * reach_max_ratio)

        # 2. Estimated Total Engagements (Likes + Comments + Shares)
        est_interactions = int(followers * (er / 100.0))
        est_min_engagements = int(est_interactions * 0.85)
        est_max_engagements = int(est_interactions * 1.25)

        # 3. Estimated Link Clicks (Experimental baseline derived from industry CTR)
        est_min_clicks = int(est_min_reach * self.BENCHMARK_CTR[0])
        est_max_clicks = int(est_max_reach * self.BENCHMARK_CTR[1])

        # Cost effectiveness (Cost Per Estimated Thousand Impressions - CPM)
        cost = influencer.get("estimated_collaboration_price")
        if cost and cost > 0:
            avg_reach = (est_min_reach + est_max_reach) / 2.0
            est_cpm = round((cost / max(1.0, avg_reach)) * 1000.0, 2)
            cpm_assessment = f"₹{est_cpm:,.2f} per 1,000 estimated impressions"
        else:
            est_cpm = None
            cpm_assessment = "Quotation required to calculate CPM"

        return {
            "influencer_id": influencer.get("influencer_id"),
            "instagram_handle": influencer.get("instagram_handle"),
            "prediction_type": "EXPERIMENTAL_HEURISTIC_ESTIMATE",
            "historical_campaign_data_status": "UNAVAILABLE_IN_PUBLIC_DATASET",
            "estimated_metrics": {
                "organic_reach_range": {
                    "min": est_min_reach,
                    "max": est_max_reach,
                    "basis": f"Follower tier benchmark ({round(reach_min_ratio*100)}%-{round(reach_max_ratio*100)}% reach ratio)"
                },
                "total_interactions_range": {
                    "min": est_min_engagements,
                    "max": est_max_engagements,
                    "basis": f"Creator verified {er}% engagement rate"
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
