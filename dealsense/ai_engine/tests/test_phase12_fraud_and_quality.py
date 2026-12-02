import json
import math
import random
import unittest
from pathlib import Path

from ai_engine.intelligence.fraud_detector import (
    ANOMALY_DISCLAIMER,
    InfluencerAnomalyDetector,
    _compute_ratios,
    detect_influencer_anomalies,
)
from ai_engine.intelligence.influencer_analyzer import (
    analyze_influencer_profile,
    build_trust_radar,
)
from ai_engine.recommendation.explainability import compare_two_influencers
from ai_engine.recommendation.matching_engine import SmartMatchingEngine


DATASET_PATH = (
    Path(__file__).resolve().parents[1]
    / "datasets"
    / "processed"
    / "unified_influencers.json"
)


class TestPhase12FraudAndQuality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with DATASET_PATH.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        cls.influencers = data if isinstance(data, list) else data.get("influencers", [])
        cls.engine = SmartMatchingEngine(dataset_path=str(DATASET_PATH))

    @staticmethod
    def _make_engine(records):
        engine = SmartMatchingEngine(dataset_path="__nonexistent__.json")
        engine.influencers = records
        engine._fit_nlp_vectorizer()
        return engine

    def test_anomaly_detector_flags_outlier_and_keeps_disclaimer(self):
        detector = InfluencerAnomalyDetector().fit(self.influencers)
        clean_profile = {
            "influencer_id": "test_clean",
            "followers": 80000,
            "average_likes": 2800,
            "average_comments": 140,
            "average_views": 25000,
            "engagement_rate": ((2800 + 140) / 80000) * 100,
            "fake_followers_pct": 4.0,
        }
        outlier_profile = {
            "influencer_id": "test_outlier",
            "followers": 100000,
            "average_likes": 12000,
            "average_comments": 10,
            "average_views": 1000,
            "engagement_rate": 1.0,
            "fake_followers_pct": 32.0,
        }

        clean_res = detector.analyze(clean_profile)
        outlier_res = detector.analyze(outlier_profile)

        self.assertEqual(clean_res["disclaimer"], ANOMALY_DISCLAIMER)
        self.assertEqual(outlier_res["disclaimer"], ANOMALY_DISCLAIMER)
        self.assertGreater(outlier_res["anomaly_risk_score"], clean_res["anomaly_risk_score"])
        self.assertEqual(outlier_res["anomaly_status"], "High Review Priority")
        self.assertGreater(len(outlier_res["suspicious_patterns"]), 0)
        self.assertIn("tier_robust_z", outlier_res["statistical_signals"])

    def test_anomaly_detector_handles_missing_views_and_tiny_catalog(self):
        tiny_catalog = [
            {
                "influencer_id": f"tiny_{i}",
                "followers": 20000 + i * 1000,
                "average_likes": 600,
                "average_comments": 30,
                "engagement_rate": 3.15,
                "fake_followers_pct": 5.0,
            }
            for i in range(5)
        ]
        detector = InfluencerAnomalyDetector().fit(tiny_catalog)
        res = detector.analyze(tiny_catalog[0])
        self.assertIn("anomaly_risk_score", res)
        self.assertFalse(res["statistical_signals"]["isolation_forest_outlier"])
        self.assertIsNone(res["statistical_signals"]["isolation_forest_score"])

        standalone = detect_influencer_anomalies(
            {
                "influencer_id": "no_views",
                "followers": 50000,
                "average_likes": 1500,
                "average_comments": 75,
                "engagement_rate": 3.15,
                "fake_followers_pct": 6.0,
            }
        )
        self.assertEqual(standalone["disclaimer"], ANOMALY_DISCLAIMER)
        self.assertEqual(standalone["anomaly_status"], "Normal Pattern")

    def test_trust_radar_and_profile_analysis_integrate_anomaly_report(self):
        flagged = {
            "influencer_id": "flagged_01",
            "instagram_handle": "@flagged_creator",
            "content_niche": "Tech & Gadgets",
            "followers": 120000,
            "follower_tier": "macro",
            "average_likes": 9000,
            "average_comments": 15,
            "average_views": 900,
            "engagement_rate": 0.8,
            "fake_followers_pct": 35.0,
            "estimated_collaboration_price": 1200.0,
            "price_is_estimated": True,
        }
        anomaly_report = self.engine.anomaly_detector.analyze(flagged)
        radar = build_trust_radar(flagged, anomaly_report=anomaly_report)
        profile = analyze_influencer_profile(flagged, anomaly_report=anomaly_report)

        self.assertIn("anomaly_risk_score", radar)
        self.assertIn("anomaly_status", radar)
        self.assertEqual(radar["anomaly_disclaimer"], ANOMALY_DISCLAIMER)
        self.assertTrue(radar["risk_level"].startswith("High Caution"))
        self.assertIn("anomaly_analysis", profile)
        self.assertEqual(profile["trust_radar"]["anomaly_risk_score"], radar["anomaly_risk_score"])

    def test_dynamic_reason_does_not_claim_strong_niche_when_weak(self):
        recs = self.engine.recommend(
            {
                "product_name": "Industrial CNC Milling Coolant",
                "product_category": "Aerospace Metallurgy",
                "product_description": "Industrial CNC coolant for aerospace alloy machining.",
                "keywords": ["metallurgy", "cnc", "alloy", "coolant"],
                "budget": 5000.0,
                "target_audience": {"age_range": "25-34", "gender": "all", "location": "USA"},
            },
            top_k=5,
        )
        self.assertGreater(len(recs), 0)
        for rec in recs:
            niche_score = rec["niche_score"]
            if niche_score < 50:
                self.assertNotIn("Strong Aerospace Metallurgy niche alignment", rec["reason"])

    def test_related_niche_taxonomy_credit_and_trust_penalty(self):
        related_inf = {
            "influencer_id": "rel_1",
            "instagram_handle": "@fashion_rel",
            "content_niche": "Fashion & Lifestyle",
            "bio": "Daily style and wardrobe curation",
            "content_topics": ["style", "wardrobe"],
            "content_text": "Fashion lifestyle daily style wardrobe curation",
            "followers": 60000,
            "follower_tier": "micro",
            "average_likes": 2400,
            "average_comments": 120,
            "average_views": 18000,
            "engagement_rate": 4.2,
            "fake_followers_pct": 5.0,
            "estimated_collaboration_price": 800.0,
            "price_is_estimated": True,
            "audience_age": "18-24",
            "audience_gender_distribution": {"female": 80, "male": 20},
            "audience_location": "USA",
            "audience_interests": ["fashion", "lifestyle"],
            "evidence_confidence_score": 85.0,
        }
        unrelated_inf = dict(
            related_inf,
            influencer_id="unrel_1",
            instagram_handle="@auto_unrel",
            content_niche="Automotive",
            content_text="Automotive engine repair turbo",
        )
        local_engine = self._make_engine([related_inf, unrelated_inf])
        product = {
            "product_name": "Hydrating Lipstick",
            "product_category": "Beauty & Skincare",
            "product_description": "Long-wear hydrating lipstick for everyday wear.",
            "keywords": ["cosmetics"],
            "budget": 2000.0,
            "target_audience": {"age_range": "18-24", "gender": "female", "location": "USA"},
        }
        recs = local_engine.recommend(product, top_k=2)
        by_id = {r["influencer_id"]: r for r in recs}
        self.assertGreater(
            by_id["rel_1"]["niche_score"],
            by_id["unrel_1"]["niche_score"],
        )

        clean_cand = dict(
            related_inf,
            influencer_id="clean_cand",
            instagram_handle="@clean_cand",
            content_niche="Beauty & Skincare",
            content_text="Beauty skincare makeup cosmetics lipstick tutorial",
        )
        risky_cand = dict(
            clean_cand,
            influencer_id="risky_cand",
            instagram_handle="@risky_cand",
            fake_followers_pct=35.0,
            average_likes=10000,
            average_comments=10,
            average_views=800,
            engagement_rate=0.5,
        )
        risk_engine = self._make_engine([clean_cand, risky_cand])
        risk_recs = risk_engine.recommend(product, top_k=2)
        r_map = {r["influencer_id"]: r for r in risk_recs}
        self.assertGreater(
            r_map["risky_cand"]["match_autopsy"]["trust_risk_penalty"],
            0.0,
        )
        self.assertLessEqual(r_map["risky_cand"]["match_score"], 84.0)
        self.assertGreater(r_map["clean_cand"]["match_score"], r_map["risky_cand"]["match_score"])

    def test_invalid_weights_raise_value_error(self):
        product = {
            "product_name": "Running Shoes",
            "product_category": "Fitness",
            "product_description": "Lightweight cushioned running shoes for daily training.",
            "keywords": ["running", "shoes"],
            "budget": 2000.0,
        }
        cases = [
            ({"niche_weight": -0.2, "audience_weight": 0.5}, "non-negative"),
            ({"unknown_component": 1.0}, "Unknown weight key"),
            (
                {
                    "niche_weight": 0.0,
                    "audience_weight": 0.0,
                    "engagement_weight": 0.0,
                    "budget_weight": 0.0,
                    "location_weight": 0.0,
                },
                "greater than zero",
            ),
        ]
        for bad_weights, expected_msg in cases:
            with self.assertRaisesRegex(ValueError, expected_msg):
                self.engine.recommend(product, weights=bad_weights)

    def test_candidate_ids_filter_and_compare_fields(self):
        inf_a = self.influencers[0]
        inf_b = self.influencers[5]
        id_a = inf_a["influencer_id"]
        id_b = inf_b["influencer_id"]
        product = {
            "product_name": "Wireless Earbuds",
            "product_category": "Tech & Gadgets",
            "product_description": "Noise-cancelling wireless earbuds with fast charging.",
            "keywords": ["audio", "wireless", "tech"],
            "budget": 3000.0,
        }
        scoped = self.engine.recommend(product, top_k=2, candidate_ids={id_a, id_b})
        self.assertEqual({r["influencer_id"] for r in scoped}, {id_a, id_b})
        eval_by_id = {r["influencer_id"]: r for r in scoped}

        comp = compare_two_influencers(inf_a, eval_by_id[id_a], inf_b, eval_by_id[id_b])
        self.assertIn("price_is_estimated", comp["influencer_a"])
        self.assertIn("trust_risk_level", comp["influencer_a"])
        self.assertIn("price_is_estimated", comp["influencer_b"])
        self.assertIn("trust_risk_level", comp["influencer_b"])
        self.assertIn("differentiating_factors", comp)

    def test_negative_and_nonfinite_inputs_sanitized_safely(self):
        detector = self.engine.anomaly_detector
        baseline = {
            "influencer_id": "negative_metric_probe",
            "follower_tier": "micro",
            "followers": 50000,
            "average_likes": 1500,
            "average_comments": 75,
            "average_views": 15000,
            "engagement_rate": 3.15,
            "fake_followers_pct": 4.0,
        }
        cases = [
            ("average_likes", "comment_to_like", "view_to_like"),
            ("average_comments", "comment_to_like", None),
            ("average_views", "view_to_follower", "view_to_like"),
            ("followers", "view_to_follower", None),
        ]
        for field, *invalid_signals in cases:
            rec = dict(baseline, **{field: -1})
            ratios = _compute_ratios(rec)
            for signal in invalid_signals:
                if signal:
                    self.assertIsNone(ratios[signal], msg=f"{field} was used in {signal}")
            report = detector.analyze(rec)
            self.assertFalse(
                any(f"{field.replace('average_', '').replace('_', ' ')}" in pattern for pattern in report["suspicious_patterns"]),
                msg=f"Invalid {field} was described as suspicious: {report['suspicious_patterns']}",
            )

        invalid_rate = _compute_ratios(dict(baseline, engagement_rate=-1))
        self.assertAlmostEqual(invalid_rate["er"], 3.15)
        self.assertEqual(invalid_rate["er_rel_diff"], 0.0)

        invalid_cases = [
            {
                "influencer_id": "nan_inf",
                "follower_tier": "micro",
                "followers": 10000,
                "average_likes": float("nan"),
                "average_comments": float("inf"),
                "average_views": float("-inf"),
                "engagement_rate": float("nan"),
                "fake_followers_pct": float("inf"),
            },
            {
                "influencer_id": "zero_followers",
                "follower_tier": "nano",
                "followers": 0,
                "average_likes": 0,
                "average_comments": 0,
                "average_views": 0,
                "engagement_rate": 0.0,
                "fake_followers_pct": 0.0,
            },
        ]
        for rec in invalid_cases:
            res = detector.analyze(rec)
            self.assertEqual(res["anomaly_status"], "Normal Pattern", msg=f"Failed for {rec['influencer_id']}: {res}")
            self.assertFalse(
                any("comment-to-like" in pat for pat in res["suspicious_patterns"]),
                msg=f"Invalid negative comment triggered comment ratio for {rec['influencer_id']}",
            )
            self.assertFalse(res["statistical_signals"]["isolation_forest_outlier"])
            self.assertTrue(math.isfinite(res["anomaly_risk_score"]))
            for score in res["statistical_signals"]["tier_robust_z"].values():
                self.assertTrue(score is None or math.isfinite(score))

    def test_extreme_finite_metrics_never_emit_nonfinite_scores(self):
        detector = self.engine.anomaly_detector
        profile = {
            "influencer_id": "extreme_finite",
            "follower_tier": "micro",
            "followers": 1e-308,
            "average_likes": 1e308,
            "average_comments": 1e308,
            "average_views": 1e308,
            "engagement_rate": 1e308,
            "fake_followers_pct": 4.0,
        }
        ratios = _compute_ratios(profile)
        self.assertTrue(
            all(value is None or math.isfinite(value) for value in ratios.values() if isinstance(value, (int, float)))
        )
        report = detector.analyze(profile)
        self.assertTrue(math.isfinite(report["anomaly_risk_score"]))
        self.assertTrue(
            all(
                value is None or math.isfinite(value)
                for value in report["statistical_signals"]["tier_robust_z"].values()
            )
        )
        isolation_score = report["statistical_signals"]["isolation_forest_score"]
        self.assertTrue(isolation_score is None or math.isfinite(isolation_score))

    def test_isolation_forest_reproducible_across_reversed_and_shuffled_orders(self):
        base_det = InfluencerAnomalyDetector().fit(self.influencers)
        rev_det = InfluencerAnomalyDetector().fit(list(reversed(self.influencers)))
        shuffled = list(self.influencers)
        random.Random(123).shuffle(shuffled)
        shuf_det = InfluencerAnomalyDetector().fit(shuffled)
        self.assertEqual(base_det.random_state, 42)

        sample = self.influencers[:40]
        base_out = base_det.analyze_batch(sample)
        rev_out = rev_det.analyze_batch(sample)
        shuf_out = shuf_det.analyze_batch(sample)

        self.assertEqual(base_out, rev_out)
        self.assertEqual(base_out, shuf_out)

    def test_dynamic_reason_keeps_estimated_price_and_exact_niche_caveat(self):
        cand = {
            "influencer_id": "est_exact_niche",
            "instagram_handle": "@est_exact_niche",
            "content_niche": "Beauty & Skincare",
            "bio": "Lifestyle vlog updates",
            "content_topics": ["vlog"],
            "content_text": "Lifestyle vlog updates daily journal",
            "followers": 90000,
            "follower_tier": "micro",
            "average_likes": 12000,
            "average_comments": 10,
            "average_views": 700,
            "engagement_rate": 0.45,
            "fake_followers_pct": 30.0,
            "estimated_collaboration_price": 8000.0,
            "price_is_estimated": True,
            "audience_age": {"45+": 90.0},
            "audience_gender_distribution": {"male": 95, "female": 5},
            "audience_location": "USA",
            "audience_interests": ["automotive"],
            "evidence_confidence_score": 65.0,
        }
        local_engine = self._make_engine([cand])
        product = {
            "product_name": "Cryogenic Aerospace Sealant",
            "product_category": "Beauty & Skincare",
            "product_description": "Specialized polymer compound formulation.",
            "marketing_budget": 1000.0,
            "target_customer_age": "18-24",
            "target_customer_gender": "female",
            "target_location": "Mumbai",
        }
        recs = local_engine.recommend(product, top_k=1)
        reason = recs[0]["reason"]
        self.assertIn("unverified estimated price", reason)
        self.assertIn("keyword/description overlap", reason)

    def test_low_confidence_caution_is_explained_as_incomplete_data(self):
        creator = {
            "influencer_id": "low_confidence",
            "instagram_handle": "@low_confidence",
            "content_niche": "Beauty & Skincare",
            "content_text": "beauty skincare product review",
            "followers": 50000,
            "follower_tier": "micro",
            "average_likes": 1500,
            "average_comments": 75,
            "average_views": 12000,
            "engagement_rate": 3.15,
            "fake_followers_pct": 2.0,
            "estimated_collaboration_price": 5000.0,
            "price_is_estimated": False,
            "evidence_confidence_score": 50.0,
        }
        local_engine = self._make_engine([creator])
        recommendation = local_engine.recommend(
            {
                "product_name": "Beauty serum",
                "product_category": "Beauty & Skincare",
                "product_description": "Daily hydrating serum",
                "budget": 10000.0,
            },
            top_k=1,
        )[0]

        self.assertIn("incomplete profile metrics", recommendation["reason"])
        self.assertNotIn("bot caution", recommendation["reason"])
        penalties = recommendation["match_autopsy"]["score_penalties"]
        self.assertTrue(any("Incomplete profile metrics" in item for item in penalties))
        self.assertFalse(any("anomaly / bot caution" in item for item in penalties))

    def test_product_nlp_tier_guidance_and_non_double_counted_keywords(self):
        base_inf = {
            "influencer_id": "nano_exact",
            "instagram_handle": "@nano_exact",
            "content_niche": "Beauty & Skincare",
            "bio": "Skincare sunscreen reviews",
            "content_topics": ["sunscreen", "spf"],
            "content_text": "Beauty skincare sunscreen spf daily review",
            "followers": 8000,
            "follower_tier": "nano",
            "average_likes": 360,
            "average_comments": 18,
            "average_views": 2500,
            "engagement_rate": 4.72,
            "fake_followers_pct": 2.0,
            "estimated_collaboration_price": 4500.0,
            "price_is_estimated": False,
            "audience_age": {"18-24": 45.0, "25-34": 45.0},
            "audience_gender_distribution": {"female": 80, "male": 20},
            "audience_location": "India",
            "audience_interests": ["skincare", "sunscreen"],
            "evidence_confidence_score": 90.0,
        }
        local_engine = self._make_engine([base_inf])
        product_clean = {
            "product_name": "Matte Sunscreen Gel",
            "product_category": "Beauty & Skincare",
            "product_description": "Lightweight matte sunscreen gel for daily sun protection.",
            "cleaned_search_text": "matte sunscreen gel lightweight daily sun protection",
            "marketing_budget": 10000.0,
            "recommended_influencer_tier": "nano",
        }
        product_dup_kw = {
            **product_clean,
            "extracted_keywords": ["sunscreen", "matte", "gel", "daily"],
        }
        rec_a = local_engine.recommend(product_clean, top_k=1)[0]
        rec_b = local_engine.recommend(product_dup_kw, top_k=1)[0]
        self.assertEqual(rec_a["niche_score"], rec_b["niche_score"])
        self.assertIn("tier_guidance_bonus", rec_b["match_autopsy"]["weighted_contributions"])
        self.assertEqual(rec_b["match_autopsy"]["weighted_contributions"]["tier_guidance_bonus"], 3.0)

        product_no_budget = {
            "product_name": "Matte Sunscreen Gel",
            "product_category": "Beauty & Skincare",
            "product_description": "Lightweight matte sunscreen gel for daily sun protection.",
            "cleaned_search_text": "matte sunscreen gel lightweight daily sun protection",
        }
        rec_nobud = local_engine.recommend(product_no_budget, top_k=1)[0]
        self.assertNotIn("tier_guidance_bonus", rec_nobud["match_autopsy"]["weighted_contributions"])

    def test_product_keyword_guidance_uses_distinct_topic_evidence_once(self):
        base_creator = {
            "influencer_id": "topic_only",
            "instagram_handle": "@topic_only",
            "content_niche": "Beauty & Skincare",
            "content_text": (
                "daily beauty creator videos product review lifestyle skin care "
                "routine wellness tutorials fragrance makeup trends community stories"
            ),
            "content_topics": ["retinol"],
            "followers": 20000,
            "follower_tier": "micro",
            "average_likes": 600,
            "average_comments": 30,
            "average_views": 5000,
            "engagement_rate": 3.15,
            "fake_followers_pct": 2.0,
            "estimated_collaboration_price": 3000.0,
            "price_is_estimated": False,
            "evidence_confidence_score": 90.0,
        }
        product = {
            "product_name": "retinol",
            "product_category": "Finance & Investing",
            "product_description": "retinol",
            "cleaned_search_text": "daily retinol",
            "extracted_keywords": ["retinol"],
            "budget": 10000.0,
        }
        without_topic_metadata = dict(
            base_creator,
            influencer_id="no_topic_metadata",
            instagram_handle="@no_topic_metadata",
            content_topics=[],
        )
        topic_engine = self._make_engine([base_creator, without_topic_metadata])
        topic_results = {
            result["influencer_id"]: result
            for result in topic_engine.recommend(
                product, top_k=2, matching_mode="tfidf"
            )
        }
        self.assertGreater(
            topic_results["topic_only"]["niche_score"],
            topic_results["no_topic_metadata"]["niche_score"],
        )
        topic_results_tfidf = {
            result["influencer_id"]: result
            for result in topic_engine.recommend(product, top_k=2, matching_mode="tfidf")
        }
        self.assertAlmostEqual(
            topic_results_tfidf["topic_only"]["niche_score"]
            - topic_results_tfidf["no_topic_metadata"]["niche_score"],
            3.0,
        )

        text_creator = dict(
            base_creator,
            influencer_id="text_topic",
            instagram_handle="@text_topic",
            content_text=base_creator["content_text"] + " retinol",
        )
        without_topic_metadata = dict(
            text_creator,
            influencer_id="text_only",
            instagram_handle="@text_only",
            content_topics=[],
        )
        text_engine = self._make_engine([text_creator, without_topic_metadata])
        text_results = {
            result["influencer_id"]: result
            for result in text_engine.recommend(
                product, top_k=2, matching_mode="tfidf"
            )
        }
        self.assertEqual(
            text_results["text_topic"]["niche_score"],
            text_results["text_only"]["niche_score"],
        )
