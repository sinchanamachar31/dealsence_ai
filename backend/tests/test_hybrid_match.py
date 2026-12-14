"""Exercise the actual match routes with synthetic live listings and no database."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.api.match_routes import get_core_db, get_sim_db, router
from backend.models.core_models import AudienceCommentSignal
from backend.services import matching


class HybridMatchTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(router)
        engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        self.addCleanup(engine.dispose)
        AudienceCommentSignal.__table__.create(engine)
        self.db = self.enterContext(Session(engine))
        app.dependency_overrides[get_core_db] = lambda: self.db
        app.dependency_overrides[get_sim_db] = lambda: None
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.enterContext(patch.object(matching, "_LIVE_MATCHER", None))
        self.enterContext(patch.dict("os.environ", {"DEALSENSE_SENTENCE_MODEL": ""}))
        self.listings = [
            SimpleNamespace(
                sim_creator_id=i, creator_handle="@"+name, creator_name=name,
                niche="Lifestyle", followers=5000, engagement_rate=0.04,
                promotion_fit_score=70, recommended_fee=500, updated_at=None,
            )
            for i, name in [(101, "Audio"), (202, "Pets")]
        ]
        self.creators = {
            101: SimpleNamespace(bio="Wireless earphones for commuting and clear voice calls."),
            202: SimpleNamespace(bio="Puppy obedience training and homemade dog biscuits."),
        }
        self.enterContext(patch.object(matching, "_candidate_data",
                                       return_value=(self.listings, self.creators, {})))
        self.payload = dict(product_name="Bluetooth headset", category="Technology",
                            description="Lightweight headphones for train commuting.",
                            budget=2000, objective="max_reach")

    def post(self, suffix="", **changes):
        response = self.client.post("/api/match" + suffix, json={**self.payload, **changes})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        for item in body["results"]:
            rows = item["breakdown"]
            self.assertEqual(len(rows), 5)
            self.assertEqual(round(sum(r["contribution"] for r in rows), 2), item["match_score"])
            for row in rows:
                self.assertTrue(0 <= row["score"] <= 100)
                self.assertEqual(row["weight"], body["weights"][row["factor"]])
                self.assertAlmostEqual(row["score"] * row["weight"], row["contribution"], delta=0.01)
                if row["factor"] == "creator_product_compatibility":
                    self.assertEqual(row["score"], round(100 * item["compatibility_similarity"], 2))
        return body

    def test_exact_and_over_budget(self):
        self.listings[1].recommended_fee = 600
        body = self.post(budget=500, objective="min_cost_per_click")
        exact, over = body["results"]
        self.assertEqual(exact["budget_fit"]["status"], "exact")
        self.assertEqual(over["budget_fit"]["status"], "over")
        self.assertEqual(over["budget_fit"]["remaining"], -100)
        self.assertGreater(exact["budget_fit"]["score"], over["budget_fit"]["score"])

    def test_strict_budget_and_zero(self):
        self.listings[1].recommended_fee = 501
        body = self.post(budget=500, strict_budget=True)
        self.assertEqual([r["sim_creator_id"] for r in body["results"]], [101])
        self.assertEqual(self.post(budget=0, strict_budget=True)["results"], [])
        self.listings[0].recommended_fee = 0
        scores = {r["sim_creator_id"]: r["budget_fit"]["score"] for r in self.post(budget=0)["results"]}
        self.assertEqual(scores, {101: 100, 202: 0})

    def test_missing_demographics_preserve_legacy_audience_and_hybrid(self):
        self.listings[0].followers = 10000
        self.listings[0].niche = "Technology"
        original = self.post()
        targeted = self.post(target_age_range="18-34", target_gender="female", target_location="Mumbai")
        self.assertEqual(targeted["matching_mode"], "hybrid")
        for old, new in zip(original["results"], targeted["results"]):
            self.assertEqual(old["breakdown"], new["breakdown"])
            self.assertEqual(new["audience_fit"]["mode"], "category_reach")
            self.assertEqual(new["audience_fit"]["missing_fields"], ["age", "gender", "location"])
            self.assertIsNone(new["audience_fit"]["demographics_and_interests_score"])
            self.assertTrue(any("audience age" in msg for msg in new["missing_evidence"]))
        self.assertEqual(original["results"][0]["audience_fit"]["score"], 100)

    def test_high_intent_categories_and_explicit_interests(self):
        for i, (category, intent) in enumerate([("Photography", True), ("Music", False)]):
            self.db.add(AudienceCommentSignal(sim_post_id=i, sim_creator_id=101,
                                              category=category, is_high_intent=intent, comment_text="Example"))
        self.db.commit()
        self.creators[202].audience_interests = ["Music"]
        first, second = self.post(target_interests=["Music"])["results"]
        self.assertEqual(first["sim_creator_id"], 202)
        self.assertEqual(first["audience_fit"]["interest_source"], "profile")
        self.assertEqual(second["audience_fit"]["interest_source"], "high_intent_categories")
        self.assertEqual(second["audience_fit"]["score"], 15)

    def test_targeted_location_and_partial_evidence(self):
        self.creators[101].audience_location = "Mumbai, India"
        self.creators[202].audience_location = "Delhi, India"
        first, second = self.post(target_location="Delhi", target_gender="female")["results"]
        self.assertEqual(first["sim_creator_id"], 202)
        self.assertEqual(first["audience_fit"]["score"], 100)
        self.assertEqual(first["audience_fit"]["missing_fields"], ["gender"])
        self.assertEqual(second["audience_fit"]["location_score"], 65)

    def test_demographics_and_budget_whatif(self):
        self.creators[202].audience_age = {"18-24": .8, "25-34": .2}
        self.creators[202].audience_gender_distribution = {"female": .9, "male": .1}
        self.listings[1].recommended_fee = 600
        weights = {k: float(k == "budget_compatibility") for k in matching.OBJECTIVE_WEIGHTS["max_reach"]}
        body = self.post("/whatif", target_age_range="18-24", target_gender="female",
                         budget=500, weights=weights)
        self.assertEqual(body["old_top_creator_id"], 202)
        self.assertEqual(body["new_top_creator_id"], 101)
        self.assertEqual(body["results"][1]["audience_fit"]["score"], 100)
        self.assertEqual(len(self.post("/whatif", strict_budget=True, budget=500)["results"]), 1)

    def test_invalid_targets(self):
        for changes in [dict(target_age_range="34-18"), dict(target_interests=[" "])]:
            response = self.client.post("/api/match", json={**self.payload, **changes})
            self.assertEqual(response.status_code, 422)

    def test_autopsy_reports_only_observed_dimensions(self):
        creator = self.creators[101]
        creator.audience_age = {"18-24": .5}
        creator.audience_gender_distribution = {"female": .4}
        creator.audience_interests = ["music"]
        creator.audience_location = "Mumbai"
        body = self.post(target_age_range="18-24", target_gender="female",
                         target_interests=["music", "fitness"], target_location="Mumbai")
        by_id = {row["sim_creator_id"]: row for row in body["results"]}
        self.assertEqual(by_id[101]["audience_fit"]["dimension_scores"],
                         {"age": 70, "gender": 54, "interests": 50, "location": 100})
        self.assertEqual(by_id[202]["audience_fit"]["dimension_scores"], {})
        self.assertEqual(len(by_id[202]["audience_fit"]["missing_fields"]), 4)
        self.assertIn("category and reach", by_id[202]["explanation"])

    def test_whatif_retains_autopsy_and_separate_evidence(self):
        body = self.post("/whatif", objective="max_engagement", budget=499.50, target_location="Goa")
        for row in body["results"]:
            self.assertEqual(row["budget_fit"]["remaining"], -.5)
            self.assertEqual(row["budget_fit"]["budget"], 499.5)
            self.assertEqual(row["audience_fit"]["missing_fields"], ["location"])
            self.assertIn("evidence_confidence", row["evidence"])
            self.assertNotIn("evidence_confidence", body["weights"])
            self.assertIsNotNone(row["semantic_similarity"])

    def test_real_hybrid_and_whatif(self):
        for objective, weights in matching.OBJECTIVE_WEIGHTS.items():
            body = self.post(objective=objective)
            self.assertEqual(body["weights"], weights)
            self.assertEqual(body["matching_mode"], "hybrid")
            self.assertEqual(body["embedding_engine"], "sentence-transformers")
            self.assertEqual(body["model_name"], "all-MiniLM-L6-v2")
            self.assertFalse(body["fallback_used"])
            audio, pets = body["results"]
            self.assertEqual(audio["sim_creator_id"], 101)
            self.assertGreater(audio["semantic_similarity"], pets["semantic_similarity"])
            for item in body["results"]:
                semantic, lexical = item["semantic_similarity"], item["tfidf_similarity"]
                self.assertTrue(0 <= semantic <= 1 and 0 <= lexical <= 1)
                self.assertAlmostEqual(item["compatibility_similarity"], .6*semantic + .4*lexical)
        custom = {key: float(key == "creator_product_compatibility") for key in weights}
        comparison = self.post("/whatif", weights=custom)
        self.assertEqual(comparison["weights"], custom)
        self.assertEqual(comparison["matching_mode"], "hybrid")
        self.assertEqual(len(comparison["changes"]), 2)

    def test_live_cache_reorders_and_refreshes_only_changed_profiles(self):
        original = self.post()["results"]
        matcher = matching._LIVE_MATCHER
        self.assertIsNone(matcher.embedding_cache_path)
        self.assertEqual(matcher.embeddings.shape, (2, 384))
        with patch.object(matcher.model, "encode", wraps=matcher.model.encode) as encode:
            self.listings.reverse()
            self.assertEqual(self.post()["results"], original)
            encode.assert_not_called()
            self.creators[202].bio = "Bluetooth headset reviews"
            self.post()
            encode.assert_called_once()
            self.assertEqual(len(encode.call_args.args[0]), 1)
            self.assertIn(self.creators[202].bio, encode.call_args.args[0][0])

    def test_query_failure_and_recovery(self):
        self.post()
        with patch.object(matching._LIVE_MATCHER.model, "encode", side_effect=RuntimeError):
            body = self.post(product_name="New wireless headphones")
            self.assertTrue(body["fallback_used"])
            self.assertEqual(body["matching_mode"], "tfidf_fallback")
            self.assertEqual(body["embedding_engine"], "tfidf_cosine")
            self.assertIsNone(body["model_name"])
            for item in body["results"]:
                self.assertIsNone(item["semantic_similarity"])
                self.assertEqual(item["compatibility_similarity"], item["tfidf_similarity"])
        self.assertEqual(self.post(product_name="New wireless headphones")["matching_mode"], "hybrid")

    def test_no_creators_does_not_claim_inference(self):
        self.listings.clear()
        body = self.post()
        self.assertEqual(body["results"], [])
        self.assertEqual(body["matching_mode"], "no_candidates")
        self.assertIsNone(body["model_name"])
