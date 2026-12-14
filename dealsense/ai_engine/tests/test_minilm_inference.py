"""Offline integration tests. A missing local MiniLM model must fail this suite."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ai_engine.intelligence.semantic_encoder import SemanticMatcher, build_influencer_semantic_text
from ai_engine.recommendation.matching_engine import SmartMatchingEngine


PRODUCT = {
    "product_name": "Vitamin C serum",
    "product_category": "Beauty & Skincare",
    "product_description": "A hydrating facial serum for dry skin.",
    "marketing_budget": 40000,
}


class TestMiniLMInference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A cache miss must fail the test without replacing the shipped archive.
        with patch("numpy.savez_compressed") as save:
            cls.engine = SmartMatchingEngine()
            save.assert_not_called()
        cls.matcher = cls.engine.semantic_matcher

    def test_local_cache_and_fresh_creator_vectors(self):
        matcher = self.matcher
        self.assertEqual(matcher.status, "loaded_local_dir")
        self.assertTrue(matcher.loaded_from_disk_cache)
        self.assertEqual(matcher.embeddings.shape, (1200, 384))
        self.assertTrue(matcher.valid_mask.all())
        np.testing.assert_allclose(np.linalg.norm(matcher.embeddings, axis=1), 1, atol=1e-5)
        indices = [0, 599, 1199]
        texts = [build_influencer_semantic_text(self.engine.influencers[i]) for i in indices]
        fresh = matcher.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        cosine = (fresh * matcher.embeddings[indices]).sum(axis=1)
        self.assertTrue((cosine > 0.999).all(), cosine)

    def test_real_query_and_hybrid_ranking(self):
        query = self.matcher.encode_product_query(PRODUCT)
        self.assertIsNotNone(query)
        self.assertEqual(query.shape, (384,))
        self.assertTrue(np.isfinite(query).all())
        self.assertAlmostEqual(float(np.linalg.norm(query)), 1, places=5)
        scores, used = self.matcher.compute_similarities(PRODUCT)
        self.assertTrue(used)
        self.assertEqual(scores.shape, (1200,))
        self.assertGreater(float(scores.max()), float(np.median(scores)))
        np.testing.assert_allclose(scores, np.clip(self.matcher.embeddings @ query, 0, 1))
        for mode in ("sentence", "hybrid"):
            result = self.engine.recommend(PRODUCT, top_k=1, matching_mode=mode)[0]
            self.assertEqual(result["matching_mode"], mode)
            self.assertIsNotNone(result["semantic_similarity"])

    def test_failed_query_falls_back_and_recovers(self):
        product = dict(PRODUCT, product_name="Recovery test serum")
        lexical = self.engine.recommend(product, top_k=1, matching_mode="tfidf")[0]
        self.assertEqual(lexical["matching_mode"], "tfidf")
        with patch.object(self.matcher.model, "encode", side_effect=RuntimeError("inference failed")):
            result = self.engine.recommend(product, top_k=1, matching_mode="hybrid")[0]
            self.assertEqual(result["matching_mode"], "tfidf_fallback")
            self.assertIsNone(result["semantic_similarity"])
            self.assertEqual(result["match_score"], lexical["match_score"])
        self.assertIsNotNone(self.matcher.encode_product_query(product))

    def test_corrupt_cache_is_rejected(self):
        records = self.engine.influencers[:2]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.npz"
            matcher = SemanticMatcher(embedding_cache_path=str(path))
            self.assertTrue(matcher.fit_corpus(records, persist_cache=False))
            for invalid in (np.full((2, 384), np.nan), np.ones((2, 1))):
                np.savez_compressed(path, fingerprint=matcher.corpus_fingerprint,
                                    embeddings=invalid, valid_mask=matcher.valid_mask)
                self.assertTrue(matcher.fit_corpus(records, persist_cache=False))
                self.assertFalse(matcher.loaded_from_disk_cache)
                self.assertEqual(matcher.embeddings.shape, (2, 384))
                self.assertTrue(np.isfinite(matcher.embeddings).all())

    def test_invalid_vectors_cannot_enter_cache(self):
        for bad in (np.zeros((1, 384)), np.full((1, 384), np.nan), np.ones((1, 12))):
            with patch.object(self.matcher.model, "encode", return_value=bad):
                other = SemanticMatcher(embedding_cache_path=None)
                self.assertFalse(other.fit_corpus(self.engine.influencers[:1]))
                self.assertEqual(other.status, "corpus_inference_failed")
                self.assertIsNone(self.matcher.encode_product_query(dict(PRODUCT, product_name="Invalid")))
