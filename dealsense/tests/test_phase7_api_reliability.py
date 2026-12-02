import os
import sys
import unittest

import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.app import app


class TestPhase7APIReliability(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()

    def _valid_product(self):
        return {
            "product_name": "Organic Vitamin C Serum",
            "product_category": "Beauty & Skincare",
            "product_description": "Brightening daily facial serum with hyaluronic acid.",
            "brand_name": "Plum",
            "target_customer_age": "18-34",
            "target_customer_gender": "female",
            "target_customer_interests": ["skincare", "clean beauty"],
            "target_location": "India",
            "marketing_budget": 40000.0,
            "preferred_influencer_type": "micro",
        }

    async def test_health_does_not_claim_proxy_r2(self):
        resp = await self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertNotIn("0.9425", data["active_models"]["score_predictor"])

    async def test_recommend_rejects_invalid_business_inputs_with_400(self):
        # Whitespace product name
        p1 = {**self._valid_product(), "product_name": "   "}
        r1 = await self.client.post("/recommend-influencers", json={"product": p1, "top_k": 5})
        self.assertEqual(r1.status_code, 400)

        # Negative marketing_budget
        p2 = {**self._valid_product(), "marketing_budget": -100.0}
        r2 = await self.client.post("/recommend-influencers", json={"product": p2, "top_k": 5})
        self.assertEqual(r2.status_code, 400)

        # Invalid influencer tier
        p3 = {**self._valid_product(), "preferred_influencer_type": "invalid_tier"}
        r3 = await self.client.post(
            "/recommend-influencers",
            json={"product": p3, "top_k": 5, "preferred_influencer_type": "invalid_tier"},
        )
        self.assertEqual(r3.status_code, 400)

    async def test_recommend_includes_trust_radar_and_audience_info(self):
        r = await self.client.post(
            "/recommend-influencers",
            json={"product": self._valid_product(), "top_k": 3},
        )
        self.assertEqual(r.status_code, 200)
        recs = r.json()["recommendations"]
        self.assertEqual(len(recs), 3)
        self.assertIn("trust_radar", recs[0])
        self.assertIn("audience_information", recs[0])
        self.assertIn("match_autopsy", recs[0])
        self.assertIn("price_is_estimated", recs[0])

    async def test_analyze_influencer_returns_404_for_unknown_id_and_trust_radar_for_valid(self):
        r_missing = await self.client.post("/analyze-influencer", json={"influencer_id": "nonexistent_id"})
        self.assertEqual(r_missing.status_code, 404)

        r_valid = await self.client.post("/analyze-influencer", json={"influencer_id": "inf_1001"})
        self.assertEqual(r_valid.status_code, 200)
        body = r_valid.json()
        self.assertIn("trust_radar", body)
        self.assertIn("price_is_estimated", body)


if __name__ == "__main__":
    unittest.main()
