import os
import sys
import unittest

import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ai_engine.api.routes import engine as api_engine
from src.app import app


class TestPhase16PerformanceIntelligenceAPI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()

    async def test_analyze_performance_endpoint_roundtrip_determinism_and_errors(self):
        target_id = api_engine.influencers[0]["influencer_id"]
        payload = {
            "influencer_id": target_id,
            "product": {
                "product_name": "Hydrating Ceramide Barrier Serum",
                "product_category": "Beauty & Skincare",
                "product_description": "Gentle ceramide hydration serum for sensitive skin.",
            },
            "roi_assumptions": {"average_order_value": 1200.0},
            "campaign_cost": 15000.0,
        }
        resp1 = await self.client.post("/analyze-performance", json=payload)
        resp2 = await self.client.post("/analyze-performance", json=payload)
        self.assertEqual(resp1.status_code, 200)
        self.assertEqual(resp1.json(), resp2.json())

        data = resp1.json()
        self.assertEqual(data["influencer_id"], target_id)
        self.assertEqual(data["candidate_source"], "synthetic_dataset")
        self.assertEqual(len(data["metrics"]), 8)
        self.assertEqual(data["metrics"]["estimated_campaign_roi"]["status"], "scenario_estimated")

        bad_resp = await self.client.post(
            "/analyze-performance",
            json={"influencer_id": target_id, "weights": {"estimated_roi": 0.4}},
        )
        self.assertEqual(bad_resp.status_code, 400)

        missing_resp = await self.client.post(
            "/analyze-performance",
            json={"influencer_id": "INF_MISSING_99999"},
        )
        self.assertEqual(missing_resp.status_code, 404)

        # Backward compatibility check
        health = await self.client.get("/health")
        self.assertEqual(health.status_code, 200)


if __name__ == "__main__":
    unittest.main()
