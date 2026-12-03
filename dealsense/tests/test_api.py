import unittest
import os
import sys
import httpx

# Ensure d:\dealsense is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.app import app


class TestDealSenseAPI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        transport = httpx.ASGITransport(app=app)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()

    async def test_health_endpoint(self):
        response = await self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "healthy")
        self.assertGreater(data["loaded_influencers"], 0)
        self.assertIn("active_models", data)
        self.assertIn("nlp_vectorizer", data["active_models"])
        self.assertIn("supported_endpoints", data)
        self.assertIn("GET /health", data["supported_endpoints"])

    async def test_recommend_influencers_endpoint(self):
        payload = {
            "product": {
                "product_name": "Organic Vitamin C Radiance Serum",
                "product_category": "Beauty & Skincare",
                "product_description": "Clean, cruelty-free brightening vitamin C facial serum with hyaluronic acid and niacinamide for glowing skin.",
                "brand_name": "Plum Goodness",
                "target_customer_age": "18-34",
                "target_customer_gender": "female",
                "target_customer_interests": ["skincare routine", "clean beauty", "serums", "glow up"],
                "target_location": "India",
                "marketing_budget": 45000.0,
                "preferred_influencer_type": "micro"
            },
            "top_k": 10,
            "strict_budget": False
        }
        response = await self.client.post("/recommend-influencers", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["product"], "Organic Vitamin C Radiance Serum")
        self.assertEqual(data["recommendations_count"], 10)
        
        # Verify the fields returned by the current recommendation route
        first = data["recommendations"][0]
        self.assertIn("influencer_id", first)
        self.assertIn("instagram_handle", first)
        self.assertIn("profile_link", first)
        self.assertIn("followers", first)
        self.assertIn("engagement_rate", first)
        self.assertIn("content_niche", first)
        self.assertIn("match_score", first)
        self.assertIn("estimated_collaboration_cost", first)
        self.assertIn("reason", first)
        self.assertIn("strengths", first)
        self.assertIn("possible_limitations", first)
        self.assertIn("match_autopsy", first)

        # Autopsy verification
        autopsy = first["match_autopsy"]
        self.assertIn("weighted_contributions", autopsy)
        self.assertIn("counterfactual_insight", autopsy)

    async def test_analyze_product_endpoint(self):
        payload = {
            "product_name": "ROG Strix Mechanical Gaming Keyboard",
            "product_category": "Gaming & Esports",
            "product_description": "RGB mechanical keyboard with hot-swappable optical switches and ultra-low latency.",
            "brand_name": "Asus ROG",
            "target_customer_age": "18-24",
            "target_customer_gender": "all",
            "target_customer_interests": ["pc build", "valorant", "rgb setup"],
            "target_location": "Bengaluru, India",
            "marketing_budget": 85000.0,
            "preferred_influencer_type": "macro"
        }
        response = await self.client.post("/analyze-product", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["product_name"], "ROG Strix Mechanical Gaming Keyboard")
        self.assertTrue(len(data["extracted_keywords"]) > 0)
        self.assertIn("macro", data["recommended_influencer_tier"])

    async def test_analyze_influencer_endpoint(self):
        payload = {
            "influencer_id": "inf_1001"
        }
        response = await self.client.post("/analyze-influencer", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["influencer_id"], "inf_1001")
        self.assertIn("engagement_status", data)
        self.assertIn("estimated_collaboration_price", data)
        self.assertIn("predicted_performance_score", data)


if __name__ == "__main__":
    unittest.main()
