import unittest
import os
import sys

# Ensure workspace is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ai_engine.preprocessing.product_preprocessing import preprocess_product_input
from ai_engine.intelligence.engagement_analyzer import calculate_engagement_rate, analyze_engagement_health
from ai_engine.intelligence.product_analyzer import analyze_product_requirements
from ai_engine.intelligence.influencer_analyzer import analyze_influencer_profile
from ai_engine.recommendation.matching_engine import SmartMatchingEngine
from ai_engine.recommendation.explainability import compare_two_influencers
from ai_engine.prediction.campaign_predictor import CampaignPerformancePredictor
from ai_engine.models.influencer_model import InfluencerPerformanceModel


class TestDealSenseAIEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = SmartMatchingEngine(
            dataset_path="ai_engine/datasets/processed/unified_influencers.json",
            nlp_model_path="ai_engine/artifacts/nlp_vectorizer.joblib"
        )
        cls.predictor = CampaignPerformancePredictor()
        cls.perf_model = InfluencerPerformanceModel(
            model_path="ai_engine/artifacts/score_predictor.joblib",
            scaler_path="ai_engine/artifacts/scaler.joblib"
        )

    def test_engagement_rate_formula(self):
        # Formula: ER = ((Likes + Comments) / Followers) * 100
        er = calculate_engagement_rate(likes=250, comments=20, followers=5000)
        expected = ((250 + 20) / 5000) * 100.0
        self.assertAlmostEqual(er, expected, places=2)

    def test_product_intelligence(self):
        prod_input = {
            "product_name": "Ultra Hydrating Face Cream",
            "brand_name": "Plum",
            "product_description": "Nourishing daily face cream with hyaluronic acid for dry skin.",
            "product_category": "Beauty & Skincare",
            "marketing_budget": 35000.0,
            "campaign_objective": "Direct Conversions"
        }
        res = analyze_product_requirements(prod_input)
        self.assertEqual(res["product_category"], "Beauty & Skincare")
        self.assertIn("micro", res["recommended_influencer_tier"])
        self.assertTrue(len(res["extracted_keywords"]) > 0)
        self.assertTrue(len(res["suggested_content_topics"]) > 0)

    def test_influencer_intelligence(self):
        sample_creator = {
            "influencer_id": "inf_test",
            "instagram_handle": "@fitness_sarah",
            "name": "Sarah Khan",
            "follower_tier": "micro",
            "followers": 40000,
            "engagement_rate": 4.2,
            "fake_followers_pct": 3.0,
            "average_likes": 1600,
            "average_comments": 80,
            "previous_brand_collaborations": ["Fast&Up", "Cult.fit"],
            "evidence_confidence_score": 85.0
        }
        analysis = analyze_influencer_profile(sample_creator)
        self.assertGreater(analysis["influencer_quality_score"], 70.0)
        self.assertEqual(analysis["engagement_status"], "Exceptional Organic Quality")
        self.assertTrue(any("Micro Creator" in t for t in analysis["discovery_tags"]))

    def test_smart_matching_and_ranking(self):
        prod = {
            "product_name": "Noise Pulse Smartwatch",
            "product_category": "Technology & Gadgets",
            "product_description": "Fitness tracking smartwatch with AMOLED screen.",
            "brand_name": "Noise",
            "target_customer_age": "18-34",
            "target_customer_gender": "all",
            "target_customer_interests": ["smartwatch", "gadgets"],
            "target_location": "India",
            "marketing_budget": 50000.0
        }
        top_10 = self.engine.recommend(prod, top_k=10, strict_budget=False)
        self.assertEqual(len(top_10), 10)
        self.assertGreaterEqual(top_10[0]["match_score"], top_10[1]["match_score"])
        self.assertIn("Technology & Gadgets", top_10[0]["content_niche"])
        self.assertIsNotNone(top_10[0]["match_autopsy"])

    def test_head_to_head_comparison(self):
        prod = {
            "product_name": "Noise Pulse Smartwatch",
            "product_category": "Technology & Gadgets",
            "product_description": "Fitness smartwatch.",
            "brand_name": "Noise"
        }
        top_recs = self.engine.recommend(prod, top_k=2)
        inf_a = next(i for i in self.engine.influencers if i["influencer_id"] == top_recs[0]["influencer_id"])
        inf_b = next(i for i in self.engine.influencers if i["influencer_id"] == top_recs[1]["influencer_id"])

        comp = compare_two_influencers(inf_a, top_recs[0], inf_b, top_recs[1])
        self.assertIn("influencer_a", comp)
        self.assertIn("influencer_b", comp)
        self.assertIn("comparison_verdict", comp)

    def test_campaign_prediction_transparency(self):
        sample = {
            "influencer_id": "inf_test",
            "instagram_handle": "@tech_alex",
            "follower_tier": "micro",
            "followers": 50000,
            "engagement_rate": 3.5,
            "estimated_collaboration_price": 20000.0
        }
        pred = self.predictor.predict_campaign_performance(sample, campaign_budget=50000.0)
        self.assertEqual(pred["prediction_type"], "EXPERIMENTAL_HEURISTIC_ESTIMATE")
        self.assertEqual(pred["conversion_and_roi_statement"]["direct_conversions"], "CANNOT_ACCURATELY_PREDICT")
        self.assertGreater(pred["estimated_metrics"]["organic_reach_range"]["max"], 0)


if __name__ == "__main__":
    unittest.main()
