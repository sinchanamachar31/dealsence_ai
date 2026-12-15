"""Tests for unified combined creator pool, schema normalization, deduplication, and pagination."""

import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEALSENSE_ROOT = PROJECT_ROOT / "dealsense"
if str(DEALSENSE_ROOT) not in sys.path:
    sys.path.insert(0, str(DEALSENSE_ROOT))

from ai_engine.integration import (
    adapt_instagram_creator,
    adapt_synthetic_influencer,
    build_combined_creator_pool,
)
from backend.main import app


class TestCombinedCreatorPoolIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()

    def test_adapter_normalizes_both_sources_without_mutating_originals(self) -> None:
        raw_ig = SimpleNamespace(
            id=501,
            is_active=True,
            handle="sim.creator501",
            display_name="Sim Creator",
            niche="Clean Skincare & Beauty",
            platform="instagram",
            bio="Ceramide hydration guide.",
            follower_count=25000,
            engagement_rate=0.045,
            is_demo_creator=False,
            audience_age={"18-24": 50, "25-34": 50},
            audience_gender_distribution={"female": 80, "male": 20},
            audience_location={"India": 90},
            previous_brand_collaborations=["Minimalist"],
            contents=[],
        )
        raw_syn = {
            "influencer_id": "inf_9001",
            "instagram_handle": "@syn.creator9001",
            "name": "Syn Creator",
            "platform": "Instagram",
            "content_niche": "Beauty & Skincare",
            "bio": "Skincare reviews.",
            "followers": 30000,
            "follower_tier": "micro",
            "engagement_rate": 3.9,
            "average_likes": 1100,
            "average_comments": 70,
            "average_views": None,
            "audience_age": None,
            "audience_gender_distribution": None,
            "audience_location": None,
            "previous_brand_collaborations": [],
            "estimated_collaboration_price": 18000,
            "price_is_estimated": False,
            "verified": False,
            "fake_followers_pct": 4.2,
            "data_source_type": "SYNTHETIC",
            "missing_fields": ["average_views", "audience_age", "audience_gender_distribution", "audience_location"],
        }
        raw_syn_snapshot = copy.deepcopy(raw_syn)

        ig_norm = adapt_instagram_creator(raw_ig)
        syn_norm = adapt_synthetic_influencer(raw_syn)

        # Original synthetic dict was not mutated
        self.assertEqual(raw_syn, raw_syn_snapshot)

        # Common canonical keys exist on both
        required_common = {
            "influencer_id",
            "candidate_source",
            "data_source_type",
            "data_source",
            "is_synthetic",
            "instagram_handle",
            "name",
            "content_niche",
            "canonical_niche",
            "followers",
            "follower_tier",
            "engagement_rate",
            "average_views",
            "audience_age",
            "audience_gender_distribution",
            "audience_location",
            "missing_fields",
            "missing_core_fields",
            "missing_optional_telemetry",
        }
        self.assertTrue(required_common.issubset(ig_norm.keys()))
        self.assertTrue(required_common.issubset(syn_norm.keys()))

        self.assertEqual(ig_norm["candidate_source"], "instagram_backend")
        self.assertFalse(ig_norm["is_synthetic"])
        self.assertEqual(syn_norm["candidate_source"], "synthetic_dataset")
        self.assertEqual(syn_norm["data_source_type"], "SYNTHETIC")
        self.assertEqual(syn_norm["data_source"], "synthetic")
        self.assertTrue(syn_norm["is_synthetic"])

        # Missing values stay None (never invented)
        self.assertIsNone(syn_norm["average_views"])
        self.assertIsNone(syn_norm["audience_age"])
        self.assertIsNone(syn_norm["audience_gender_distribution"])
        self.assertIsNone(syn_norm["audience_location"])

    def test_duplicate_identity_handling_preserves_unrelated_records(self) -> None:
        ig_list = [
            {
                "id": 1,
                "is_active": True,
                "handle": "@shared.handle",
                "display_name": "Shared Name",
                "niche": "Clean Skincare & Beauty",
                "follower_count": 20000,
                "engagement_rate": 0.04,
                "is_demo_creator": True,
            },
            {
                "id": 2,
                "is_active": True,
                "handle": "@ig.unique",
                "display_name": "Riya Sharma",
                "niche": "Clean Skincare & Beauty",
                "follower_count": 20000,
                "engagement_rate": 0.04,
                "is_demo_creator": False,
            },
        ]
        syn_list = [
            {
                "influencer_id": "inf_dup_handle",
                "instagram_handle": "@SHARED.HANDLE",
                "name": "Duplicate Synthetic",
                "content_niche": "Beauty & Skincare",
                "followers": 20000,
                "engagement_rate": 4.0,
            },
            {
                # Same display name, niche, and follower count as IG #2, but distinct handle & ID -> MUST KEEP!
                "influencer_id": "inf_unrelated_same_name",
                "instagram_handle": "@riya.synthetic.unique",
                "name": "Riya Sharma",
                "content_niche": "Beauty & Skincare",
                "followers": 20000,
                "engagement_rate": 4.0,
            },
        ]

        bundle = build_combined_creator_pool(ig_list, syn_list)
        self.assertEqual(bundle["total_before_dedup"], 4)
        self.assertEqual(bundle["combined_count"], 3)
        self.assertEqual(bundle["duplicate_count"], 1)
        self.assertEqual(bundle["cross_source_duplicate_count"], 1)
        self.assertEqual(bundle["source_counts"]["simulated_instagram"], 2)
        self.assertEqual(bundle["source_counts"]["synthetic"], 1)

        handles = {c["instagram_handle"].lower() for c in bundle["creators"]}
        self.assertEqual(handles, {"@shared.handle", "@ig.unique", "@riya.synthetic.unique"})

        shared = next(c for c in bundle["creators"] if c["instagram_handle"].lower() == "@shared.handle")
        self.assertEqual(shared["candidate_source"], "instagram_backend")

    async def test_live_api_combined_default_pool_filters_pagination_and_trust_radar(self) -> None:
        # 1. Verify unified creator pool endpoint defaults to combined
        pool_resp = await self.client.get("/api/instagram/creator-pool?page=1&page_size=25")
        self.assertEqual(pool_resp.status_code, 200)
        pool = pool_resp.json()
        self.assertEqual(pool["candidate_source"], "combined")
        self.assertEqual(pool["count"], 25)
        self.assertGreaterEqual(pool["total_before_dedup"], 1300)
        self.assertEqual(pool["source_counts"]["synthetic"], 1200)
        self.assertGreaterEqual(pool["source_counts"]["simulated_instagram"], 100)
        self.assertEqual(
            pool["combined_count"],
            pool["total_before_dedup"] - pool["duplicate_count"],
        )

        # 2. Verify POST /api/instagram/recommend defaults to combined and returns all eligible paginated
        rec_p1 = await self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "GlowVeda Vitamin C Serum",
                    "product_category": "Clean Skincare & Beauty",
                    "product_description": "Vitamin C serum for sensitive skin.",
                    "marketing_budget": 50000,
                },
                "page": 1,
                "page_size": 20,
                "matching_mode": "tfidf",
            },
        )
        self.assertEqual(rec_p1.status_code, 200)
        d1 = rec_p1.json()
        self.assertEqual(d1["candidate_source"], "combined")
        self.assertEqual(d1["page"], 1)
        self.assertEqual(d1["page_size"], 20)
        self.assertEqual(d1["recommendations_count"], 20)
        self.assertEqual(d1["total_eligible"], d1["total_candidates_evaluated"])
        self.assertGreaterEqual(d1["total_candidates_evaluated"], 1300)
        self.assertGreater(d1["total_pages"], 60)

        # Page 2 returns next ranked items seamlessly
        rec_p2 = await self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "GlowVeda Vitamin C Serum",
                    "product_category": "Clean Skincare & Beauty",
                    "product_description": "Vitamin C serum for sensitive skin.",
                    "marketing_budget": 50000,
                },
                "page": 2,
                "page_size": 20,
                "matching_mode": "tfidf",
            },
        )
        self.assertEqual(rec_p2.status_code, 200)
        d2 = rec_p2.json()
        self.assertEqual(d2["recommendations"][0]["rank"], 21)
        ids_p1 = {r["influencer_id"] for r in d1["recommendations"]}
        ids_p2 = {r["influencer_id"] for r in d2["recommendations"]}
        self.assertEqual(ids_p1 & ids_p2, set())

        # 3. Source filtering: instagram_backend vs synthetic_dataset
        ig_only = await self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "GlowVeda Vitamin C Serum",
                    "product_category": "Clean Skincare & Beauty",
                    "product_description": "Vitamin C serum for sensitive skin.",
                },
                "candidate_source": "instagram_backend",
                "page": 1,
                "page_size": 20,
                "matching_mode": "tfidf",
            },
        )
        self.assertEqual(ig_only.status_code, 200)
        ig_data = ig_only.json()
        self.assertEqual(ig_data["candidate_source"], "instagram_backend")
        self.assertTrue(all(r["candidate_source"] == "instagram_backend" for r in ig_data["recommendations"]))
        self.assertTrue(all(r["is_synthetic"] is False for r in ig_data["recommendations"]))

        syn_only = await self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "GlowVeda Vitamin C Serum",
                    "product_category": "Clean Skincare & Beauty",
                    "product_description": "Vitamin C serum for sensitive skin.",
                },
                "candidate_source": "synthetic_dataset",
                "page": 1,
                "page_size": 20,
                "matching_mode": "tfidf",
            },
        )
        self.assertEqual(syn_only.status_code, 200)
        syn_data = syn_only.json()
        self.assertEqual(syn_data["candidate_source"], "synthetic_dataset")
        self.assertEqual(syn_data["total_eligible"], 1200)
        self.assertTrue(all(r["candidate_source"] == "synthetic_dataset" for r in syn_data["recommendations"]))
        self.assertTrue(all(r["is_synthetic"] is True for r in syn_data["recommendations"]))

        # 4. Niche + search filtering
        filtered = await self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "GlowVeda Vitamin C Serum",
                    "product_category": "Clean Skincare & Beauty",
                    "product_description": "Vitamin C serum for sensitive skin.",
                },
                "niche": "Beauty & Skincare",
                "search": "kiara.in.daylight",
                "page": 1,
                "page_size": 20,
                "matching_mode": "tfidf",
            },
        )
        self.assertEqual(filtered.status_code, 200)
        f_data = filtered.json()
        self.assertEqual(f_data["total_eligible"], 1)
        self.assertEqual(f_data["recommendations"][0]["instagram_handle"], "@kiara.in.daylight")

        # 5. Trust Radar & Performance Intelligence work on both IG and Synthetic creators
        syn_id = syn_data["recommendations"][0]["influencer_id"]
        tr_syn = await self.client.post(f"/api/instagram/creators/{syn_id}/analyze")
        self.assertEqual(tr_syn.status_code, 200)
        self.assertEqual(tr_syn.json()["creator"]["candidate_source"], "synthetic_dataset")
        self.assertIn("trust_radar", tr_syn.json()["profile_analysis"])
        self.assertIsNone(tr_syn.json()["predicted_performance_score"])
        self.assertEqual(tr_syn.json()["performance_model_status"], "disabled_legacy_joblib_predictor")

        pi_comb = await self.client.post(
            "/api/instagram/performance-intelligence",
            json={"top_n": 10},
        )
        self.assertEqual(pi_comb.status_code, 200)
        self.assertEqual(pi_comb.json()["candidate_source"], "combined")
        self.assertGreaterEqual(pi_comb.json()["total_candidates_evaluated"], 1300)

        # 6. Original datasets on disk untouched
        unified_path = DEALSENSE_ROOT / "ai_engine" / "datasets" / "processed" / "unified_influencers.json"
        with open(unified_path, "r", encoding="utf-8") as f:
            raw_unified = json.load(f)
        self.assertEqual(len(raw_unified), 1200)
        self.assertNotIn("candidate_source", raw_unified[0])


if __name__ == "__main__":
    unittest.main()
