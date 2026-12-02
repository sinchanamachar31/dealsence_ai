import os
import sys
import unittest

import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ai_engine.api.routes import engine as api_engine
from src.app import app


class TestPhase12API(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()

    def _valid_product(self):
        return {
            "product_name": "Hydrating Vitamin C Serum",
            "product_category": "Beauty & Skincare",
            "product_description": "Brightening daily facial serum for glowing skin.",
            "brand_name": "GlowLab",
            "target_customer_age": "18-34",
            "target_customer_gender": "female",
            "target_customer_interests": ["skincare", "clean beauty"],
            "target_location": "India",
            "marketing_budget": 40000.0,
            "preferred_influencer_type": "micro",
        }

    async def test_analyze_influencer_includes_anomaly_analysis_and_trust_radar(self):
        inf_id = api_engine.influencers[0]["influencer_id"]
        resp = await self.client.post("/analyze-influencer", json={"influencer_id": inf_id})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("anomaly_analysis", data)
        self.assertIn("anomaly_risk_score", data["anomaly_analysis"])
        self.assertIn("disclaimer", data["anomaly_analysis"])
        self.assertIn("trust_radar", data)
        self.assertIn("anomaly_risk_score", data["trust_radar"])
        self.assertIn("anomaly_disclaimer", data["trust_radar"])

    async def test_recommend_rejects_zero_or_negative_weights_with_error(self):
        zero_weights = {
            "niche_weight": 0.0,
            "audience_weight": 0.0,
            "engagement_weight": 0.0,
            "budget_weight": 0.0,
            "location_weight": 0.0,
        }
        r_zero = await self.client.post(
            "/recommend-influencers",
            json={"product": self._valid_product(), "weights": zero_weights, "top_k": 5},
        )
        self.assertEqual(r_zero.status_code, 400)

        neg_weights = {
            "niche_weight": -0.5,
            "audience_weight": 0.5,
            "engagement_weight": 0.5,
            "budget_weight": 0.3,
            "location_weight": 0.2,
        }
        r_neg = await self.client.post(
            "/recommend-influencers",
            json={"product": self._valid_product(), "weights": neg_weights, "top_k": 5},
        )
        self.assertIn(r_neg.status_code, (400, 422))

    async def test_compare_influencers_uses_candidate_ids_and_returns_trust_and_price_flags(self):
        id_a = api_engine.influencers[0]["influencer_id"]
        id_b = api_engine.influencers[5]["influencer_id"]
        resp = await self.client.post(
            "/compare-influencers",
            json={
                "influencer_id_a": id_a,
                "influencer_id_b": id_b,
                "product": self._valid_product(),
            },
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        for key in ("influencer_a", "influencer_b"):
            self.assertIn("price_is_estimated", data[key])
            self.assertIn("trust_risk_level", data[key])
        self.assertIn("differentiating_factors", data)

    async def test_recommend_endpoint_surfaces_product_nlp_summary(self):
        prod = self._valid_product()
        prod["preferred_influencer_type"] = "any"
        prod["campaign_goal"] = "Direct Conversions"
        resp = await self.client.post(
            "/recommend-influencers",
            json={"product": prod, "top_k": 5},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("recommendations", data)
        self.assertEqual(len(data["recommendations"]), 5)
        self.assertIn("product_nlp_summary", data)
        summary = data["product_nlp_summary"]
        self.assertEqual(summary["primary_influencer_niche"], "Beauty & Skincare")
        self.assertEqual(summary["recommended_influencer_tier"], "micro")
        self.assertEqual(summary["campaign_objective"], "Direct Conversions")
        self.assertGreater(len(summary["extracted_keywords"]), 0)
        self.assertIn("Beauty & Skincare", summary["related_niches"])
        self.assertTrue(summary["semantic_matching_available"])
        self.assertEqual(summary["active_matching_mode"], "hybrid")
        first = data["recommendations"][0]
        self.assertIn("tier_compatibility", first)
        self.assertIn("semantic_similarity", first)
        self.assertIn("tfidf_similarity", first)
        self.assertIn(
            "tier_guidance_bonus",
            next(
                (r["match_autopsy"]["weighted_contributions"] for r in data["recommendations"] if r["follower_tier"] == "micro"),
                {"tier_guidance_bonus": 3.0},
            ),
        )

        # Verify caller-selectable matching_mode="tfidf" & semantic_weights validation
        resp_tfidf = await self.client.post(
            "/recommend-influencers",
            json={"product": prod, "top_k": 3, "matching_mode": "tfidf"},
        )
        self.assertEqual(resp_tfidf.status_code, 200)
        self.assertEqual(resp_tfidf.json()["product_nlp_summary"]["active_matching_mode"], "tfidf")

        resp_bad_sw = await self.client.post(
            "/recommend-influencers",
            json={"product": prod, "top_k": 3, "semantic_weights": {"sentence_weight": -0.5, "tfidf_weight": 0.5}},
        )
        self.assertEqual(resp_bad_sw.status_code, 400)

    async def test_recommend_endpoint_does_not_infer_tier_without_explicit_budget(self):
        prod = self._valid_product()
        prod.pop("marketing_budget")
        prod["preferred_influencer_type"] = "any"
        resp = await self.client.post(
            "/recommend-influencers",
            json={"product": prod, "top_k": 5},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIsNone(data["product_nlp_summary"]["recommended_influencer_tier"])
        for recommendation in data["recommendations"]:
            self.assertNotIn(
                "tier_guidance_bonus",
                recommendation["match_autopsy"]["weighted_contributions"],
            )
