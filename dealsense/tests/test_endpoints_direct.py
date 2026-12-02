import os
import sys
import unittest

import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.app import app


class TestEndpoints(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        transport = httpx.ASGITransport(app=app)
        self.client = httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver"
        )

    async def asyncTearDown(self):
        await self.client.aclose()

    async def test_health(self):
        response = await self.client.get("/health")
        self.assertEqual(response.status_code, 200)

        data = response.json()
        self.assertEqual(data["status"], "healthy")
        self.assertEqual(data["version"], "2.0.0")
        self.assertGreater(data["loaded_influencers"], 0)
        self.assertIn("active_models", data)
        self.assertIn("nlp_vectorizer", data["active_models"])
        self.assertIn("supported_endpoints", data)
        self.assertIn("GET /health", data["supported_endpoints"])

    async def test_recommend(self):
        product = {
            "product_name": "Noise Pulse 2 Smartwatch",
            "product_category": "Technology & Gadgets",
            "product_description": (
                "Fitness tracking smartwatch with Bluetooth calling and "
                "10-day battery life."
            ),
            "brand_name": "Noise",
            "target_customer_age": "18-34",
            "target_customer_gender": "all",
            "target_customer_interests": ["smartwatch", "gadgets", "tech review"],
            "target_location": "India",
            "marketing_budget": 50000.0,
            "preferred_influencer_type": "micro"
        }
        response = await self.client.post(
            "/recommend-influencers",
            json={
                "product": product,
                "top_k": 10,
                "strict_budget": False,
                "preferred_influencer_type": "micro"
            }
        )
        self.assertEqual(response.status_code, 200)

        data = response.json()
        self.assertEqual(data["product"], "Noise Pulse 2 Smartwatch")
        self.assertEqual(data["recommendations_count"], 10)
        self.assertEqual(len(data["recommendations"]), 10)

        first = data["recommendations"][0]
        self.assertIsNotNone(first["instagram_handle"])
        self.assertIsNotNone(first["match_autopsy"])
        self.assertIn("match_score", first)
        self.assertGreaterEqual(
            first["match_score"],
            data["recommendations"][1]["match_score"]
        )

    async def test_analyze_product(self):
        product = {
            "product_name": "Minimalist 10% Vitamin C Serum",
            "product_category": "Beauty & Skincare",
            "product_description": "Brightening and anti-aging daily face serum.",
            "brand_name": "Minimalist",
            "target_customer_age": "18-34",
            "target_customer_gender": "female",
            "target_customer_interests": ["skincare", "serum", "clean beauty"],
            "target_location": "India",
            "marketing_budget": 20000.0,
            "preferred_influencer_type": "micro"
        }
        response = await self.client.post("/analyze-product", json=product)
        self.assertEqual(response.status_code, 200)

        data = response.json()
        self.assertEqual(data["product_name"], "Minimalist 10% Vitamin C Serum")
        self.assertIn("micro", data["recommended_influencer_tier"])
        self.assertTrue(data["extracted_keywords"])

    async def test_analyze_influencer(self):
        response = await self.client.post(
            "/analyze-influencer",
            json={"influencer_id": "inf_1001"}
        )
        self.assertEqual(response.status_code, 200)

        data = response.json()
        self.assertEqual(data["influencer_id"], "inf_1001")
        self.assertIn("engagement_status", data)
        self.assertIn("estimated_collaboration_price", data)
        self.assertIn("predicted_performance_score", data)


if __name__ == "__main__":
    unittest.main()
