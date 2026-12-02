import csv
import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ai_engine.evaluation.evaluate_human_relevance import (
    precision_at_k,
    recall_at_k,
    dcg_at_k,
    ndcg_at_k,
    evaluate_from_human_labels,
)
from ai_engine.recommendation.matching_engine import SmartMatchingEngine


class TestEvaluationMetrics(unittest.TestCase):
    def test_manual_verified_metrics_example(self):
        # Manually verified ranked relevance sequence over 10 candidates
        # Full ground-truth pool has 12 candidates: labels [2, 2, 2, 1, 1, 1, 0, 0, 0, 0, 0, 0]
        # Total relevant (>= 1) = 6
        ranked = [2, 0, 1, 0, 2, 1, 0, 0, 1, 0]
        full_pool = [2, 2, 2, 1, 1, 1, 0, 0, 0, 0, 0, 0]

        # Top 5 = [2, 0, 1, 0, 2] -> 3 relevant (>= 1)
        self.assertAlmostEqual(precision_at_k(ranked, 5, relevance_threshold=1), 3 / 5, places=6)
        self.assertAlmostEqual(recall_at_k(ranked, full_pool, 5, relevance_threshold=1), 3 / 6, places=6)

        # Top 10 = [2, 0, 1, 0, 2, 1, 0, 0, 1, 0] -> 5 relevant (>= 1)
        self.assertAlmostEqual(precision_at_k(ranked, 10, relevance_threshold=1), 5 / 10, places=6)

        # Hand-calculated DCG@5:
        # i=0: (2^2 - 1) / log2(2) = 3 / 1.0 = 3.0
        # i=1: 0
        # i=2: (2^1 - 1) / log2(4) = 1 / 2.0 = 0.5
        # i=3: 0
        # i=4: (2^2 - 1) / log2(6) = 3 / log2(6)
        expected_dcg5 = 3.0 + 0.5 + (3.0 / math.log2(6))
        # Ideal top 5 from full_pool = [2, 2, 2, 1, 1]:
        expected_idcg5 = (
            (3.0 / math.log2(2))
            + (3.0 / math.log2(3))
            + (3.0 / math.log2(4))
            + (1.0 / math.log2(5))
            + (1.0 / math.log2(6))
        )
        self.assertAlmostEqual(dcg_at_k(ranked, 5), expected_dcg5, places=6)
        self.assertAlmostEqual(
            ndcg_at_k(ranked, full_pool, 5),
            expected_dcg5 / expected_idcg5,
            places=6,
        )

        # Hand-calculated DCG@10 and IDCG@10 (ideal top 10 = [2, 2, 2, 1, 1, 1, 0, 0, 0, 0]):
        expected_dcg10 = expected_dcg5 + (1.0 / math.log2(7)) + (1.0 / math.log2(10))
        expected_idcg10 = expected_idcg5 + (1.0 / math.log2(7))
        self.assertAlmostEqual(dcg_at_k(ranked, 10), expected_dcg10, places=6)
        self.assertAlmostEqual(
            ndcg_at_k(ranked, full_pool, 10),
            expected_dcg10 / expected_idcg10,
            places=6,
        )

    def test_empty_template_refuses_evaluation(self):
        csv_path = os.path.abspath("ai_engine/datasets/evaluation/human_relevance_labels.csv")
        if os.path.exists(csv_path):
            with self.assertRaises(ValueError):
                evaluate_from_human_labels(csv_path=csv_path, report_path=None)

    def test_partially_missing_labels_refuses_evaluation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_file = os.path.join(tmpdir, "partial.csv")
            with open(csv_file, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=["product_id", "product_name", "product_category", "product_description", "influencer_id", "reviewer_label"],
                )
                writer.writeheader()
                writer.writerow({
                    "product_id": "p1", "product_name": "P", "product_category": "Beauty & Skincare",
                    "product_description": "D", "influencer_id": "inf_1001", "reviewer_label": 2,
                })
                writer.writerow({
                    "product_id": "p1", "product_name": "P", "product_category": "Beauty & Skincare",
                    "product_description": "D", "influencer_id": "inf_1002", "reviewer_label": "",
                })
            with self.assertRaises(ValueError):
                evaluate_from_human_labels(csv_path=csv_file, products_path=None, report_path=None)

    def test_phase11_template_integrity_and_dataset_linkage(self):
        import json
        from collections import Counter

        csv_path = os.path.abspath("ai_engine/datasets/evaluation/human_relevance_labels.csv")
        dataset_path = os.path.abspath("ai_engine/datasets/processed/unified_influencers.json")
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        with open(dataset_path, "r", encoding="utf-8") as f:
            infs = {r["influencer_id"]: r for r in json.load(f)}

        self.assertEqual(len(rows), 300)
        prod_counts = Counter(r["product_id"] for r in rows)
        self.assertEqual(len(prod_counts), 15)
        self.assertTrue(all(c == 20 for c in prod_counts.values()))
        for r in rows:
            self.assertIn(r["influencer_id"], infs)
            self.assertEqual(r["reviewer_label"].strip(), "")
            self.assertEqual(r["audience_compatibility"].strip(), "")
            self.assertEqual(r["reviewer_explanation"].strip(), "")
            self.assertEqual(float(r["engagement_rate"]), float(infs[r["influencer_id"]]["engagement_rate"]))

    def test_end_to_end_mini_manual_labeled_csv(self):
        # Construct 10 synthetic creators so engine ranks exact niche creators above off-niche ones
        engine = SmartMatchingEngine(dataset_path="__nonexistent__.json")
        creators = []
        manual_labels = {}
        for idx in range(1, 11):
            is_match = idx <= 4
            cid = f"mini_{idx:02d}"
            creators.append({
                "influencer_id": cid,
                "instagram_handle": f"@mini_{idx:02d}",
                "name": f"Creator {idx}",
                "content_niche": "Beauty & Skincare" if is_match else "Finance & Investing",
                "content_text": (
                    "Beauty Skincare vitamin C facial serum glowing skin"
                    if is_match
                    else "Stock market mutual funds tax planning"
                ),
                "followers": 35000,
                "follower_tier": "micro",
                "engagement_rate": 3.8 if is_match else 2.2,
                "average_likes": 1270 if is_match else 740,
                "average_comments": 60 if is_match else 30,
                "fake_followers_pct": 2.5,
                "audience_age": {"18-24": 0.45, "25-34": 0.35},
                "audience_gender_distribution": {"female": 0.75, "male": 0.25},
                "audience_interests": ["skincare", "clean beauty"] if is_match else ["investing"],
                "audience_location": "India",
                "estimated_collaboration_price": 18000.0,
                "price_is_estimated": False,
                "evidence_confidence_score": 90.0,
                "data_completeness": "high",
            })
            manual_labels[cid] = 2 if idx <= 2 else (1 if idx <= 4 else 0)

        engine.influencers = creators
        engine._fit_nlp_vectorizer()

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_file = os.path.join(tmpdir, "mini_labels.csv")
            with open(csv_file, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=[
                        "product_id",
                        "product_name",
                        "product_category",
                        "product_description",
                        "marketing_budget",
                        "target_location",
                        "influencer_id",
                        "reviewer_label",
                    ],
                )
                writer.writeheader()
                for cid, lbl in manual_labels.items():
                    writer.writerow({
                        "product_id": "mini_prod_01",
                        "product_name": "Glow Vitamin C Serum",
                        "product_category": "Beauty & Skincare",
                        "product_description": "Brightening vitamin C facial serum for skincare routine.",
                        "marketing_budget": 25000.0,
                        "target_location": "India",
                        "influencer_id": cid,
                        "reviewer_label": lbl,
                    })

            report = evaluate_from_human_labels(
                csv_path=csv_file,
                products_path=None,
                report_path=None,
                engine=engine,
            )

        metrics = report["overall_metrics"]
        # All 4 relevant candidates (indices 1..4) must rank in top 5:
        self.assertAlmostEqual(metrics["Precision@5"], 4 / 5, places=4)
        self.assertAlmostEqual(metrics["Precision@10"], 4 / 10, places=4)
        self.assertAlmostEqual(metrics["Recall@5"], 1.0, places=4)
        self.assertGreater(metrics["NDCG@5"], 0.9)
        self.assertGreater(metrics["NDCG@10"], 0.9)

    def test_zero_relevant_query_excluded_from_recall_denominator(self):
        engine = SmartMatchingEngine(dataset_path="__nonexistent__.json")
        engine.influencers = [
            {
                "influencer_id": f"z_{i}",
                "instagram_handle": f"@z_{i}",
                "content_niche": "Beauty & Skincare",
                "content_text": "Beauty Skincare",
                "followers": 20000,
                "follower_tier": "micro",
                "engagement_rate": 4.0,
                "average_likes": 760,
                "average_comments": 40,
                "fake_followers_pct": 2.0,
                "estimated_collaboration_price": 10000.0,
                "price_is_estimated": False,
                "evidence_confidence_score": 90.0,
            }
            for i in range(1, 6)
        ]
        engine._fit_nlp_vectorizer()

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_file = os.path.join(tmpdir, "strict_zero.csv")
            with open(csv_file, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=["product_id", "product_name", "product_category", "product_description", "influencer_id", "reviewer_label"],
                )
                writer.writeheader()
                # Product A has 1 item with label==2; Product B has 0 items with label==2
                for i in range(1, 6):
                    writer.writerow({
                        "product_id": "prod_A", "product_name": "P A", "product_category": "Beauty & Skincare",
                        "product_description": "Beauty Skincare", "influencer_id": f"z_{i}",
                        "reviewer_label": 2 if i == 1 else 1,
                    })
                for i in range(1, 6):
                    writer.writerow({
                        "product_id": "prod_B", "product_name": "P B", "product_category": "Beauty & Skincare",
                        "product_description": "Beauty Skincare", "influencer_id": f"z_{i}",
                        "reviewer_label": 1,
                    })

            rep = evaluate_from_human_labels(
                csv_path=csv_file,
                products_path=None,
                report_path=None,
                relevance_threshold=2,
                engine=engine,
            )
            self.assertEqual(rep["products_with_relevant_candidates"], 1)
            self.assertEqual(rep["products_with_zero_relevant_candidates"], 1)
            self.assertAlmostEqual(rep["overall_metrics"]["Recall@5"], 1.0, places=4)


if __name__ == "__main__":
    unittest.main()
