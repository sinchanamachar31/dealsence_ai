from typing import List, Dict, Any, Optional
from ai_engine.recommendation.matching_engine import SmartMatchingEngine
from ai_engine.intelligence.influencer_analyzer import analyze_influencer_profile


class RankingEngine:
    def __init__(self, matching_engine: Optional[SmartMatchingEngine] = None):
        self.matching_engine = matching_engine or SmartMatchingEngine()

    def rank_top_5_and_10(
        self,
        product_profile: Dict[str, Any],
        weights: Optional[Dict[str, float]] = None,
        strict_budget: bool = False,
        preferred_tier: Optional[str] = "any"
    ) -> Dict[str, Any]:
        """
        Generates both Top 5 and Top 10 recommendations as specified in Feature 3.
        """
        top_10 = self.matching_engine.recommend(
            product_profile=product_profile,
            weights=weights,
            top_k=10,
            strict_budget=strict_budget,
            preferred_tier=preferred_tier
        )
        top_5 = top_10[:5]

        return {
            "top_5_recommendations": top_5,
            "top_10_recommendations": top_10,
            "total_evaluated": len(self.matching_engine.influencers)
        }

    def rank_by_category(
        self,
        category: str,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Ranks top influencers within a specific product category by organic quality score
        (computed from engagement health, authenticity, track record, and completeness)
        rather than the synthetic proxy label `influencer_performance_score`.
        """
        category_clean = category.strip().lower()
        scored = []
        for inf in self.matching_engine.influencers:
            if category_clean in inf.get("content_niche", "").lower():
                analysis = analyze_influencer_profile(inf)
                scored.append({
                    **inf,
                    "influencer_quality_score": analysis["influencer_quality_score"],
                })
        scored.sort(key=lambda x: x["influencer_quality_score"], reverse=True)
        return scored[:limit]
