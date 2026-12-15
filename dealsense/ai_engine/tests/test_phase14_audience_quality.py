import json
import unittest
from pathlib import Path

from ai_engine.intelligence.audience_quality_analyzer import (
    AUDIENCE_QUALITY_DISCLAIMER,
    DEFAULT_AUDIENCE_QUALITY_WEIGHTS,
    analyze_audience_quality,
    validate_audience_quality_weights,
)
from ai_engine.intelligence.influencer_analyzer import analyze_influencer_profile


DATASET_PATH = (
    Path(__file__).resolve().parents[1]
    / "datasets"
    / "processed"
    / "unified_influencers.json"
)


class TestPhase14AudienceQuality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with DATASET_PATH.open("r", encoding="utf-8") as fh:
            cls.influencers = json.load(fh)

    def test_strong_vs_noisy_creator_subscores_and_weights(self):
        strong = {
            "influencer_id": "aud_strong",
            "instagram_handle": "@aud_strong",
            "follower_tier": "micro",
            "followers": 40000,
            "engagement_rate": 4.2,
            "average_likes": 1600,
            "average_comments": 80,
            "average_views": 6000,
            "fake_followers_pct": 2.5,
            "audience_age": {"18-24": 0.45, "25-34": 0.40, "35-44": 0.15},
            "audience_gender_distribution": {"female": 0.72, "male": 0.28},
            "audience_location": "Mumbai, Maharashtra, India",
            "audience_interests": ["skincare", "clean beauty", "wellness"],
            "data_completeness": "high",
        }
        noisy = {
            "influencer_id": "aud_noisy",
            "instagram_handle": "@aud_noisy",
            "follower_tier": "micro",
            "followers": 40000,
            "engagement_rate": 0.8,
            "average_likes": 2500,
            "average_comments": 5,
            "average_views": 600,
            "fake_followers_pct": 32.0,
            "audience_age": None,
            "audience_gender_distribution": None,
            "audience_location": None,
            "audience_interests": [],
            "data_completeness": "low",
            "missing_fields": ["audience_age", "audience_gender_distribution", "audience_location"],
        }

        res_strong = analyze_audience_quality(strong)
        res_noisy = analyze_audience_quality(noisy)

        self.assertEqual(res_strong["disclaimer"], AUDIENCE_QUALITY_DISCLAIMER)
        for key in (
            "audience_authenticity",
            "audience_engagement_quality",
            "audience_demographic_completeness",
            "audience_consistency",
            "overall_audience_quality",
        ):
            self.assertIn(key, res_strong["scores"])
            self.assertGreaterEqual(res_strong["scores"][key], 0.0)
            self.assertLessEqual(res_strong["scores"][key], 100.0)
            self.assertGreater(res_strong["scores"][key], res_noisy["scores"][key])

        self.assertEqual(res_strong["unknown_signals_count"], 0)
        self.assertEqual(res_strong["weights_used"], DEFAULT_AUDIENCE_QUALITY_WEIGHTS)
        expected_sum = round(sum(res_strong["weighted_contributions"].values()), 1)
        self.assertAlmostEqual(res_strong["scores"]["overall_audience_quality"], expected_sum, delta=0.2)

    def test_missing_and_invalid_values_treated_as_unknown_not_suspicious(self):
        empty_profile = {"influencer_id": "aud_empty", "instagram_handle": "@aud_empty"}
        res_empty = analyze_audience_quality(empty_profile)

        self.assertEqual(res_empty["quality_band"], "Insufficient Data (Unknown Signals)")
        self.assertLessEqual(res_empty["scores"]["overall_audience_quality"], 55.0)
        self.assertGreaterEqual(res_empty["unknown_signals_count"], 6)
        self.assertEqual(res_empty["signal_breakdown"]["fake_followers_pct"]["status"], "unknown")
        self.assertEqual(res_empty["signal_breakdown"]["engagement_rate_vs_tier"]["status"], "unknown")
        self.assertEqual(res_empty["signal_breakdown"]["likes_comments_views"]["views_status"], "unknown")
        self.assertEqual(res_empty["signal_breakdown"]["like_to_comment_ratio"]["status"], "unknown")
        self.assertEqual(res_empty["signal_breakdown"]["audience_age"]["status"], "unknown")
        self.assertEqual(res_empty["signal_breakdown"]["audience_gender"]["status"], "unknown")
        self.assertEqual(res_empty["signal_breakdown"]["audience_location"]["status"], "unknown")
        self.assertIsNone(res_empty["complementary_context"]["anomaly_status"])
        self.assertIsNone(res_empty["complementary_context"]["anomaly_risk_score"])

        # Negative & non-finite inputs sanitized safely to unknown
        bad_profile = {
            "influencer_id": "aud_bad_nums",
            "followers": -100,
            "average_likes": -20,
            "average_comments": float("nan"),
            "average_views": float("inf"),
            "engagement_rate": -1.5,
            "fake_followers_pct": -5.0,
        }
        res_bad = analyze_audience_quality(bad_profile)
        self.assertEqual(res_bad["signal_breakdown"]["fake_followers_pct"]["status"], "unknown")
        self.assertEqual(res_bad["signal_breakdown"]["like_to_comment_ratio"]["status"], "unknown")
        self.assertEqual(res_bad["complementary_context"]["anomaly_status"], "Normal Pattern")

    def test_all_1200_dataset_records_score_cleanly_and_complement_profile(self):
        self.assertEqual(len(self.influencers), 1200)
        for rec in self.influencers:
            res = analyze_audience_quality(rec)
            overall = res["scores"]["overall_audience_quality"]
            self.assertGreaterEqual(overall, 0.0)
            self.assertLessEqual(overall, 100.0)

        profile = analyze_influencer_profile(self.influencers[1])
        self.assertIn("trust_radar", profile)
        self.assertIn("anomaly_analysis", profile)
        self.assertIn("audience_quality_analysis", profile)
        self.assertIsNone(profile["audience_quality_analysis"]["complementary_context"]["anomaly_status"])
        self.assertEqual(profile["audience_quality_analysis"]["scoring_mode"], "observed_only")

    def test_custom_weights_validation(self):
        norm = validate_audience_quality_weights(
            {
                "audience_authenticity": 0.5,
                "audience_engagement_quality": 0.5,
                "audience_consistency": 0.0,
                "audience_demographic_completeness": 0.0,
            }
        )
        self.assertAlmostEqual(sum(norm.values()), 1.0)

        for bad in [
            {"audience_authenticity": -0.2},
            {"unknown_dim": 1.0},
            {"audience_authenticity": True},
            {
                "audience_authenticity": 0.0,
                "audience_engagement_quality": 0.0,
                "audience_consistency": 0.0,
                "audience_demographic_completeness": 0.0,
            },
        ]:
            with self.assertRaises(ValueError):
                validate_audience_quality_weights(bad)
