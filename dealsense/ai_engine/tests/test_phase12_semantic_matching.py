import builtins
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from ai_engine.intelligence.product_analyzer import analyze_product_requirements
from ai_engine.intelligence.semantic_encoder import (
    DEFAULT_MODEL_NAME,
    SemanticMatcher,
    clear_model_cache,
    validate_semantic_weights,
)
from ai_engine.recommendation.matching_engine import SmartMatchingEngine


DATASET_PATH = (
    Path(__file__).resolve().parents[1]
    / "datasets"
    / "processed"
    / "unified_influencers.json"
)


class TestPhase12SemanticMatching(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with DATASET_PATH.open("r", encoding="utf-8") as fh:
            cls.influencers = json.load(fh)
        cls.engine = SmartMatchingEngine(dataset_path=str(DATASET_PATH))

    @staticmethod
    def _make_engine(records, **kwargs):
        engine = SmartMatchingEngine(dataset_path="__nonexistent__.json", **kwargs)
        engine.influencers = records
        engine._fit_nlp_vectorizer()
        return engine

    def test_repeated_product_query_reuses_cached_embedding(self):
        matcher = SemanticMatcher()
        matcher.available = True
        matcher.model = mock.Mock()
        matcher.model.encode.return_value = np.array([[3.0, 4.0]], dtype=np.float32)
        product = {
            "product_name": "Cached Query",
            "product_category": "Technology",
            "product_description": "A test product description.",
        }

        first = matcher.encode_product_query(product)
        second = matcher.encode_product_query(product)

        matcher.model.encode.assert_called_once()
        np.testing.assert_array_equal(first, second)
        np.testing.assert_allclose(first, np.array([0.6, 0.8], dtype=np.float32))

    def test_synonym_paraphrase_semantic_matching_beats_pure_tfidf(self):
        # Product and matching creator intentionally share zero exact non-stopword content tokens
        audio_creator = {
            "influencer_id": "sem_audio",
            "instagram_handle": "@sem_audio",
            "content_niche": "Lifestyle Clips",
            "bio": "Reviewing portable wireless earphones for metro commuting and calls.",
            "bio_keywords": ["earphones", "commuting", "portable"],
            "content_text": "Reviewing portable wireless earphones for metro commuting and clear calls.",
            "followers": 45000,
            "follower_tier": "micro",
            "average_likes": 1500,
            "average_comments": 65,
            "average_views": 12000,
            "engagement_rate": 3.48,
            "fake_followers_pct": 2.0,
            "estimated_collaboration_price": 25000.0,
            "price_is_estimated": False,
            "evidence_confidence_score": 88.0,
        }
        pet_creator = {
            **audio_creator,
            "influencer_id": "sem_pet",
            "instagram_handle": "@sem_pet",
            "bio": "Baking healthy dog treats and puppy obedience guides at home.",
            "bio_keywords": ["puppy", "dog", "baking"],
            "content_text": "Baking healthy dog treats and puppy obedience guides at home.",
        }
        eng = self._make_engine([audio_creator, pet_creator])
        product = {
            "product_name": "SonicCommute Pro",
            "product_category": "Travel Hardware",
            "product_description": (
                "Compact noise-isolating Bluetooth headset designed for busy train travelers."
            ),
            "cleaned_search_text": "compact noise isolating bluetooth headset busy train travelers",
            "marketing_budget": 30000.0,
        }

        if eng.semantic_matcher.available:
            sem_recs = {r["influencer_id"]: r for r in eng.recommend(product, top_k=2, matching_mode="sentence")}
            self.assertGreater(
                sem_recs["sem_audio"]["semantic_similarity"],
                sem_recs["sem_pet"]["semantic_similarity"],
            )
            self.assertGreater(sem_recs["sem_audio"]["niche_score"], sem_recs["sem_pet"]["niche_score"])

        # Exact keyword matching mode remains accurate
        kw_product = {
            **product,
            "product_description": "Portable earphones for commuting",
            "cleaned_search_text": "portable earphones commuting",
        }
        tfidf_recs = {r["influencer_id"]: r for r in eng.recommend(kw_product, top_k=2, matching_mode="tfidf")}
        self.assertGreater(tfidf_recs["sem_audio"]["tfidf_similarity"], tfidf_recs["sem_pet"]["tfidf_similarity"])
        self.assertIsNone(tfidf_recs["sem_audio"]["semantic_similarity"])
        self.assertEqual(tfidf_recs["sem_audio"]["matching_mode"], "tfidf")

    def test_hybrid_score_calculation_and_weight_validation(self):
        # Validate configurable semantic weights
        norm_w = validate_semantic_weights({"sentence_weight": 0.6, "tfidf_weight": 0.4})
        self.assertAlmostEqual(norm_w["sentence_weight"], 0.6)
        self.assertAlmostEqual(norm_w["tfidf_weight"], 0.4)

        for bad in [
            {"sentence_weight": -0.1, "tfidf_weight": 1.0},
            {"unknown": 0.5},
            {"sentence_weight": True, "tfidf_weight": 0.5},
            {"sentence_weight": 0.0, "tfidf_weight": 0.0},
            {"sentence_weight": float("nan"), "tfidf_weight": 1.0},
        ]:
            with self.assertRaises(ValueError):
                validate_semantic_weights(bad)

        with self.assertRaises(ValueError):
            SmartMatchingEngine(dataset_path="__nonexistent__.json", matching_mode="invalid_mode")

        prod = {
            "product_name": "Sunscreen Gel",
            "product_category": "Beauty & Skincare",
            "product_description": "Lightweight non-greasy broad spectrum SPF 50 daily facial gel.",
            "marketing_budget": 35000.0,
        }
        hybrid = self.engine.recommend(prod, top_k=3, matching_mode="hybrid")
        self.assertEqual(len(hybrid), 3)
        for rec in hybrid:
            if self.engine.semantic_matcher.available:
                self.assertEqual(rec["matching_mode"], "hybrid")
                self.assertIsNotNone(rec["semantic_similarity"])
                expected_base = (0.60 * rec["semantic_similarity"] + 0.40 * rec["tfidf_similarity"]) * 80.0
                # Hybrid score must remain bounded and never add duplicate niche bonuses > exact family bonus (35)
                self.assertLessEqual(rec["niche_score"], min(100.0, expected_base + 35.5))

    def test_product_nlp_fields_and_tier_compatibility(self):
        raw_prod = {
            "product_name": "Whey Isolate Fuel",
            "product_category": "Fitness & Health",
            "product_description": "Fast digesting chocolate protein powder for strength athletes and runners.",
            "brand_name": "PeakForm",
            "target_customer_age": "18-34",
            "target_customer_gender": "all",
            "target_customer_interests": ["fitness", "protein"],
            "target_location": "India",
            "marketing_budget": 12000.0,
            "campaign_goal": "Sales & Conversions",
        }
        nlp = analyze_product_requirements(raw_prod)
        self.assertEqual(nlp["recommended_influencer_tier"], "nano")
        enriched = {
            **raw_prod,
            "cleaned_search_text": nlp["cleaned_search_text"],
            "primary_influencer_niche": nlp["primary_influencer_niche"],
            "related_niches": nlp["related_niches"],
            "extracted_keywords": nlp["extracted_keywords"],
            "recommended_influencer_tier": nlp["recommended_influencer_tier"],
            "campaign_objective": nlp["campaign_objective"],
        }

        nano_inf = {
            "influencer_id": "tier_nano",
            "instagram_handle": "@tier_nano",
            "content_niche": "Fitness & Health",
            "bio": "Daily home workouts and strength nutrition coaching.",
            "bio_keywords": ["protein", "strength", "workouts"],
            "content_text": "Fitness Health strength protein workouts runners",
            "followers": 6000,
            "follower_tier": "nano",
            "average_likes": 290,
            "average_comments": 16,
            "average_views": 1800,
            "engagement_rate": 5.08,
            "fake_followers_pct": 2.0,
            "estimated_collaboration_price": 4000.0,
            "price_is_estimated": False,
            "audience_age": {"18-24": 50.0, "25-34": 40.0},
            "audience_gender_distribution": {"male": 60.0, "female": 40.0},
            "audience_location": "India",
            "audience_interests": ["fitness", "protein"],
            "evidence_confidence_score": 90.0,
        }
        mega_inf = dict(nano_inf, influencer_id="tier_mega", instagram_handle="@tier_mega", follower_tier="mega", followers=1500000)
        unknown_inf = dict(nano_inf, influencer_id="tier_unk", instagram_handle="@tier_unk", follower_tier="enterprise_custom")
        missing_tier_inf = dict(nano_inf, influencer_id="tier_none", instagram_handle="@tier_none")
        missing_tier_inf.pop("follower_tier")

        eng = self._make_engine([nano_inf, mega_inf, unknown_inf, missing_tier_inf])
        open_recs = {r["influencer_id"]: r for r in eng.recommend(enriched, top_k=4, preferred_tier="any")}

        # Compatible tier gets preference (+3.0) while all other/unknown tiers remain included safely
        self.assertEqual(len(open_recs), 4)
        self.assertEqual(open_recs["tier_nano"]["tier_compatibility"]["status"], "exact_tier_match")
        self.assertEqual(open_recs["tier_nano"]["tier_compatibility"]["bonus"], 3.0)
        self.assertEqual(open_recs["tier_mega"]["tier_compatibility"]["status"], "different_tier_retained")
        self.assertEqual(open_recs["tier_unk"]["tier_compatibility"]["status"], "unknown_creator_tier")
        self.assertEqual(open_recs["tier_none"]["tier_compatibility"]["status"], "unknown_creator_tier")
        self.assertIn("tier_compatibility_note", open_recs["tier_nano"]["match_autopsy"])
        self.assertEqual(open_recs["tier_nano"]["match_autopsy"]["campaign_goal"], "Sales & Conversions")

        # Explicit seller tier restriction must filter strictly
        restricted = eng.recommend(enriched, top_k=4, preferred_tier="mega")
        self.assertEqual([r["influencer_id"] for r in restricted], ["tier_mega"])
        self.assertEqual(restricted[0]["tier_compatibility"]["status"], "seller_restricted_match")

    def test_missing_influencer_descriptions_and_missing_model_fallback(self):
        missing_desc_inf = {
            "influencer_id": "no_desc",
            "instagram_handle": "@no_desc",
            "content_niche": "",
            "bio": "",
            "content_topics": [],
            "bio_keywords": [],
            "content_text": "",
            "audience_interests": [],
            "followers": 25000,
            "follower_tier": "micro",
            "average_likes": 750,
            "average_comments": 35,
            "engagement_rate": 3.14,
            "fake_followers_pct": 3.0,
            "estimated_collaboration_price": 8000.0,
            "price_is_estimated": False,
        }
        eng = self._make_engine([missing_desc_inf])
        prod = {
            "product_name": "Bluetooth Tracker",
            "product_category": "Technology & Gadgets",
            "product_description": "Compact key finder with long battery life.",
            "marketing_budget": 20000.0,
        }
        res = eng.recommend(prod, top_k=1)[0]
        if eng.semantic_matcher.available:
            self.assertEqual(res["semantic_similarity"], 0.0)
        self.assertGreaterEqual(res["match_score"], 15.0)

        # Missing local model dir must never hit network; falls back safely to TF-IDF
        offline_missing = self._make_engine(
            [missing_desc_inf],
            semantic_model_path="d:/dealsense/ai_engine/artifacts/models/__missing_model_dir__",
        )
        self.assertFalse(offline_missing.semantic_matcher.available)
        fallback_recs = offline_missing.recommend(prod, top_k=1, matching_mode="hybrid")
        self.assertEqual(fallback_recs[0]["matching_mode"], "tfidf_fallback")
        self.assertIsNone(fallback_recs[0]["semantic_similarity"])

        # Unavailable sentence_transformers package fallback
        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "sentence_transformers":
                raise ImportError("Simulated missing package")
            return real_import(name, *args, **kwargs)

        clear_model_cache()
        try:
            with mock.patch("builtins.__import__", side_effect=fake_import):
                no_pkg = SemanticMatcher(model_name_or_path=DEFAULT_MODEL_NAME, embedding_cache_path=None)
                ok = no_pkg.fit_corpus([missing_desc_inf])
                self.assertFalse(ok)
                self.assertIn("unavailable_missing_package", no_pkg.status)
        finally:
            clear_model_cache()

    def test_embedding_cache_load_and_invalidation_plus_deterministic_ranking(self):
        self.assertTrue(self.engine.semantic_matcher.available)
        self.assertTrue(self.engine.semantic_matcher.loaded_from_disk_cache)
        self.assertEqual(self.engine.semantic_matcher.embeddings.shape[0], 1200)

        # Cache hit & invalidation on temporary 100+ subset
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = os.path.join(tmpdir, "test_cache.npz")
            subset = [dict(r) for r in self.influencers[:105]]
            m1 = SemanticMatcher(embedding_cache_path=cache_file)
            ok1 = m1.fit_corpus(subset, persist_cache=True)
            self.assertTrue(ok1)
            self.assertFalse(m1.loaded_from_disk_cache)
            self.assertTrue(os.path.exists(cache_file))

            m2 = SemanticMatcher(embedding_cache_path=cache_file)
            ok2 = m2.fit_corpus(subset, persist_cache=True)
            self.assertTrue(ok2)
            self.assertTrue(m2.loaded_from_disk_cache)

            # Mutate one creator text -> fingerprint must invalidate cache and recompute
            subset[0]["bio"] = subset[0].get("bio", "") + " altered text for cache check"
            m3 = SemanticMatcher(embedding_cache_path=cache_file)
            ok3 = m3.fit_corpus(subset, persist_cache=True)
            self.assertTrue(ok3)
            self.assertFalse(m3.loaded_from_disk_cache)

        # Deterministic ranking across repeated runs
        prod = {
            "product_name": "Hydrating Vitamin C Serum",
            "product_category": "Beauty & Skincare",
            "product_description": "Concentrated antioxidant glow serum for uneven skin tone.",
            "marketing_budget": 40000.0,
        }
        r1 = self.engine.recommend(prod, top_k=10)
        r2 = self.engine.recommend(prod, top_k=10)
        self.assertEqual(
            [(x["influencer_id"], x["match_score"], x["semantic_similarity"]) for x in r1],
            [(x["influencer_id"], x["match_score"], x["semantic_similarity"]) for x in r2],
        )
