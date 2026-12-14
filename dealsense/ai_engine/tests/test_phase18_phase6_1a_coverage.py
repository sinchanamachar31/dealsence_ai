"""Phase 6.1A tests: Synthetic historical post dataset integrity & Performance Intelligence wiring."""

import json
import unittest
from datetime import date
from pathlib import Path

from ai_engine.intelligence.performance_intelligence import (
    analyze_influencer_performance_intelligence,
)

UNIFIED_PATH = (
    Path(__file__).resolve().parents[1]
    / "datasets"
    / "processed"
    / "unified_influencers.json"
)
SYNTHETIC_POST_HISTORY_PATH = (
    Path(__file__).resolve().parents[1]
    / "datasets"
    / "synthetic"
    / "synthetic_post_history_v1.json"
)


class TestPhase61ASyntheticPostHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.creators = json.loads(UNIFIED_PATH.read_text(encoding="utf-8"))
        cls.creator_by_id = {c["influencer_id"]: c for c in cls.creators}
        cls.history_doc = json.loads(SYNTHETIC_POST_HISTORY_PATH.read_text(encoding="utf-8"))
        cls.posts = cls.history_doc["posts"]

    def test_dataset_schema_uniqueness_dates_and_variations(self) -> None:
        self.assertEqual(len(self.creators), 1200)
        self.assertEqual(self.history_doc["data_source"], "synthetic")
        self.assertEqual(len(self.posts), 12000)

        post_ids = [p["post_id"] for p in self.posts]
        self.assertEqual(len(set(post_ids)), 12000)

        by_creator = {}
        for post in self.posts:
            self.assertEqual(post["data_source"], "synthetic")
            cid = post["creator_id"]
            self.assertIn(cid, self.creator_by_id)
            creator = self.creator_by_id[cid]
            self.assertEqual(post["creator_handle"], creator["instagram_handle"])
            self.assertEqual(post["content_category"], creator["content_niche"])
            self.assertIsInstance(post["likes"], int)
            self.assertGreaterEqual(post["likes"], 0)
            self.assertIsInstance(post["comments"], int)
            self.assertGreaterEqual(post["comments"], 0)
            if creator.get("average_views") is None:
                self.assertIsNone(post["views"])
            else:
                self.assertIsInstance(post["views"], int)
                self.assertGreaterEqual(post["views"], post["likes"] + post["comments"])
            # Valid ISO date check
            date.fromisoformat(post["post_date"])
            by_creator.setdefault(cid, []).append(post)

        self.assertEqual(len(by_creator), 1200)
        for cid, plist in by_creator.items():
            self.assertEqual(len(plist), 10)
            dates = [p["post_date"] for p in plist]
            self.assertEqual(dates, sorted(dates))
            self.assertTrue(all(dates[i] < dates[i + 1] for i in range(len(dates) - 1)))
            interactions = [p["likes"] + p["comments"] for p in plist]
            if self.creator_by_id[cid]["average_likes"] > 0:
                self.assertGreater(len(set(interactions)), 1)

    def test_performance_intelligence_consistency_and_isolation(self) -> None:
        # Sample across all 10 niches + confirm all 1,200 get valid consistency score
        scores = []
        for creator in self.creators:
            res = analyze_influencer_performance_intelligence(creator)
            cons = res["metrics"]["consistency"]
            self.assertIsNotNone(cons["score"])
            self.assertEqual(cons["post_count_evaluated"], 10)
            self.assertEqual(cons["post_history_source"], "synthetic_post_history_v1")
            self.assertEqual(cons["data_source"], "synthetic")
            self.assertEqual(res["data_source"], "synthetic")
            scores.append(cons["score"])

        self.assertGreater(len(set(scores)), 10)

        # Explicit post_history on a synthetic creator must NEVER be overwritten
        sample = self.creators[0]
        res_empty = analyze_influencer_performance_intelligence({**sample, "post_history": []})
        self.assertIsNone(res_empty["metrics"]["consistency"]["score"])
        self.assertEqual(res_empty["metrics"]["consistency"]["status"], "insufficient_post_history")

        res_bad = analyze_influencer_performance_intelligence(
            {**sample, "post_history": [{"likes": "bad"}]}
        )
        self.assertIsNone(res_bad["metrics"]["consistency"]["score"])

        # Observed or simulated Instagram records must NEVER pull synthetic post history
        observed_same_id = {
            "influencer_id": sample["influencer_id"],
            "instagram_handle": sample["instagram_handle"],
            "content_niche": sample["content_niche"],
            "follower_tier": sample["follower_tier"],
            "followers": sample["followers"],
            "average_likes": sample["average_likes"],
            "average_comments": sample["average_comments"],
            "candidate_source": "instagram_backend",
            "data_source_type": "EXTERNAL_API",
            "data_source": "observed_instagram",
        }
        res_obs = analyze_influencer_performance_intelligence(observed_same_id)
        self.assertIsNone(res_obs["metrics"]["consistency"]["score"])
        self.assertEqual(res_obs["metrics"]["consistency"]["post_history_source"], "unavailable")


if __name__ == "__main__":
    unittest.main()
