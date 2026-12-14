import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ai_engine.recommendation.matching_engine import SmartMatchingEngine
from ai_engine.intelligence.influencer_analyzer import analyze_influencer_profile
from src.trainer import train_score_predictor


class TestPhase7ReliabilityAndGovernance(unittest.TestCase):
    def test_recommend_returns_trust_radar_and_audience_information(self):
        engine = SmartMatchingEngine()
        prod = {
            "product_name": "Noise Smartwatch",
            "product_category": "Technology & Gadgets",
            "product_description": "AMOLED calling smartwatch.",
            "marketing_budget": 40000.0,
        }
        recs = engine.recommend(prod, top_k=3)
        self.assertEqual(len(recs), 3)
        for rec in recs:
            self.assertIn("trust_radar", rec)
            self.assertIn("evidence_confidence_score", rec["trust_radar"])
            self.assertIn("risk_level", rec["trust_radar"])
            self.assertIn("audience_information", rec)
            self.assertIn("location", rec["audience_information"])

    def test_invalid_preferred_influencer_type_raises_value_error(self):
        engine = SmartMatchingEngine(dataset_path="__nonexistent__.json")
        prod = {
            "product_name": "Test Product",
            "product_category": "Technology & Gadgets",
            "product_description": "Test description.",
            "preferred_influencer_type": "invalid_tier",
        }
        with self.assertRaises(ValueError):
            engine.recommend(prod, preferred_tier="invalid_tier")

    def test_analyze_influencer_includes_trust_radar(self):
        sample_verified = {
            "influencer_id": "inf_test",
            "followers": 25000,
            "follower_tier": "micro",
            "engagement_rate": 3.4,
            "average_likes": 800,
            "average_comments": 50,
            "fake_followers_pct": 3.0,
            "estimated_collaboration_price": 15000.0,
            "evidence_confidence_score": 85.0,
        }
        res_ver = analyze_influencer_profile(sample_verified)
        self.assertIn("trust_radar", res_ver)
        self.assertEqual(res_ver["trust_radar"]["evidence_confidence_score"], 85.0)
        self.assertFalse(res_ver["trust_radar"]["price_is_estimated"])

        sample_missing_price = {k: v for k, v in sample_verified.items() if k != "estimated_collaboration_price"}
        res_est = analyze_influencer_profile(sample_missing_price)
        self.assertTrue(res_est["trust_radar"]["price_is_estimated"])

    def test_legacy_trainer_blocks_synthetic_only_training(self):
        with tempfile.TemporaryDirectory() as tmp:
            report_file = os.path.join(tmp, "report.json")
            res = train_score_predictor(
                dataset_path=str(
                    Path(__file__).resolve().parents[1]
                    / "datasets" / "processed" / "unified_influencers.json"
                ),
                artifacts_dir=tmp,
                report_path=report_file,
            )
            self.assertEqual(res["status"], "TRAINING_SKIPPED_SYNTHETIC_ONLY")
            self.assertEqual(res["train_samples"], 0)


if __name__ == "__main__":
    unittest.main()
