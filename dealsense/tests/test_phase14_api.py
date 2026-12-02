import os
import sys
import unittest

import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ai_engine.api.routes import engine as api_engine
from src.app import app


class TestPhase14AudienceQualityAPI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()

    async def test_analyze_influencer_and_audience_quality_endpoints(self):
        inf_id = api_engine.influencers[1]["influencer_id"]
        resp_prof = await self.client.post("/analyze-influencer", json={"influencer_id": inf_id})
        self.assertEqual(resp_prof.status_code, 200)
        prof_data = resp_prof.json()
        self.assertIn("audience_quality_analysis", prof_data)
        self.assertIn("trust_radar", prof_data)
        self.assertIn("anomaly_analysis", prof_data)

        resp_aq = await self.client.post("/analyze-audience-quality", json={"influencer_id": inf_id})
        self.assertEqual(resp_aq.status_code, 200)
        aq = resp_aq.json()
        for key in (
            "audience_authenticity",
            "audience_engagement_quality",
            "audience_demographic_completeness",
            "audience_consistency",
            "overall_audience_quality",
        ):
            self.assertIn(key, aq["scores"])

        # Custom profile missing optional audience fields treated cleanly as unknown
        resp_custom = await self.client.post(
            "/analyze-audience-quality",
            json={
                "influencer_id": "custom_sparse",
                "followers": 15000,
                "engagement_rate": 3.2,
                "content_niche": "Beauty & Skincare",
            },
        )
        self.assertEqual(resp_custom.status_code, 200)
        self.assertGreater(resp_custom.json()["unknown_signals_count"], 0)

        # Invalid weight key -> 400; unknown id -> 404
        r_bad_w = await self.client.post(
            "/analyze-audience-quality",
            json={"influencer_id": inf_id, "weights": {"audience_authenticity": -0.5}},
        )
        self.assertEqual(r_bad_w.status_code, 400)

        r_404 = await self.client.post(
            "/analyze-audience-quality",
            json={"influencer_id": "nonexistent_creator_999"},
        )
        self.assertEqual(r_404.status_code, 404)

    async def test_health_includes_analyze_audience_quality(self):
        r = await self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertIn("POST /analyze-audience-quality", r.json()["supported_endpoints"])
