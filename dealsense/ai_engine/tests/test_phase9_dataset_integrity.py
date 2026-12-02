import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from scripts.correct_dataset import (
    calculate_safe_engagement_rate,
    apply_dataset_integrity_corrections,
)
from scripts.validate_dataset import (
    CANONICAL_PATH,
    LEGACY_MIRROR_PATH,
    load_dataset,
    validate_record,
    check_dataset_copy_consistency,
)


class TestPhase9DatasetIntegrity(unittest.TestCase):
    def test_engagement_rate_formula_and_rounding(self):
        # ((255 + 17) / 6000) * 100 = 4.5333... -> 4.53
        er = calculate_safe_engagement_rate(likes=255, comments=17, followers=6000)
        self.assertEqual(er, 4.53)

    def test_zero_and_missing_followers_handled_safely(self):
        self.assertIsNone(calculate_safe_engagement_rate(likes=100, comments=10, followers=0))
        self.assertIsNone(calculate_safe_engagement_rate(likes=100, comments=10, followers=-50))
        self.assertIsNone(calculate_safe_engagement_rate(likes=100, comments=10, followers=None))
        self.assertIsNone(calculate_safe_engagement_rate(likes=100, comments=10, followers=True))

    def test_missing_or_invalid_likes_and_comments_handled_safely(self):
        self.assertIsNone(calculate_safe_engagement_rate(likes=None, comments=10, followers=5000))
        self.assertIsNone(calculate_safe_engagement_rate(likes=100, comments=None, followers=5000))
        self.assertIsNone(calculate_safe_engagement_rate(likes=-5, comments=10, followers=5000))
        self.assertIsNone(calculate_safe_engagement_rate(likes=100, comments="bad", followers=5000))

        # Skipping invalid source does not crash batch correction
        sample = [
            {
                "influencer_id": "inf_edge_1",
                "instagram_handle": "@edge_1",
                "followers": 0,
                "average_likes": None,
                "average_comments": 5,
                "engagement_rate": 2.5,
                "estimated_collaboration_price": 4000.0,
                "collaboration_price": 0,
            }
        ]
        corrected, stats = apply_dataset_integrity_corrections(sample)
        self.assertEqual(stats["er_skipped_invalid_source"], 1)
        self.assertEqual(corrected[0]["engagement_rate"], 2.5)
        self.assertEqual(corrected[0]["data_source_type"], "SYNTHETIC")
        self.assertNotIn("collaboration_price", corrected[0])
        self.assertIs(corrected[0]["price_is_estimated"], False)

    def test_canonical_dataset_1200_integrity_source_prices_and_duplicates(self):
        records = load_dataset(str(CANONICAL_PATH))
        self.assertEqual(len(records), 1200)

        ids = [r.get("influencer_id") for r in records]
        handles = [r.get("instagram_handle") for r in records]
        self.assertEqual(len(set(ids)), 1200)
        self.assertEqual(len(set(handles)), 1200)

        est_true = sum(1 for r in records if r.get("price_is_estimated") is True)
        est_false = sum(1 for r in records if r.get("price_is_estimated") is False)
        self.assertEqual(est_true, 124)
        self.assertEqual(est_false, 1076)

        for idx, rec in enumerate(records):
            self.assertEqual(rec.get("data_source_type"), "SYNTHETIC")
            self.assertNotIn("campaign_success_score", rec)
            self.assertNotIn("collaboration_price", rec)
            issues = validate_record(rec)
            self.assertEqual(issues, [], f"Record {idx} ({rec.get('influencer_id')}) has issues: {issues}")

    def test_dataset_copy_consistency(self):
        sync = check_dataset_copy_consistency(CANONICAL_PATH, LEGACY_MIRROR_PATH)
        self.assertTrue(sync["canonical_exists"])
        self.assertTrue(sync["legacy_mirror_exists"])
        self.assertFalse(sync["datasets_processed_copy_exists"])
        self.assertTrue(sync["canonical_and_legacy_mirror_in_sync"])


if __name__ == "__main__":
    unittest.main()
