"""Phase 6 validation & calibration regression tests for Performance Intelligence."""

import math
import unittest

from ai_engine.integration.instagram_adapter import adapt_instagram_creator
from ai_engine.intelligence.performance_intelligence import (
    DEFAULT_PERFORMANCE_WEIGHTS,
    analyze_influencer_performance_intelligence,
)
from ai_engine.intelligence.product_analyzer import analyze_product_requirements
from ai_engine.prediction.campaign_predictor import CampaignPerformancePredictor
from ai_engine.preprocessing.influencer_preprocessing import canonicalize_niche
from ai_engine.recommendation.matching_engine import SmartMatchingEngine


def _enrich_product(raw: dict) -> dict:
    prod = dict(raw)
    nlp = analyze_product_requirements(prod)
    prod["tier_guidance_enabled"] = False
    prod.setdefault("cleaned_search_text", nlp["cleaned_search_text"])
    prod.setdefault("primary_influencer_niche", nlp["primary_influencer_niche"])
    prod.setdefault("extracted_keywords", nlp["extracted_keywords"])
    prod.setdefault("related_niches", nlp["related_niches"])
    prod["campaign_objective"] = nlp["campaign_objective"]
    prod["target_demographics"] = nlp["target_demographics"]
    prod["nlp_target_audience_interests"] = nlp["target_audience_interests"]
    return prod


class TestPhase6PerformanceValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = SmartMatchingEngine(enable_semantic=True)
        cls.engine.load_dataset()

    def test_six_category_content_relevance_and_matched_keywords(self) -> None:
        category_specs = [
            (
                "Beauty & Skincare",
                {
                    "product_name": "BarrierGlow Ceramide Hydration Serum",
                    "product_category": "Beauty & Skincare",
                    "product_description": "Gentle ceramide facial serum and SPF skincare moisturizer.",
                },
                {"beauty & skincare"},
                {"technology & gadgets", "finance & investing", "gaming & esports", "home & interior"},
            ),
            (
                "Technology",
                {
                    "product_name": "ProDesk GaN 100W USB-C Charger & SSD Dock",
                    "product_category": "Technology & Gadgets",
                    "product_description": "Fast charging USB-C laptop dock and developer gadgets.",
                },
                {"technology & gadgets"},
                {"beauty & skincare", "food & culinary", "fashion & lifestyle", "parenting & family"},
            ),
            (
                "Fitness",
                {
                    "product_name": "CoreStrength Resistance Band & Whey Recovery Kit",
                    "product_category": "Fitness & Health",
                    "product_description": "Home strength workout bands and protein nutrition supplement.",
                },
                {"fitness & health"},
                {"technology & gadgets", "gaming & esports", "finance & investing", "home & interior"},
            ),
            (
                "Food",
                {
                    "product_name": "Wholesome Millet Granola & High-Protein Breakfast Mix",
                    "product_category": "Food & Culinary",
                    "product_description": "Clean-ingredient healthy snack recipes and nutritious breakfast bowls.",
                },
                {"food & culinary"},
                {"technology & gadgets", "gaming & esports", "beauty & skincare", "fashion & lifestyle"},
            ),
            (
                "Fashion",
                {
                    "product_name": "LinenBlend Everyday Kurtis & Streetwear Capsule",
                    "product_category": "Fashion & Lifestyle",
                    "product_description": "Breathable summer streetwear outfits and everyday wardrobe apparel.",
                },
                {"fashion & lifestyle"},
                {"technology & gadgets", "finance & investing", "gaming & esports", "fitness & health"},
            ),
            (
                "Home & Interior",
                {
                    "product_name": "EcoWeave Bamboo Storage Basket & Warm Table Lamp",
                    "product_category": "Home & Interior",
                    "product_description": "Minimalist sustainable home decor organizers and apartment interior styling.",
                },
                {"home & interior"},
                {"gaming & esports", "fitness & health", "food & culinary", "technology & gadgets"},
            ),
        ]

        for label, raw_prod, rel_canons, irrel_canons in category_specs:
            enriched_prod = _enrich_product(raw_prod)
            rel_creators = [
                inf
                for inf in self.engine.influencers
                if canonicalize_niche(inf.get("content_niche") or "").lower() in rel_canons
            ][:10]
            irrel_creators = [
                inf
                for inf in self.engine.influencers
                if canonicalize_niche(inf.get("content_niche") or "").lower() in irrel_canons
            ][:10]

            self.assertEqual(len(rel_creators), 10, f"Expected 10 relevant creators for {label}")
            self.assertEqual(len(irrel_creators), 10, f"Expected 10 irrelevant creators for {label}")

            rel_scores = []
            irrel_scores = []
            kw_hits = 0
            for creator in rel_creators:
                res = analyze_influencer_performance_intelligence(
                    creator, product=enriched_prod, matching_engine=self.engine
                )
                cr = res["metrics"]["content_relevance"]
                rel_scores.append(cr["score"])
                self.assertTrue(cr["exact_niche_match"], f"Expected exact match for {label}")
                if cr["matched_keywords"]:
                    kw_hits += 1

            for creator in irrel_creators:
                res = analyze_influencer_performance_intelligence(
                    creator, product=enriched_prod, matching_engine=self.engine
                )
                irrel_scores.append(res["metrics"]["content_relevance"]["score"])

            self.assertGreater(
                min(rel_scores),
                max(irrel_scores),
                f"{label}: relevant min ({min(rel_scores)}) did not exceed irrelevant max ({max(irrel_scores)})",
            )
            self.assertGreater(kw_hits, 0, f"{label}: matched_keywords was empty for all creators")

    def test_cache_parity_across_adhoc_instagram_and_combined(self) -> None:
        ig_creator = adapt_instagram_creator(
            {
                "id": 77,
                "handle": "@glow_cache_check",
                "display_name": "Glow Cache Check",
                "niche": "Clean Skincare & Beauty",
                "bio": "Gentle ceramide facial serum reviews and sensitive skincare.",
                "follower_count": 32000,
                "engagement_rate": 0.04,
                "audience_age": {"18-24": 50, "25-34": 50},
                "audience_gender_distribution": {"female": 85, "male": 15},
                "audience_location": {"India": 100},
            },
            contents=[
                {"likes": 1200, "comments_count": 60, "views": 12000, "caption": "Ceramide serum routine"},
                {"likes": 1250, "comments_count": 62, "views": 12400, "caption": "Skincare moisturizer guide"},
            ],
        )
        prod = _enrich_product(
            {
                "product_name": "BarrierGlow Ceramide Hydration Serum",
                "product_category": "Beauty & Skincare",
                "product_description": "Gentle ceramide facial serum and skincare moisturizer.",
            }
        )
        adhoc = self.engine.recommend(
            prod,
            top_k=5,
            candidate_ids={ig_creator["influencer_id"]},
            candidate_source="instagram_backend",
            external_candidates=[ig_creator],
        )[0]["niche_score"]
        combined = self.engine.recommend(
            prod,
            top_k=5,
            candidate_ids={ig_creator["influencer_id"]},
            candidate_source="combined",
            external_candidates=[ig_creator],
        )[0]["niche_score"]
        pi = analyze_influencer_performance_intelligence(
            ig_creator, product=prod, matching_engine=self.engine
        )["metrics"]["content_relevance"]

        self.assertAlmostEqual(adhoc, combined, places=2)
        self.assertAlmostEqual(pi["score"], adhoc, places=2)
        self.assertTrue(pi["matched_keywords"])

    def test_engagement_formula_missing_combinations_and_cohort_scopes(self) -> None:
        cases = [
            ("nano", 5000, 210, 15, None, 4.5, "calculated_from_likes_comments"),
            ("micro", 45000, 1200, 150, 9.9, 3.0, "calculated_from_likes_comments"),
            ("macro", 250000, 4200, 300, None, 1.8, "calculated_from_likes_comments"),
            ("mega", 1500000, 15000, 1500, None, 1.1, "calculated_from_likes_comments"),
            ("micro", 20000, None, 50, 2.5, 2.5, "estimated"),
            ("micro", 20000, 500, None, 2.5, 2.5, "estimated"),
            ("micro", 20000, None, None, None, None, "unavailable"),
            ("micro", 0, 100, 10, None, None, "unavailable"),
        ]
        for tier, followers, likes, comments, rep_er, expected_er, expected_prov in cases:
            he = analyze_influencer_performance_intelligence(
                {
                    "influencer_id": f"ER_{tier}_{followers}_{likes}_{comments}",
                    "content_niche": "Beauty & Skincare",
                    "follower_tier": tier,
                    "followers": followers,
                    "average_likes": likes,
                    "average_comments": comments,
                    "reported_engagement_rate": rep_er,
                    "engagement_rate": rep_er,
                },
                cohort_influencers=self.engine.influencers,
            )["metrics"]["historical_engagement"]
            self.assertEqual(he["effective_engagement_rate"], expected_er)
            if likes is not None and comments is not None and followers > 0:
                self.assertEqual(he["calculated_engagement_rate"], expected_er)
                self.assertEqual(he["provenance"], "calculated")
            else:
                self.assertEqual(he["provenance"], expected_prov)

        tier_cohort = [
            {"content_niche": "Beauty", "follower_tier": "nano", "followers": 5000, "average_likes": 90, "average_comments": 10},
            {"content_niche": "Beauty", "follower_tier": "nano", "followers": 5000, "average_likes": 190, "average_comments": 10},
            {"content_niche": "Tech", "follower_tier": "nano", "followers": 5000, "average_likes": 240, "average_comments": 10},
            {"content_niche": "Tech", "follower_tier": "nano", "followers": 5000, "average_likes": 290, "average_comments": 10},
            {"content_niche": "Fitness", "follower_tier": "nano", "followers": 5000, "average_likes": 390, "average_comments": 10},
        ]
        probe = {"influencer_id": "N_PROBE", "content_niche": "Beauty", "follower_tier": "nano", "followers": 5000, "average_likes": 240, "average_comments": 10}
        res_tier = analyze_influencer_performance_intelligence(probe, cohort_influencers=tier_cohort)["metrics"]["historical_engagement"]
        self.assertEqual(res_tier["cohort_scope"], "follower_tier_cohort")
        self.assertEqual(res_tier["cohort_median_er"], 5.0)
        self.assertEqual(res_tier["cohort_percentile"], 60.0)

        full_cohort = tier_cohort[:3] + [
            {"content_niche": "Food", "follower_tier": "macro", "followers": 200000, "average_likes": 1800, "average_comments": 200}
        ]
        res_full = analyze_influencer_performance_intelligence(probe, cohort_influencers=full_cohort)["metrics"]["historical_engagement"]
        self.assertEqual(res_full["cohort_scope"], "full_cohort_fallback")
        self.assertEqual(res_full["cohort_median_er"], 3.0)
        self.assertEqual(res_full["cohort_percentile"], 100.0)

    def test_consistency_edge_cases_across_post_counts_and_malformed_inputs(self) -> None:
        for count in (2, 5, 10):
            res = analyze_influencer_performance_intelligence(
                {"followers": 25000, "average_likes": 500, "average_comments": 50, "post_history": [{"likes": 500, "comments_count": 50}] * count}
            )["metrics"]["consistency"]
            self.assertEqual(res["score"], 100.0)
            self.assertEqual(res["coefficient_of_variation"], 0.0)
            self.assertEqual(res["post_count_evaluated"], count)

        low_var = analyze_influencer_performance_intelligence(
            {"followers": 25000, "post_history": [{"likes": l, "comments_count": 50} for l in (490, 505, 510, 495, 500)]}
        )["metrics"]["consistency"]
        high_var = analyze_influencer_performance_intelligence(
            {"followers": 25000, "post_history": [{"likes": l, "comments_count": 10} for l in (100, 1500, 120, 2200, 80)]}
        )["metrics"]["consistency"]
        self.assertGreater(low_var["score"], high_var["score"])

        zero_posts = analyze_influencer_performance_intelligence(
            {"followers": 25000, "post_history": [{"likes": 0, "comments_count": 0}] * 3}
        )["metrics"]["consistency"]
        self.assertEqual(zero_posts["status"], "zero_interaction_posts")
        self.assertEqual(zero_posts["score"], 25.0)

        malformed = analyze_influencer_performance_intelligence(
            {"followers": 25000, "post_history": ["bad", {"likes": "nan"}, {"likes": -10}, {"likes": 300, "comments_count": None}]}
        )["metrics"]["consistency"]
        self.assertIsNone(malformed["score"])
        self.assertEqual(malformed["status"], "insufficient_post_history")
        self.assertEqual(malformed["post_count_evaluated"], 1)

    def test_reach_interactions_roi_and_overall_renormalization(self) -> None:
        self.assertAlmostEqual(sum(DEFAULT_PERFORMANCE_WEIGHTS.values()), 1.0, places=9)

        for tier, ratios in CampaignPerformancePredictor.TIER_REACH_RATIOS.items():
            res = analyze_influencer_performance_intelligence(
                {"follower_tier": tier, "followers": 40000, "average_likes": 1100, "average_comments": 100, "average_views": None}
            )
            reach = res["metrics"]["estimated_reach"]
            inter = res["metrics"]["expected_interactions"]
            self.assertEqual(reach["reach_method"], "tier_benchmark_fallback")
            self.assertFalse(reach["followers_equated_to_reach"])
            self.assertEqual(reach["estimated_reach_range"], {"min": int(round(40000 * ratios[0])), "max": int(round(40000 * ratios[1]))})
            self.assertEqual(inter["expected_likes"] + inter["expected_comments"], inter["expected_total_interactions"])
            self.assertFalse(inter["is_observed_history"])

        creator = {
            "influencer_id": "ROI_RENORM",
            "content_niche": "Beauty & Skincare",
            "follower_tier": "micro",
            "followers": 40000,
            "average_likes": 1100,
            "average_comments": 100,
            "average_views": 20000,
            "post_history": [{"likes": 1100, "comments_count": 100}] * 3,
        }
        prod = _enrich_product(
            {"product_name": "Hydra Serum", "product_category": "Beauty & Skincare", "product_description": "Ceramide hydration serum."}
        )
        base = analyze_influencer_performance_intelligence(creator, product=prod, matching_engine=self.engine)
        base_score = base["overall_performance_score"]

        for cost, ctr, cvr, aov, margin in (
            (10000.0, 0.015, 0.02, 1200.0, 0.30),
            (25000.0, 0.020, 0.035, 1800.0, 0.40),
        ):
            with_roi = analyze_influencer_performance_intelligence(
                creator,
                product=prod,
                matching_engine=self.engine,
                roi_assumptions={"ctr": ctr, "conversion_rate": cvr, "average_order_value": aov, "profit_margin": margin},
                campaign_cost=cost,
            )
            self.assertEqual(with_roi["overall_performance_score"], base_score)
            roi = with_roi["metrics"]["estimated_campaign_roi"]
            clicks = 20000 * ctr
            orders = clicks * cvr
            rev = orders * aov
            gp = rev * margin
            np_val = gp - cost
            self.assertEqual(roi["estimated_clicks"], round(clicks, 1))
            self.assertEqual(roi["estimated_orders"], round(orders, 2))
            self.assertEqual(roi["estimated_revenue"], round(rev, 2))
            self.assertEqual(roi["estimated_gross_profit"], round(gp, 2))
            self.assertEqual(roi["estimated_net_profit"], round(np_val, 2))
            self.assertEqual(roi["estimated_roi_pct"], round((np_val / cost) * 100.0, 2))
            self.assertEqual(roi["estimated_roas"], round(rev / cost, 2))

        no_cons = analyze_influencer_performance_intelligence(
            {k: v for k, v in creator.items() if k != "post_history"}, product=prod, matching_engine=self.engine
        )
        self.assertIn("consistency", no_cons["excluded_components"])
        self.assertAlmostEqual(sum(no_cons["weights_used"].values()), 1.0, places=3)

        for bad_kwargs in (
            {"roi_assumptions": {"ctr": 0.0}},
            {"roi_assumptions": {"ctr": 1.2}},
            {"roi_assumptions": {"conversion_rate": -0.1}},
            {"roi_assumptions": {"profit_margin": 0.0}},
            {"campaign_cost": -100.0},
            {"weights": {"estimated_roi": 0.2}},
        ):
            with self.assertRaises(ValueError):
                analyze_influencer_performance_intelligence(creator, **bad_kwargs)


if __name__ == "__main__":
    unittest.main()
