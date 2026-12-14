import json
import unittest
from pathlib import Path

from ai_engine.recommendation.campaign_optimizer import CampaignOptimizer
from ai_engine.recommendation.matching_engine import SmartMatchingEngine


DATASET_PATH = (
    Path(__file__).resolve().parents[1]
    / "datasets"
    / "processed"
    / "unified_influencers.json"
)


class TestPhase13CampaignOptimizer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with DATASET_PATH.open("r", encoding="utf-8") as fh:
            cls.influencers = json.load(fh)
        cls.engine = SmartMatchingEngine(dataset_path=str(DATASET_PATH))
        cls.optimizer = CampaignOptimizer(matching_engine=cls.engine)

    @staticmethod
    def _sample_product():
        return {
            "product_name": "Radiance Vitamin C Serum",
            "product_category": "Beauty & Skincare",
            "product_description": (
                "Gentle brightening vitamin C face serum formulated with niacinamide "
                "and hyaluronic acid for glowing daily skincare."
            ),
            "brand_name": "PureGlow",
            "target_customer_age": "18-30",
            "target_customer_gender": "female",
            "target_customer_interests": ["skincare", "beauty", "glow"],
            "target_location": "India",
            "marketing_budget": 50000.0,
        }

    def test_budget_constraints_allocations_and_multi_influencer_selection(self):
        plan = self.optimizer.optimize_campaign(
            product_profile=self._sample_product(),
            marketing_budget=50000.0,
            campaign_objective="maximum_engagement",
            preferred_influencer_count=5,
            min_influencers=3,
            max_influencers=5,
        )
        self.assertEqual(plan["status"], "optimized")
        self.assertEqual(plan["selected_count"], 5)
        self.assertGreater(plan["selected_count"], 1)
        self.assertLessEqual(plan["total_allocated_budget"], 50000.0)
        self.assertAlmostEqual(
            plan["total_allocated_budget"] + plan["remaining_budget"], 50000.0, places=2
        )
        self.assertAlmostEqual(
            plan["budget_utilization_pct"],
            round((plan["total_allocated_budget"] / 50000.0) * 100.0, 2),
            places=2,
        )

        allocs = plan["influencer_allocations"]
        sum_alloc = round(sum(a["allocated_budget"] for a in allocs), 2)
        self.assertEqual(sum_alloc, plan["total_allocated_budget"])
        ids = [a["influencer_id"] for a in allocs]
        handles = [a["instagram_handle"].lower() for a in allocs]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(handles), len(set(handles)))

        for a in allocs:
            for field in (
                "influencer_id",
                "instagram_handle",
                "follower_tier",
                "estimated_collaboration_price",
                "allocated_budget",
                "budget_share_pct",
                "recommendation_score",
                "semantic_similarity",
                "trust_risk",
                "selection_reason",
            ):
                self.assertIn(field, a)
            self.assertAlmostEqual(
                a["budget_share_pct"], round((a["allocated_budget"] / 50000.0) * 100.0, 2), places=2
            )

        # Never fabricate conversions or ROI
        self.assertEqual(
            plan["estimated_campaign_metrics"]["actual_roi_and_conversions"],
            "CANNOT_ACCURATELY_PREDICT",
        )

    def test_campaign_objectives_tier_diversity_and_alternatives(self):
        prod = self._sample_product()
        plan_reach = self.optimizer.optimize_campaign(
            product_profile=prod,
            marketing_budget=120000.0,
            campaign_objective="maximum_reach",
            preferred_influencer_count=5,
            tier_diversity=True,
        )
        plan_eng = self.optimizer.optimize_campaign(
            product_profile=prod,
            marketing_budget=120000.0,
            campaign_objective="maximum_engagement",
            preferred_influencer_count=5,
            tier_diversity=True,
        )
        plan_aud = self.optimizer.optimize_campaign(
            product_profile=prod,
            marketing_budget=120000.0,
            campaign_objective="best_audience_match",
            preferred_influencer_count=5,
            tier_diversity=True,
        )

        self.assertEqual(plan_reach["campaign_objective"], "maximum_reach")
        self.assertEqual(plan_eng["campaign_objective"], "maximum_engagement")
        self.assertEqual(plan_aud["campaign_objective"], "best_audience_match")

        # Diversity yields >= 2 distinct follower tiers when budget permits
        self.assertGreaterEqual(len(plan_reach["tier_distribution"]), 2)

        # Alternatives are distinct valid combinations obeying budget
        alts = plan_reach["alternative_combinations"]
        self.assertGreaterEqual(len(alts), 1)
        primary_ids = {a["influencer_id"] for a in plan_reach["influencer_allocations"]}
        for alt in alts:
            self.assertLessEqual(alt["total_allocated_budget"], 120000.0)
            alt_ids = {a["influencer_id"] for a in alt["influencer_allocations"]}
            self.assertNotEqual(alt_ids, primary_ids)

    def test_preferred_tiers_and_trust_fraud_risk_handling(self):
        prod = self._sample_product()
        nano_plan = self.optimizer.optimize_campaign(
            product_profile=prod,
            marketing_budget=25000.0,
            campaign_objective="balanced_campaign",
            preferred_influencer_count=4,
            preferred_tiers=["nano"],
            exclude_high_risk=True,
        )
        self.assertEqual(nano_plan["status"], "optimized")
        self.assertEqual(nano_plan["selected_count"], 4)
        for alloc in nano_plan["influencer_allocations"]:
            self.assertEqual(alloc["follower_tier"], "nano")
            self.assertFalse(alloc["trust_risk"]["risk_level"].startswith("High Caution"))
            self.assertNotEqual(alloc["trust_risk"]["anomaly_status"], "High Review Priority")

        # Local duplicate & risky creator stress test
        clean_a = {
            "influencer_id": "dup_clean",
            "instagram_handle": "@dup_clean",
            "content_niche": "Beauty & Skincare",
            "bio": "Skincare niacinamide routines.",
            "bio_keywords": ["skincare", "niacinamide"],
            "content_text": "Beauty Skincare niacinamide glow routine",
            "followers": 35000,
            "follower_tier": "micro",
            "average_likes": 1400,
            "average_comments": 65,
            "average_views": 12000,
            "engagement_rate": 4.19,
            "fake_followers_pct": 2.0,
            "estimated_collaboration_price": 8000.0,
            "price_is_estimated": True,
            "evidence_confidence_score": 90.0,
        }
        dup_clean = dict(clean_a)
        risky_b = dict(
            clean_a,
            influencer_id="risky_bot",
            instagram_handle="@risky_bot",
            fake_followers_pct=36.0,
            average_likes=10000,
            average_comments=10,
            average_views=800,
            engagement_rate=0.6,
            estimated_collaboration_price=7000.0,
        )
        missing_c = {
            "influencer_id": "missing_data",
            "instagram_handle": "@missing_data",
            "content_niche": "Beauty & Skincare",
            "bio": "",
            "content_text": "",
            "followers": 12000,
            "follower_tier": "micro",
            "engagement_rate": 3.0,
            "estimated_collaboration_price": 5000.0,
            "price_is_estimated": False,
            "evidence_confidence_score": 65.0,
        }

        local_eng = SmartMatchingEngine(dataset_path="__nonexistent__.json")
        local_eng.influencers = [clean_a, dup_clean, risky_b, missing_c]
        local_eng._fit_nlp_vectorizer()
        local_opt = CampaignOptimizer(matching_engine=local_eng)

        # Deduplication & missing-data tolerance
        res_open = local_opt.optimize_campaign(
            product_profile=prod,
            marketing_budget=25000.0,
            preferred_influencer_count=3,
            min_influencers=1,
            exclude_high_risk=False,
        )
        chosen_ids = [a["influencer_id"] for a in res_open["influencer_allocations"]]
        self.assertEqual(len(chosen_ids), len(set(chosen_ids)))
        self.assertTrue(any("estimated" in w.lower() or "caution" in w.lower() for w in res_open["trust_warnings"]))

        # Excluding high risk removes risky_b cleanly
        res_safe = local_opt.optimize_campaign(
            product_profile=prod,
            marketing_budget=25000.0,
            preferred_influencer_count=3,
            min_influencers=1,
            exclude_high_risk=True,
        )
        self.assertNotIn(
            "risky_bot", [a["influencer_id"] for a in res_safe["influencer_allocations"]]
        )

    def test_infeasible_empty_and_invalid_inputs(self):
        prod = self._sample_product()

        # Infeasible tiny budget
        tiny_plan = self.optimizer.optimize_campaign(
            product_profile=prod,
            marketing_budget=100.0,
            preferred_influencer_count=5,
        )
        self.assertEqual(tiny_plan["status"], "no_feasible_combination")
        self.assertEqual(tiny_plan["selected_count"], 0)
        self.assertEqual(tiny_plan["total_allocated_budget"], 0.0)
        self.assertEqual(tiny_plan["influencer_allocations"], [])

        # Empty candidate pool
        empty_eng = SmartMatchingEngine(dataset_path="__nonexistent__.json")
        empty_opt = CampaignOptimizer(matching_engine=empty_eng)
        empty_plan = empty_opt.optimize_campaign(
            product_profile=prod,
            marketing_budget=50000.0,
            preferred_influencer_count=5,
        )
        self.assertEqual(empty_plan["status"], "no_feasible_combination")
        self.assertEqual(empty_plan["selected_count"], 0)

        # Invalid parameters raise ValueError
        for bad_kwargs in [
            {"marketing_budget": -500.0},
            {"marketing_budget": 0.0},
            {"marketing_budget": float("nan")},
            {"marketing_budget": 50000.0, "campaign_objective": "maximize_crypto_roi"},
            {"marketing_budget": 50000.0, "min_influencers": 6, "max_influencers": 3},
            {"marketing_budget": 50000.0, "preferred_tiers": ["invalid_tier"]},
            {"marketing_budget": 50000.0, "preferred_influencer_count": 0},
        ]:
            with self.assertRaises(ValueError):
                self.optimizer.optimize_campaign(product_profile=prod, **bad_kwargs)

    def test_phase3_category_purity_over_cheap_off_niche_packing_and_tier_diversity(self):
        # Expensive in-niche creator (41.5k) + 3 affordable in-niche creators across micro/nano vs cheap unrelated bait
        expensive_skincare = {
            "influencer_id": "opt_exp_skin",
            "instagram_handle": "@exp_skin",
            "content_niche": "Clean Skincare & Beauty",
            "bio": "Ceramide skincare serum reviews.",
            "content_text": "Clean Skincare Beauty serum barrier moisturizer",
            "followers": 92000,
            "follower_tier": "micro",
            "average_likes": 3500,
            "average_comments": 80,
            "average_views": 38000,
            "engagement_rate": 3.89,
            "fake_followers_pct": 2.0,
            "estimated_collaboration_price": 41500.0,
            "price_is_estimated": True,
            "audience_age": {"18-24": 0.45, "25-34": 0.40, "35-44": 0.15},
            "audience_gender_distribution": {"female": 0.85, "male": 0.15},
            "audience_location": "India",
            "audience_interests": ["skincare routine"],
            "evidence_confidence_score": 90.0,
        }
        skin_micro_a = dict(expensive_skincare, influencer_id="opt_skin_ma", instagram_handle="@skin_ma", followers=23000, average_likes=1100, average_comments=45, engagement_rate=4.98, estimated_collaboration_price=13500.0)
        skin_micro_b = dict(expensive_skincare, influencer_id="opt_skin_mb", instagram_handle="@skin_mb", followers=22000, average_likes=1000, average_comments=40, engagement_rate=4.73, estimated_collaboration_price=15000.0)
        skin_nano = dict(expensive_skincare, influencer_id="opt_skin_nano", instagram_handle="@skin_nano", follower_tier="nano", followers=8500, average_likes=550, average_comments=25, engagement_rate=6.76, estimated_collaboration_price=9500.0)
        off_niche_home = dict(
            expensive_skincare,
            influencer_id="opt_off_home",
            instagram_handle="@off_home",
            content_niche="Sustainable Home & Decor",
            content_text="Sustainable Home Decor linen baskets bamboo organizers",
            followers=8000,
            follower_tier="nano",
            average_likes=400,
            average_comments=20,
            engagement_rate=5.25,
            estimated_collaboration_price=3000.0,
            audience_interests=["room styling"],
        )

        local_eng = SmartMatchingEngine(dataset_path="__nonexistent__.json")
        local_opt = CampaignOptimizer(matching_engine=local_eng)
        plan = local_opt.optimize_campaign(
            product_profile=self._sample_product(),
            marketing_budget=50000.0,
            campaign_objective="balanced_campaign",
            preferred_influencer_count=3,
            tier_diversity=True,
            candidate_source="instagram_backend",
            external_candidates=[expensive_skincare, skin_micro_a, skin_micro_b, skin_nano, off_niche_home],
        )
        self.assertEqual(plan["status"], "optimized")
        self.assertEqual(plan["selected_count"], 3)
        self.assertLessEqual(plan["total_allocated_budget"], 50000.0)
        self.assertGreaterEqual(len(plan["tier_distribution"]), 2)
        for alloc in plan["influencer_allocations"]:
            self.assertEqual(alloc["content_niche"], "Clean Skincare & Beauty")
            self.assertNotEqual(alloc["instagram_handle"], "@off_home")
        for alt in plan["alternative_combinations"]:
            self.assertLessEqual(alt["total_allocated_budget"], 50000.0)
            for alloc in alt["influencer_allocations"]:
                self.assertEqual(alloc["content_niche"], "Clean Skincare & Beauty")
        self.assertEqual(
            plan["estimated_campaign_metrics"]["actual_roi_and_conversions"],
            "CANNOT_ACCURATELY_PREDICT",
        )
        self.assertEqual(
            plan["estimated_campaign_metrics"]["prediction_type"],
            "EXPERIMENTAL_HEURISTIC_ESTIMATE",
        )
