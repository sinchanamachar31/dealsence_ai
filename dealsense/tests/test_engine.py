import unittest
import tempfile
import os
import sys

# Ensure d:\dealsense is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.schemas import ProductInput, RecommendationWeights
from src.engine import RecommendationEngine
from src.nlp_matcher import extract_keywords, clean_text
from src.engagement import analyze_engagement_quality
from src.audience import (
    compute_audience_compatibility,
    compute_budget_compatibility,
    compute_location_compatibility
)
from src.autopsy import generate_match_autopsy
from src.trust_radar import evaluate_trust_radar


class TestDealSenseEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = cls.enterClassContext(tempfile.TemporaryDirectory())
        cls.engine = RecommendationEngine(
            dataset_path="data/processed/unified_influencers.json",
            nlp_model_path=os.path.join(tmp, "nlp_vectorizer.joblib")
        )

    def test_text_cleaning_and_keywords(self):
        text = "Sleek fitness tracking smartwatch with Bluetooth calling and 10-day battery life."
        cleaned = clean_text(text)
        self.assertNotIn("with", cleaned)
        self.assertIn("smartwatch", cleaned)
        keywords = extract_keywords(text, top_k=5)
        self.assertTrue(len(keywords) > 0)
        self.assertIn("smartwatch", keywords)

    def test_engagement_quality_scoring(self):
        healthy_creator = {
            "follower_tier": "micro",
            "followers": 45000,
            "engagement_rate": 4.8,
            "fake_followers_pct": 2.5,
            "average_likes": 2000,
            "average_comments": 80
        }
        score, status, strengths, limitations = analyze_engagement_quality(healthy_creator)
        self.assertGreater(score, 75.0)
        self.assertEqual(status, "Exceptional Organic Quality")

        bot_heavy_creator = {
            "follower_tier": "micro",
            "followers": 50000,
            "engagement_rate": 0.8,
            "fake_followers_pct": 28.0,
            "average_likes": 300,
            "average_comments": 2
        }
        b_score, b_status, _, b_limits = analyze_engagement_quality(bot_heavy_creator)
        self.assertLess(b_score, 50.0)
        self.assertTrue(any("fake/bot" in l for l in b_limits))

    def test_missing_data_not_treated_as_perfect_match(self):
        # A creator with null likes/comments and null demographic info
        incomplete_creator = {
            "follower_tier": "micro",
            "followers": 25000,
            "engagement_rate": None,
            "fake_followers_pct": 0.0,
            "average_likes": None,
            "average_comments": None,
            "audience_age": None,
            "audience_gender_distribution": None,
            "audience_interests": [],
            "audience_location": None,
            "missing_fields": ["engagement_rate", "average_likes", "audience_age"],
            "evidence_confidence_score": 42.0
        }
        prod = {
            "target_customer_age": "18-24",
            "target_customer_gender": "female",
            "target_customer_interests": ["smartwatch"],
            "target_location": "Bengaluru"
        }
        aud_score, _, aud_limits = compute_audience_compatibility(prod, incomplete_creator)
        # Should NOT get 100% or treated as perfect match
        self.assertLess(aud_score, 65.0)
        self.assertTrue(len(aud_limits) > 0)

        radar = evaluate_trust_radar(incomplete_creator)
        self.assertEqual(radar["evidence_confidence_score"], 42.0)
        self.assertIn("High Caution", radar["risk_level"])

    def test_budget_compatibility(self):
        prod = {"marketing_budget": 50000.0}
        affordable = {"followers": 20000, "follower_tier": "micro", "estimated_collaboration_price": 25000.0}
        expensive = {"followers": 500000, "follower_tier": "macro", "estimated_collaboration_price": 120000.0}

        score_aff, price_aff, _, strengths_aff, _ = compute_budget_compatibility(prod, affordable)
        self.assertGreater(score_aff, 85.0)
        self.assertEqual(price_aff, 25000.0)

        score_exp, price_exp, _, _, limits_exp = compute_budget_compatibility(prod, expensive)
        self.assertLess(score_exp, 50.0)
        self.assertTrue(any("exceeds budget" in l for l in limits_exp))

    def test_recommendation_ranking_and_autopsy(self):
        product = ProductInput(
            product_name="Noise Pulse 2 Smartwatch",
            product_category="Technology & Gadgets",
            product_description="Fitness smartwatch with Bluetooth calling, AMOLED display, and 100 sports modes.",
            brand_name="Noise",
            target_customer_age="18-34",
            target_customer_gender="all",
            target_customer_interests=["smartwatch", "gadgets", "tech review", "wearables"],
            target_location="India",
            marketing_budget=60000.0,
            preferred_influencer_type="any"
        )
        recommendations = self.engine.recommend(product, top_k=10)
        self.assertEqual(len(recommendations), 10)

        # Check ranking order (descending match percentage)
        scores = [r.match_percentage for r in recommendations]
        self.assertEqual(scores, sorted(scores, reverse=True))

        # Check top recommendation properties
        top_rec = recommendations[0]
        self.assertIsNotNone(top_rec.influencer_id)
        self.assertIsNotNone(top_rec.profile_link)
        self.assertTrue(top_rec.profile_link.startswith("https://www.instagram.com/"))
        self.assertIsNotNone(top_rec.match_autopsy)
        self.assertIsNotNone(top_rec.trust_radar)
        self.assertTrue(len(top_rec.strengths) > 0)
        self.assertIn("Technology & Gadgets", top_rec.content_niche)


if __name__ == "__main__":
    unittest.main()
