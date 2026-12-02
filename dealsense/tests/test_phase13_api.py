import os
import sys
import unittest

import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.app import app


class TestPhase13OptimizeCampaignAPI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()

    async def test_optimize_campaign_nested_and_flat_payloads(self):
        payload = {
            "product": {
                "product_name": "Hydrating Niacinamide Serum",
                "product_category": "Beauty & Skincare",
                "product_description": "Gentle daily skincare serum for barrier repair and clear skin.",
                "brand_name": "PureGlow",
                "target_customer_age": "18-30",
                "target_customer_gender": "female",
                "target_customer_interests": ["skincare", "beauty"],
                "target_location": "India",
                "marketing_budget": 50000.0,
            },
            "campaign_objective": "maximum_engagement",
            "preferred_influencer_count": 5,
        }
        resp = await self.client.post("/optimize-campaign", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "optimized")
        self.assertEqual(data["selected_count"], 5)
        self.assertLessEqual(data["total_allocated_budget"], 50000.0)
        self.assertIn("influencer_allocations", data)
        self.assertIn("alternative_combinations", data)
        self.assertIn("trust_warnings", data)
        self.assertIn("plan_explanation", data)
        self.assertIn("product_nlp_summary", data)
        self.assertEqual(
            data["estimated_campaign_metrics"]["actual_roi_and_conversions"],
            "CANNOT_ACCURATELY_PREDICT",
        )

        # Flat format matching prompt example with preferred_tiers
        flat_payload = {
            "product_name": "Skincare Cleanser",
            "product_category": "Beauty & Skincare",
            "product_description": "Soothing foaming cleanser for sensitive acne-prone skin.",
            "marketing_budget": 30000.0,
            "campaign_objective": "maximum_reach",
            "target_audience": {"age_range": "18-30", "gender": "female", "location": "India"},
            "preferred_influencer_count": 4,
            "preferred_tiers": ["nano", "micro"],
        }
        resp_flat = await self.client.post("/optimize-campaign", json=flat_payload)
        self.assertEqual(resp_flat.status_code, 200)
        flat_data = resp_flat.json()
        self.assertEqual(flat_data["selected_count"], 4)
        self.assertLessEqual(flat_data["total_allocated_budget"], 30000.0)
        for alloc in flat_data["influencer_allocations"]:
            self.assertIn(alloc["follower_tier"], {"nano", "micro"})

    async def test_optimize_campaign_validation_errors_return_400_or_422(self):
        # Negative budget -> 400
        r1 = await self.client.post(
            "/optimize-campaign",
            json={
                "product_category": "Beauty & Skincare",
                "product_description": "Facial serum",
                "marketing_budget": -1000.0,
                "preferred_influencer_count": 5,
            },
        )
        self.assertEqual(r1.status_code, 400)

        # Invalid objective -> 400
        r2 = await self.client.post(
            "/optimize-campaign",
            json={
                "product_category": "Beauty & Skincare",
                "product_description": "Facial serum",
                "marketing_budget": 50000.0,
                "campaign_objective": "guaranteed_10x_sales",
            },
        )
        self.assertEqual(r2.status_code, 400)

        # Missing product info -> 400
        r3 = await self.client.post(
            "/optimize-campaign",
            json={"marketing_budget": 50000.0},
        )
        self.assertEqual(r3.status_code, 400)

        # Invalid preferred_influencer_count -> 422
        r4 = await self.client.post(
            "/optimize-campaign",
            json={
                "product_category": "Beauty & Skincare",
                "product_description": "Facial serum",
                "marketing_budget": 50000.0,
                "preferred_influencer_count": 0,
            },
        )
        self.assertEqual(r4.status_code, 422)

    async def test_health_lists_optimize_campaign_and_existing_contract_intact(self):
        r = await self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertIn("POST /optimize-campaign", r.json()["supported_endpoints"])
