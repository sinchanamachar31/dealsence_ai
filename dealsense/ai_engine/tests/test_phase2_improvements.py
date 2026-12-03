import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ai_engine.recommendation.audience_matcher import (
    match_demographics_and_interests,
    match_budget_roi,
)
from ai_engine.recommendation.explainability import compare_two_influencers
from ai_engine.recommendation.matching_engine import SmartMatchingEngine
from ai_engine.recommendation.ranking_engine import RankingEngine
from ai_engine.intelligence.engagement_analyzer import analyze_engagement_health
from ai_engine.intelligence.influencer_analyzer import estimate_collaboration_rate


class TestPhase2Improvements(unittest.TestCase):
    def test_age_range_18_34_matches_combined_brackets(self):
        prod = {
            "target_customer_age": "18-34",
            "target_customer_gender": "all",
            "target_customer_interests": ["skincare"],
        }
        creator = {
            "audience_age": {"13-17": 0.05, "18-24": 0.40, "25-34": 0.35, "35-44": 0.15, "45+": 0.05},
            "audience_gender_distribution": {"female": 0.7, "male": 0.3},
            "audience_interests": ["skincare", "beauty"],
        }
        score, strengths, _ = match_demographics_and_interests(prod, creator)
        self.assertGreater(score, 85.0)
        self.assertTrue(any("18-34" in s for s in strengths))

    def test_missing_information_never_scores_perfect(self):
        prod = {
            "product_name": "Hydrating Serum",
            "product_category": "Beauty & Skincare",
            "product_description": "Daily vitamin C skincare serum.",
            "target_customer_age": "18-34",
            "target_customer_gender": "all",
            "target_customer_interests": ["skincare"],
            "budget": 30000.0,
        }
        incomplete_creator = {
            "influencer_id": "inf_incomplete",
            "instagram_handle": "@incomplete_creator",
            "content_niche": "Beauty & Skincare",
            "content_text": "Beauty & Skincare daily skincare serum",
            "followers": 25000,
            "follower_tier": "micro",
            "engagement_rate": None,
            "average_likes": None,
            "average_comments": None,
            "fake_followers_pct": None,
            "audience_age": None,
            "audience_gender_distribution": None,
            "audience_interests": [],
            "audience_location": None,
            "estimated_collaboration_price": None,
            "price_is_estimated": True,
            "missing_fields": ["engagement_rate", "audience_age", "estimated_collaboration_price"],
            "data_completeness": "low",
            "evidence_confidence_score": 45.0,
        }
        aud_score, _, _ = match_demographics_and_interests(prod, incomplete_creator)
        self.assertLessEqual(aud_score, 62.0)

        eng_res = analyze_engagement_health(incomplete_creator)
        self.assertLessEqual(eng_res["engagement_score"], 65.0)

        engine = SmartMatchingEngine(dataset_path="__nonexistent__.json")
        engine.influencers = [incomplete_creator]
        engine._fit_nlp_vectorizer()
        recs = engine.recommend(prod, top_k=1)
        self.assertEqual(len(recs), 1)
        self.assertLessEqual(recs[0]["match_score"], 88.0)
        self.assertGreater(recs[0]["match_autopsy"]["confidence_penalty"], 0.0)
        self.assertTrue(recs[0]["price_is_estimated"])

    def test_estimated_vs_verified_price_separation_and_budget_keys(self):
        verified_creator = {
            "followers": 30000,
            "follower_tier": "micro",
            "engagement_rate": 3.5,
            "estimated_collaboration_price": 15000.0,
            "price_is_estimated": False,
        }
        estimated_creator = {
            "followers": 30000,
            "follower_tier": "micro",
            "engagement_rate": 3.5,
            "estimated_collaboration_price": 15000.0,
            "price_is_estimated": True,
        }

        v_score, v_cost, v_basis, _, _ = match_budget_roi({"budget": 30000.0}, verified_creator)
        e_score, e_cost, e_basis, _, e_limits = match_budget_roi({"budget": 30000.0}, estimated_creator)

        self.assertEqual(v_cost, 15000.0)
        self.assertEqual(e_cost, 15000.0)
        self.assertEqual(v_basis, "Verified rate card")
        self.assertIn("unverified", e_basis.lower())
        self.assertGreater(v_score, e_score)
        self.assertTrue(any("estimated" in l.lower() for l in e_limits))

        # Verify influencer_analyzer helper also distinguishes estimated vs verified
        _, rate_basis_est = estimate_collaboration_rate(estimated_creator)
        _, rate_basis_ver = estimate_collaboration_rate(verified_creator)
        self.assertIn("unverified", rate_basis_est.lower())
        self.assertEqual(rate_basis_ver, "Verified rate card")

        # Strict budget excludes over-budget creators using 'budget' key
        strict_score, _, _, _, _ = match_budget_roi({"budget": 10000.0}, verified_creator, strict_budget=True)
        self.assertEqual(strict_score, 0.0)

        # Missing budget returns conservative neutral score
        missing_score, _, _, _, m_limits = match_budget_roi({}, verified_creator)
        self.assertEqual(missing_score, 55.0)
        self.assertTrue(any("not specified" in l.lower() for l in m_limits))

    def test_engagement_divergence_flagged(self):
        inconsistent = {
            "follower_tier": "micro",
            "followers": 50000,
            "average_likes": 500,
            "average_comments": 20,  # calculated ER = 1.04%
            "engagement_rate": 5.5,  # inflated reported ER
            "fake_followers_pct": 2.0,
        }
        res = analyze_engagement_health(inconsistent)
        self.assertTrue(any("differs from calculated ER" in flag for flag in res["anomaly_flags"]))

    def test_ranking_engine_avoids_proxy_label(self):
        engine = SmartMatchingEngine(dataset_path="__nonexistent__.json")
        # High proxy label but poor real engagement/bots vs low proxy label with great real quality
        bad_real_high_proxy = {
            "influencer_id": "inf_proxy_trap",
            "instagram_handle": "@proxy_trap",
            "content_niche": "Technology & Gadgets",
            "content_text": "Tech gadgets",
            "followers": 50000,
            "follower_tier": "micro",
            "engagement_rate": 0.7,
            "average_likes": 330,
            "average_comments": 20,
            "fake_followers_pct": 30.0,
            "previous_brand_collaborations": [],
            "verified": False,
            "evidence_confidence_score": 60.0,
            "influencer_performance_score": 99.0,  # proxy label trap
        }
        good_real_low_proxy = {
            "influencer_id": "inf_organic_gem",
            "instagram_handle": "@organic_gem",
            "content_niche": "Technology & Gadgets",
            "content_text": "Tech gadgets",
            "followers": 50000,
            "follower_tier": "micro",
            "engagement_rate": 4.8,
            "average_likes": 2300,
            "average_comments": 100,
            "fake_followers_pct": 2.0,
            "previous_brand_collaborations": ["Noise", "Boat"],
            "verified": True,
            "evidence_confidence_score": 92.0,
            "influencer_performance_score": 25.0,  # low proxy label
        }
        engine.influencers = [bad_real_high_proxy, good_real_low_proxy]
        engine._fit_nlp_vectorizer()

        ranker = RankingEngine(matching_engine=engine)
        ranked = ranker.rank_by_category("Technology & Gadgets", limit=2)
        self.assertEqual(ranked[0]["influencer_id"], "inf_organic_gem")

    def test_compare_two_influencers_includes_cost(self):
        inf_a = {"instagram_handle": "@creator_a", "follower_tier": "micro"}
        inf_b = {"instagram_handle": "@creator_b", "follower_tier": "micro"}
        eval_a = {
            "match_score": 85.0,
            "niche_score": 90.0,
            "audience_score": 85.0,
            "engagement_score": 88.0,
            "budget_score": 80.0,
            "location_score": 95.0,
            "estimated_collaboration_cost": 18000.0,
        }
        eval_b = {
            "match_score": 78.0,
            "niche_score": 80.0,
            "audience_score": 75.0,
            "engagement_score": 82.0,
            "budget_score": 78.0,
            "location_score": 90.0,
            "estimated_collaboration_cost": 22000.0,
        }
        comp = compare_two_influencers(inf_a, eval_a, inf_b, eval_b)
        self.assertEqual(comp["influencer_a"]["cost"], 18000.0)
        self.assertEqual(comp["influencer_b"]["cost"], 22000.0)


if __name__ == "__main__":
    unittest.main()
