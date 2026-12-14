"""Phase 16 tests for the Influencer Performance Intelligence Module."""

import unittest

from ai_engine.integration.instagram_adapter import adapt_instagram_creator
from ai_engine.intelligence.performance_intelligence import (
    DEFAULT_PERFORMANCE_WEIGHTS,
    analyze_influencer_performance_intelligence,
)
from ai_engine.recommendation.matching_engine import SmartMatchingEngine


class TestPerformanceIntelligenceUnit(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = SmartMatchingEngine(enable_semantic=True)
        cls.engine.load_dataset()

    def _base_product(self) -> dict:
        return {
            "product_name": "Hydrating Ceramide Barrier Serum",
            "product_category": "Beauty & Skincare",
            "product_description": "Gentle ceramide hydration serum for sensitive skincare routines.",
            "target_audience_age": "18-34",
            "target_audience_gender": "Female",
            "target_location": "India",
            "marketing_budget": 45000.0,
        }

    def test_high_vs_low_engagement_rate_with_cohort_normalization(self) -> None:
        high_er = {
            "influencer_id": "SYN_HIGH_ER",
            "instagram_handle": "@high_er_creator",
            "content_niche": "Beauty & Skincare",
            "canonical_niche": "Beauty",
            "follower_tier": "micro",
            "followers": 40000,
            "average_likes": 2200,
            "average_comments": 200,  # (2400/40000)*100 = 6.0%
            "engagement_rate": 2.0,  # deliberately stale reported ER to confirm calculated ER wins
            "average_views": 18000,
            "fake_followers_pct": 2.5,
            "audience_age": {"18-24": 45, "25-34": 40, "35-44": 15},
            "audience_gender_distribution": {"female": 82, "male": 16, "other": 2},
            "audience_location": {"India": 85, "UAE": 15},
            "estimated_collaboration_price": 18000.0,
            "candidate_source": "custom",
        }
        low_er = {
            **high_er,
            "influencer_id": "SYN_LOW_ER",
            "instagram_handle": "@low_er_creator",
            "average_likes": 180,
            "average_comments": 20,  # (200/40000)*100 = 0.5%
            "engagement_rate": 0.5,
        }
        res_high = analyze_influencer_performance_intelligence(
            high_er, matching_engine=self.engine, cohort_influencers=self.engine.influencers
        )
        res_low = analyze_influencer_performance_intelligence(
            low_er, matching_engine=self.engine, cohort_influencers=self.engine.influencers
        )

        he_high = res_high["metrics"]["historical_engagement"]
        he_low = res_low["metrics"]["historical_engagement"]
        self.assertEqual(he_high["calculated_engagement_rate"], 6.0)
        self.assertEqual(he_high["reported_engagement_rate"], 2.0)
        self.assertEqual(he_high["effective_engagement_rate"], 6.0)
        self.assertGreater(he_high["score"], he_low["score"])
        self.assertGreater(he_high["cohort_percentile"], he_low["cohort_percentile"])
        self.assertEqual(he_high["cohort_scope"], "niche_and_follower_tier")

    def test_missing_views_fallback_never_equates_followers_to_reach(self) -> None:
        with_views = {
            "influencer_id": "CREATOR_VIEWS",
            "instagram_handle": "@has_views",
            "content_niche": "Technology",
            "follower_tier": "micro",
            "followers": 50000,
            "average_likes": 1500,
            "average_comments": 100,
            "average_views": 18000,
            "candidate_source": "custom",
        }
        without_views = {
            **with_views,
            "influencer_id": "CREATOR_NO_VIEWS",
            "instagram_handle": "@no_views",
            "average_views": None,
        }
        r_with = analyze_influencer_performance_intelligence(with_views)
        r_without = analyze_influencer_performance_intelligence(without_views)

        reach_obs = r_with["metrics"]["estimated_reach"]
        reach_fb = r_without["metrics"]["estimated_reach"]
        self.assertEqual(reach_obs["reach_method"], "observed_historical_views")
        self.assertEqual(reach_obs["estimated_reach_midpoint"], 18000)

        self.assertEqual(reach_fb["reach_method"], "tier_benchmark_fallback")
        self.assertFalse(reach_fb["followers_equated_to_reach"])
        self.assertLess(reach_fb["estimated_reach_midpoint"], 50000)
        # Micro tier ratio is 15%-28% of 50,000 => [7500, 14000], midpoint 10750
        self.assertEqual(reach_fb["estimated_reach_range"], {"min": 7500, "max": 14000})
        self.assertEqual(reach_fb["estimated_reach_midpoint"], 10750)
        self.assertLess(
            r_without["metrics"]["confidence_and_data_quality"]["confidence_score"],
            r_with["metrics"]["confidence_and_data_quality"]["confidence_score"],
        )

    def test_missing_demographics_lowers_confidence_without_fraud_accusation(self) -> None:
        sparse_creator = {
            "influencer_id": "SPARSE_DEMO",
            "instagram_handle": "@missing_demo",
            "content_niche": "Beauty",
            "follower_tier": "nano",
            "followers": 8000,
            "average_likes": 320,
            "average_comments": 24,
            "average_views": None,
            "audience_age": None,
            "audience_gender_distribution": None,
            "audience_location": None,
            "fake_followers_pct": None,
        }
        res = analyze_influencer_performance_intelligence(sparse_creator)
        aq = res["metrics"]["audience_quality"]
        dq = res["metrics"]["confidence_and_data_quality"]
        self.assertFalse(aq["missing_data_treated_as_fraud"])
        self.assertIn("audience_age", aq["unknown_signals"])
        self.assertIn("audience_gender_distribution", aq["unknown_signals"])
        self.assertIn("audience_location", aq["unknown_signals"])
        self.assertEqual(res["trust_radar_context"]["anomaly_status"], "Normal Pattern")
        self.assertLess(dq["confidence_score"], 75.0)
        self.assertTrue(dq["confidence_independent_from_fraud_risk"])

    def test_insufficient_posts_excludes_consistency_and_renormalizes_weights(self) -> None:
        one_post_creator = {
            "influencer_id": "ONE_POST",
            "instagram_handle": "@one_post",
            "content_niche": "Beauty",
            "follower_tier": "micro",
            "followers": 25000,
            "average_likes": 700,
            "average_comments": 45,
            "average_views": 6000,
            "post_history": [{"likes": 700, "comments_count": 45, "views": 6000}],
        }
        consistent_creator = {
            **one_post_creator,
            "influencer_id": "CONSISTENT_POSTS",
            "instagram_handle": "@consistent_posts",
            "post_history": [
                {"likes": 700, "comments_count": 44, "views": 6000},
                {"likes": 715, "comments_count": 46, "views": 6200},
                {"likes": 690, "comments_count": 45, "views": 5900},
                {"likes": 705, "comments_count": 45, "views": 6100},
            ],
        }
        volatile_creator = {
            **one_post_creator,
            "influencer_id": "VOLATILE_POSTS",
            "instagram_handle": "@volatile_posts",
            "post_history": [
                {"likes": 120, "comments_count": 5, "views": 1200},
                {"likes": 2500, "comments_count": 180, "views": 22000},
                {"likes": 95, "comments_count": 4, "views": 900},
                {"likes": 1900, "comments_count": 120, "views": 18000},
            ],
        }

        res_one = analyze_influencer_performance_intelligence(one_post_creator)
        res_cons = analyze_influencer_performance_intelligence(consistent_creator)
        res_vol = analyze_influencer_performance_intelligence(volatile_creator)

        self.assertIsNone(res_one["metrics"]["consistency"]["score"])
        self.assertEqual(res_one["metrics"]["consistency"]["status"], "insufficient_post_history")
        self.assertIn("consistency", res_one["excluded_components"])
        self.assertIn("content_relevance", res_one["excluded_components"])
        self.assertAlmostEqual(sum(res_one["weights_used"].values()), 1.0, places=3)

        self.assertIsNotNone(res_cons["metrics"]["consistency"]["score"])
        self.assertIsNotNone(res_vol["metrics"]["consistency"]["score"])
        self.assertGreater(
            res_cons["metrics"]["consistency"]["score"],
            res_vol["metrics"]["consistency"]["score"],
        )

    def test_high_relevance_low_er_vs_high_er_low_relevance(self) -> None:
        product = self._base_product()
        high_rel_low_er = {
            "influencer_id": "HIGH_REL_LOW_ER",
            "instagram_handle": "@skin_science_niche",
            "content_niche": "Beauty & Skincare",
            "canonical_niche": "Beauty",
            "bio": "Ceramide barrier skincare routines, cleanser tests, sensitive hydration.",
            "content_text": "Ceramide serum, barrier repair moisturizer, dermatologist skincare.",
            "follower_tier": "micro",
            "followers": 35000,
            "average_likes": 150,
            "average_comments": 15,  # 0.47% ER
            "average_views": 5000,
            "candidate_source": "instagram_backend",
        }
        high_er_low_rel = {
            "influencer_id": "HIGH_ER_LOW_REL",
            "instagram_handle": "@gpu_pc_builds",
            "content_niche": "Technology & Gadgets",
            "canonical_niche": "Technology",
            "bio": "Mechanical keyboards, GPU benchmarks, PC workstation teardowns.",
            "content_text": "RTX gaming laptop benchmarks, USB-C hub teardown, SSD comparison.",
            "follower_tier": "micro",
            "followers": 35000,
            "average_likes": 2200,
            "average_comments": 180,  # 6.8% ER
            "average_views": 19000,
            "candidate_source": "instagram_backend",
        }

        res_rel = analyze_influencer_performance_intelligence(
            high_rel_low_er, product=product, matching_engine=self.engine
        )
        res_er = analyze_influencer_performance_intelligence(
            high_er_low_rel, product=product, matching_engine=self.engine
        )

        self.assertGreater(
            res_rel["component_scores"]["content_relevance_score"],
            res_er["component_scores"]["content_relevance_score"],
        )
        self.assertGreater(
            res_er["component_scores"]["historical_engagement_score"],
            res_rel["component_scores"]["historical_engagement_score"],
        )

    def test_roi_missing_inputs_and_forbidden_score_weight(self) -> None:
        creator = dict(self.engine.influencers[0])
        res_missing_aov = analyze_influencer_performance_intelligence(
            creator,
            matching_engine=self.engine,
            roi_assumptions={"ctr": 0.015, "conversion_rate": 0.025, "profit_margin": 0.35},
            campaign_cost=15000.0,
        )
        roi = res_missing_aov["metrics"]["estimated_campaign_roi"]
        self.assertEqual(roi["status"], "insufficient_data")
        self.assertEqual(roi["roi_type"], "scenario_based_roi")
        self.assertFalse(roi["is_actual_roi"])
        self.assertFalse(roi["included_in_overall_score"])
        self.assertIn("average_order_value (> 0)", roi["missing_inputs"])

        res_zero_cost = analyze_influencer_performance_intelligence(
            creator,
            roi_assumptions={"average_order_value": 1200.0},
            campaign_cost=0.0,
        )
        self.assertEqual(res_zero_cost["metrics"]["estimated_campaign_roi"]["status"], "insufficient_data")
        self.assertIn(
            "campaign_cost (> 0)",
            res_zero_cost["metrics"]["estimated_campaign_roi"]["missing_inputs"],
        )

        with self.assertRaises(ValueError):
            analyze_influencer_performance_intelligence(creator, campaign_cost=-100.0)
        with self.assertRaises(ValueError):
            analyze_influencer_performance_intelligence(creator, weights={"estimated_roi": 0.2})
        with self.assertRaises(ValueError):
            analyze_influencer_performance_intelligence(creator, weights={"expected_interactions": 0.2})

        res_valid_roi = analyze_influencer_performance_intelligence(
            creator,
            matching_engine=self.engine,
            roi_assumptions={
                "ctr": 0.015,
                "conversion_rate": 0.03,
                "average_order_value": 1500.0,
                "profit_margin": 0.40,
            },
            campaign_cost=12000.0,
        )
        valid_roi = res_valid_roi["metrics"]["estimated_campaign_roi"]
        self.assertEqual(valid_roi["status"], "scenario_estimated")
        self.assertEqual(valid_roi["roi_type"], "scenario_based_roi")
        self.assertIsInstance(valid_roi["estimated_roi_pct"], float)
        self.assertNotIn("estimated_campaign_roi", res_valid_roi["weights_used"])
        self.assertNotIn("expected_interactions", res_valid_roi["weights_used"])
        self.assertEqual(set(DEFAULT_PERFORMANCE_WEIGHTS.keys()) - set(res_valid_roi["excluded_components"].keys()), set(res_valid_roi["weights_used"].keys()))

    def test_synthetic_and_adapted_instagram_deterministic_repeatability(self) -> None:
        syn_creator = dict(self.engine.influencers[0])
        ig_adapted = adapt_instagram_creator(
            {
                "id": 901,
                "handle": "@adapted_ig_test",
                "display_name": "Adapted Test",
                "niche": "Clean Skincare & Beauty",
                "bio": "Gentle serum routines and SPF protection.",
                "follower_count": 32000,
                "engagement_rate": 0.03,
                "is_demo_creator": True,
                "audience_age": {"18-24": 40, "25-34": 45, "35-44": 15},
                "audience_gender_distribution": {"female": 80, "male": 18, "other": 2},
                "audience_location": {"India": 90, "UAE": 10},
            },
            contents=[
                {"likes": 1200, "comments_count": 60, "views": 14000, "caption": "Ceramide serum review"},
                {"likes": 1250, "comments_count": 58, "views": 14500, "caption": "Sensitive barrier routine"},
                {"likes": 1180, "comments_count": 62, "views": 13800, "caption": "SPF sunscreen wear test"},
            ],
        )
        self.assertEqual(len(ig_adapted["post_history"]), 3)

        product = self._base_product()
        syn_1 = analyze_influencer_performance_intelligence(
            syn_creator, product=product, matching_engine=self.engine
        )
        syn_2 = analyze_influencer_performance_intelligence(
            syn_creator, product=product, matching_engine=self.engine
        )
        self.assertEqual(syn_1, syn_2)
        self.assertIsNotNone(syn_1["metrics"]["consistency"]["score"])
        self.assertEqual(syn_1["metrics"]["consistency"]["post_count_evaluated"], 10)
        self.assertEqual(
            syn_1["metrics"]["consistency"]["post_history_source"],
            "synthetic_post_history_v1",
        )
        self.assertEqual(syn_1["data_source_type"].lower(), "synthetic")

        syn_explicit_empty = analyze_influencer_performance_intelligence(
            {**syn_creator, "post_history": []}, product=product, matching_engine=self.engine
        )
        self.assertIsNone(syn_explicit_empty["metrics"]["consistency"]["score"])
        self.assertEqual(
            syn_explicit_empty["metrics"]["consistency"]["status"],
            "insufficient_post_history",
        )

        ig_1 = analyze_influencer_performance_intelligence(
            ig_adapted, product=product, matching_engine=self.engine
        )
        ig_2 = analyze_influencer_performance_intelligence(
            ig_adapted, product=product, matching_engine=self.engine
        )
        self.assertEqual(ig_1, ig_2)
        self.assertIsNotNone(ig_1["metrics"]["consistency"]["score"])
        self.assertEqual(ig_1["candidate_source"], "instagram_backend")


class TestPerformanceIntelligenceAIEndpoint(unittest.TestCase):
    def test_analyze_performance_endpoint_synthetic_and_errors(self) -> None:
        from fastapi import HTTPException

        from ai_engine.api.routes import analyze_performance_endpoint, engine

        target_id = engine.influencers[0]["influencer_id"]
        data = analyze_performance_endpoint(
            {
                "influencer_id": target_id,
                "product": {
                    "product_name": "Gentle Skincare Cleanser",
                    "product_category": "Beauty & Skincare",
                    "product_description": "Hydrating barrier cleanser for sensitive skin.",
                },
                "roi_assumptions": {"average_order_value": 1000.0},
                "campaign_cost": 15000.0,
            }
        )
        self.assertEqual(data["influencer_id"], target_id)
        self.assertIn("overall_performance_score", data)
        self.assertEqual(len(data["metrics"]), 8)
        self.assertEqual(data["metrics"]["estimated_campaign_roi"]["status"], "scenario_estimated")

        with self.assertRaises(HTTPException) as ctx_bad:
            analyze_performance_endpoint(
                {"influencer_id": target_id, "weights": {"estimated_roi": 0.5}}
            )
        self.assertEqual(ctx_bad.exception.status_code, 400)

        with self.assertRaises(HTTPException) as ctx_missing:
            analyze_performance_endpoint({"influencer_id": "INF_NON_EXISTENT_99999"})
        self.assertEqual(ctx_missing.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
