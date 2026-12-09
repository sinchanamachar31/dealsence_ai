"""Phase 15 tests: Instagram backend data adapter & SmartMatchingEngine integration."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import unittest

from ai_engine.integration import adapt_instagram_creator, adapt_instagram_creators
from ai_engine.recommendation.campaign_optimizer import CampaignOptimizer
from ai_engine.recommendation.matching_engine import SmartMatchingEngine


def _make_sample_product() -> dict:
    return {
        "product_name": "GlowDrop Vitamin C Serum",
        "product_category": "Skincare & Beauty",
        "primary_influencer_niche": "Skincare & Beauty",
        "related_niches": ["Beauty & Skincare", "Fashion & Lifestyle"],
        "product_description": (
            "Brightening hyaluronic vitamin C serum for acne-safe daily glow routines "
            "targeted at young adults in India."
        ),
        "target_audience_age": "18-34",
        "target_audience_gender": "female",
        "target_customer_interests": ["skincare", "vitamin c", "serum", "beauty"],
        "target_location": "India",
        "budget": 30000,
        "campaign_goal": "Conversions & sales",
    }


def _make_orm_like_creators() -> list:
    posts_1 = [
        SimpleNamespace(
            id=11,
            category="Skincare & Beauty",
            caption="Morning vitamin C serum routine for glowing hydrated skin",
            views=18000,
            likes=1450,
            comments_count=85,
            comments=[
                SimpleNamespace(id=1, intent_label="purchase_intent", text="Where to buy?"),
                SimpleNamespace(id=2, intent_label="question", text="Safe for sensitive skin?"),
            ],
        ),
        SimpleNamespace(
            id=12,
            category="Skincare & Beauty",
            caption="Honest 14 day niacinamide and sunscreen test",
            views=22000,
            likes=1650,
            comments_count=95,
            comments=[],
        ),
    ]
    c1 = SimpleNamespace(
        id=101,
        handle="skincare.anya",
        display_name="Anya Sharma",
        niche="Skincare & Beauty",
        platform="Instagram",
        bio="Dermat-friendly skincare routines, serums & daily sunscreen reviews in Mumbai.",
        avatar_url="https://example.com/anya.jpg",
        follower_count=30000,
        engagement_rate=0.052,
        is_demo_creator=True,
        audience_age={"18-24": 35, "25-34": 45, "35-44": 20},
        audience_gender_distribution={"female": 75, "male": 20, "other": 5},
        audience_location={"India": 82, "UAE": 10, "UK": 8},
        previous_brand_collaborations=["Nykaa", "Minimalist"],
        contents=posts_1,
    )
    c2 = SimpleNamespace(
        id=102,
        handle="@tech.kabir",
        display_name="Kabir Verma",
        niche="Tech & Gadgets",
        platform="Instagram",
        bio="Mechanical keyboards, laptops, smartphone camera comparisons.",
        avatar_url=None,
        follower_count=45000,
        engagement_rate=0.031,
        is_demo_creator=False,
        audience_age={"18-24": 0.40, "25-34": 0.45, "35-44": 0.15},
        audience_gender_distribution={"male": 78, "female": 20, "other": 2},
        audience_location="Bengaluru, India",
        previous_brand_collaborations=[],
        contents=[],
    )
    return [c1, c2]


class TestInstagramAdapterAndEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = SmartMatchingEngine()

    def test_adapter_normalizes_orm_object_units_and_demographics(self) -> None:
        orm_c1 = _make_orm_like_creators()[0]
        adapted = adapt_instagram_creator(orm_c1)

        self.assertEqual(adapted["influencer_id"], "ig_sim_101")
        self.assertEqual(adapted["external_creator_id"], "101")
        self.assertEqual(adapted["candidate_source"], "instagram_backend")
        self.assertEqual(adapted["data_source_type"], "SIMULATED")
        self.assertEqual(adapted["instagram_handle"], "@skincare.anya")
        self.assertEqual(adapted["follower_tier"], "micro")
        self.assertAlmostEqual(adapted["engagement_rate"], 5.47, places=2)
        self.assertAlmostEqual(adapted["reported_engagement_rate"], 5.2, places=2)
        self.assertEqual(adapted["average_likes"], 1550)
        self.assertEqual(adapted["average_comments"], 90)
        self.assertEqual(adapted["average_views"], 20000)
        self.assertAlmostEqual(sum(adapted["audience_age"].values()), 1.0, places=3)
        self.assertAlmostEqual(adapted["audience_age"]["25-34"], 0.45, places=3)
        self.assertAlmostEqual(adapted["audience_gender_distribution"]["female"], 0.75, places=3)
        self.assertEqual(adapted["audience_location"], "India, UAE, UK")
        self.assertEqual(adapted["audience_location_breakdown"]["India"], 82.0)
        self.assertTrue(adapted["price_is_estimated"])
        self.assertIsNone(adapted["estimated_collaboration_price"])
        self.assertIsNone(adapted["fake_followers_pct"])
        self.assertIn("fake_followers_pct", adapted["missing_fields"])
        self.assertEqual(adapted["missing_core_fields"], [])
        self.assertIn("fake_followers_pct", adapted["missing_optional_telemetry"])
        self.assertEqual(adapted["post_count"], 2)
        self.assertEqual(adapted["comment_count"], 2)
        self.assertEqual(adapted["comment_intent_summary"].get("purchase_intent"), 1)

    def test_adapter_handles_api_dict_with_missing_and_invalid_values(self) -> None:
        raw_api_creator = {
            "id": 205,
            "handle": "minimal.creator",
            "display_name": "Minimal User",
            "niche": "",
            "bio": None,
            "follower_count": 0,
            "engagement_rate": -0.05,
            "average_likes": -10,
            "audience_age": None,
            "audience_gender_distribution": {},
            "audience_location": None,
            "previous_brand_collaborations": None,
        }
        adapted = adapt_instagram_creator(raw_api_creator)

        self.assertEqual(adapted["instagram_handle"], "@minimal.creator")
        self.assertEqual(adapted["follower_tier"], "unknown")
        self.assertIsNone(adapted["engagement_rate"])
        self.assertIsNone(adapted["average_likes"])
        self.assertIsNone(adapted["audience_age"])
        self.assertIsNone(adapted["audience_gender_distribution"])
        self.assertIsNone(adapted["audience_location"])
        self.assertEqual(adapted["previous_brand_collaborations"], [])
        self.assertEqual(adapted["data_completeness"], "low")
        self.assertIn("engagement_rate", adapted["missing_fields"])
        self.assertIn("audience_age", adapted["missing_fields"])

    def test_engine_instagram_backend_only_mode(self) -> None:
        ext_creators = adapt_instagram_creators(_make_orm_like_creators())
        product = _make_sample_product()

        recs = self.engine.recommend(
            product,
            top_k=5,
            candidate_source="instagram_backend",
            external_candidates=ext_creators,
        )
        self.assertEqual(len(recs), 2)
        self.assertEqual(recs[0]["instagram_handle"], "@skincare.anya")
        self.assertEqual(recs[0]["candidate_source"], "instagram_backend")
        self.assertEqual(recs[0]["external_creator_id"], "101")
        self.assertTrue(recs[0]["price_is_estimated"])
        self.assertIn("match_autopsy", recs[0])
        self.assertIn("trust_radar", recs[0])
        self.assertGreater(recs[0]["match_score"], recs[1]["match_score"])

    def test_engine_empty_instagram_candidates_returns_empty(self) -> None:
        recs = self.engine.recommend(
            _make_sample_product(),
            top_k=5,
            candidate_source="instagram_backend",
            external_candidates=[],
        )
        self.assertEqual(recs, [])

    def test_engine_combined_mode_deduplicates_handles_and_preserves_sources(self) -> None:
        base_handle = self.engine.influencers[0]["instagram_handle"]
        duplicate_ext = adapt_instagram_creator({
            "id": 999,
            "handle": base_handle.lstrip("@"),
            "display_name": "Override External Skincare",
            "niche": "Skincare & Beauty",
            "bio": "Vitamin C serum routines and dermatology skincare creator in India.",
            "follower_count": 32000,
            "engagement_rate": 0.06,
            "audience_age": {"18-24": 40, "25-34": 45, "35-44": 15},
            "audience_gender_distribution": {"female": 80, "male": 20},
            "audience_location": {"India": 90, "UAE": 10},
            "contents": [
                {
                    "category": "Skincare & Beauty",
                    "caption": "Brightening vitamin C serum review",
                    "likes": 1800,
                    "comments_count": 120,
                    "views": 25000,
                }
            ],
        })
        ext_list = [duplicate_ext] + adapt_instagram_creators(_make_orm_like_creators()[:1])

        recs = self.engine.recommend(
            _make_sample_product(),
            top_k=15,
            candidate_source="combined",
            external_candidates=ext_list,
        )
        handles = [r["instagram_handle"].lower() for r in recs]
        self.assertEqual(len(handles), len(set(handles)))
        self.assertTrue(any(r["candidate_source"] == "instagram_backend" for r in recs))
        self.assertTrue(any(r["candidate_source"] == "synthetic_dataset" for r in recs))

        for item in recs:
            if item["instagram_handle"].lower() == base_handle.lower():
                self.assertEqual(item["candidate_source"], "instagram_backend")
                self.assertEqual(item["external_creator_id"], "999")

    def test_invalid_candidate_source_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            self.engine.recommend(
                _make_sample_product(),
                candidate_source="unknown_source",
            )

    def test_concurrent_calls_do_not_mutate_shared_dataset_or_cache(self) -> None:
        initial_cache_id = id(self.engine._cached_records)
        initial_count = len(self.engine.influencers)
        ext_creators = adapt_instagram_creators(_make_orm_like_creators())
        product = _make_sample_product()

        def _worker(mode_idx: int) -> str:
            if mode_idx % 3 == 0:
                res = self.engine.recommend(
                    product,
                    top_k=3,
                    candidate_source="instagram_backend",
                    external_candidates=ext_creators,
                )
                return res[0]["candidate_source"]
            if mode_idx % 3 == 1:
                res = self.engine.recommend(
                    product,
                    top_k=5,
                    candidate_source="combined",
                    external_candidates=ext_creators,
                )
                return f"combined:{len(res)}"
            res = self.engine.recommend(product, top_k=5)
            return res[0]["candidate_source"]

        with ThreadPoolExecutor(max_workers=6) as pool:
            outputs = list(pool.map(_worker, range(12)))

        self.assertEqual(len(outputs), 12)
        self.assertEqual(len(self.engine.influencers), initial_count)
        self.assertEqual(len(self.engine._cached_records), initial_count)
        self.assertEqual(id(self.engine._cached_records), initial_cache_id)
        if self.engine.semantic_matcher.embeddings is not None:
            self.assertEqual(self.engine.semantic_matcher.embeddings.shape[0], initial_count)

    def test_campaign_optimizer_supports_instagram_and_combined_modes(self) -> None:
        ext_creators = adapt_instagram_creators(_make_orm_like_creators())
        optimizer = CampaignOptimizer(matching_engine=self.engine)
        product = _make_sample_product()

        ig_plan = optimizer.optimize_campaign(
            product_profile=product,
            marketing_budget=40000.0,
            preferred_influencer_count=2,
            min_influencers=1,
            max_influencers=2,
            candidate_source="instagram_backend",
            external_candidates=ext_creators,
        )
        self.assertEqual(ig_plan["status"], "optimized")
        self.assertEqual(ig_plan["candidate_source"], "instagram_backend")
        self.assertGreaterEqual(ig_plan["selected_count"], 1)
        self.assertTrue(
            all(a["candidate_source"] == "instagram_backend" for a in ig_plan["influencer_allocations"])
        )
        self.assertLessEqual(ig_plan["total_allocated_budget"], 40000.0)

        combined_plan = optimizer.optimize_campaign(
            product_profile=product,
            marketing_budget=60000.0,
            preferred_influencer_count=3,
            min_influencers=1,
            max_influencers=3,
            candidate_source="combined",
            external_candidates=ext_creators,
        )
        self.assertEqual(combined_plan["status"], "optimized")
        self.assertEqual(combined_plan["candidate_source"], "combined")
        self.assertLessEqual(combined_plan["total_allocated_budget"], 60000.0)

    def test_ad_hoc_semantic_cache_hits_and_invalidates_on_text_change(self) -> None:
        product = _make_sample_product()
        creators = adapt_instagram_creators(_make_orm_like_creators())
        matcher = self.engine.semantic_matcher
        if not matcher._ensure_model_loaded():
            self.skipTest("Local semantic model unavailable in test environment")

        sims1, mask1, ok1 = matcher.compute_ad_hoc_similarities(product, creators)
        self.assertTrue(ok1)
        self.assertTrue(bool(mask1[0]))
        cache_size_after_first = len(matcher._ad_hoc_embedding_cache)
        self.assertGreaterEqual(cache_size_after_first, 2)

        # Identical creator records hit cache cleanly without growing cache
        sims2, mask2, ok2 = matcher.compute_ad_hoc_similarities(product, creators)
        self.assertTrue(ok2)
        self.assertEqual(len(matcher._ad_hoc_embedding_cache), cache_size_after_first)
        self.assertAlmostEqual(float(sims1[0]), float(sims2[0]), places=5)

        # Updating a creator's bio/content invalidates that creator's text hash (no stale result)
        modified = [dict(creators[0]), dict(creators[1])]
        modified[0]["bio"] = "Automotive exhaust tuning and car detailing reviews."
        modified[0]["content_niche"] = "Automotive"
        modified[0]["content_text"] = "Automotive exhaust tuning and car detailing reviews."
        sims3, _, ok3 = matcher.compute_ad_hoc_similarities(product, modified)
        self.assertTrue(ok3)
        self.assertGreater(len(matcher._ad_hoc_embedding_cache), cache_size_after_first)
        self.assertLess(float(sims3[0]), float(sims1[0]))

    def test_combined_duplicate_handle_collision_preserves_array_alignment(self) -> None:
        base_zero = self.engine.influencers[0]
        base_mid = self.engine.influencers[5]
        base_tail = self.engine.influencers[10]

        ext_override = adapt_instagram_creator({
            "id": 9101,
            "handle": base_zero["instagram_handle"].lstrip("@"),
            "display_name": "Override Zero Skincare",
            "niche": "Clean Skincare & Beauty",
            "bio": "Hydrating barrier repair skincare serums and gentle cleansers.",
            "follower_count": 48000,
            "engagement_rate": 0.048,
            "audience_age": {"18-24": 45, "25-34": 40, "35-44": 15},
            "audience_gender_distribution": {"female": 82, "male": 18},
            "audience_location": {"India": 90},
            "contents": [{"category": "skincare_routine", "caption": "Barrier serum cleanser guide", "likes": 1800, "comments_count": 100, "views": 22000}],
        })
        ext_mid_collide = adapt_instagram_creator({
            "id": 9102,
            "handle": base_mid["instagram_handle"].lstrip("@"),
            "display_name": "Override Mid Tech",
            "niche": "Tech & Student Productivity",
            "bio": "Mechanical keyboards and study setups.",
            "follower_count": 35000,
            "engagement_rate": 0.039,
            "audience_age": {"18-24": 55, "25-34": 35, "35-44": 10},
            "audience_gender_distribution": {"male": 75, "female": 25},
            "audience_location": {"India": 88},
            "contents": [{"category": "desk_setup", "caption": "Budget mechanical keyboard setup", "likes": 1200, "comments_count": 60, "views": 18000}],
        })
        product = {
            "product_name": "BarrierCalm Hydrating Cleanser",
            "product_category": "Beauty & Skincare",
            "product_description": "Gentle ceramide hydration cleanser and moisturizer for skin barrier support.",
            "target_customer_age": "18-34",
            "target_customer_gender": "female",
            "target_customer_interests": ["skincare_routine", "hydration"],
            "target_location": "India",
            "marketing_budget": 30000.0,
        }
        pool_entries, sims, tf_sims, sem_sims, _, _ = self.engine._build_recommendation_pool(
            product_profile=product,
            candidate_source="combined",
            external_candidates=[ext_override, ext_mid_collide],
            matching_mode="hybrid",
            semantic_weights=None,
        )
        self.assertEqual(len(pool_entries), len(sims))
        self.assertEqual(len(pool_entries), len(tf_sims))
        self.assertEqual(len(pool_entries), len(sem_sims))
        self.assertEqual(len(pool_entries), len(self.engine.influencers))

        # Verify surviving synthetic tail creator keeps its exact standalone similarity after shifts
        synth_only = {
            r["influencer_id"]: r
            for r in self.engine.recommend(
                product,
                top_k=5,
                candidate_ids=[base_tail["influencer_id"]],
                candidate_source="synthetic_dataset",
            )
        }
        combined_tail = {
            r["influencer_id"]: r
            for r in self.engine.recommend(
                product,
                top_k=5,
                candidate_ids=[base_tail["influencer_id"]],
                candidate_source="combined",
                external_candidates=[ext_override, ext_mid_collide],
            )
        }
        self.assertAlmostEqual(
            combined_tail[base_tail["influencer_id"]]["tfidf_similarity"],
            synth_only[base_tail["influencer_id"]]["tfidf_similarity"],
            places=4,
        )
        self.assertEqual(
            combined_tail[base_tail["influencer_id"]]["niche_score"],
            synth_only[base_tail["influencer_id"]]["niche_score"],
        )

    def test_skincare_keywords_stopwords_taxonomy_and_unrelated_separation(self) -> None:
        from ai_engine.intelligence.product_analyzer import analyze_product_requirements

        nlp = analyze_product_requirements({
            "product_name": "Skincare products for women",
            "brand_name": "DermPure",
            "product_category": "",
            "product_description": (
                "Daily skincare products for women and men with hydration, cleansers, "
                "moisturizers, and skin barrier repair items."
            ),
            "marketing_budget": 30000,
        })
        self.assertEqual(nlp["primary_influencer_niche"], "Beauty & Skincare")
        for generic in ("for", "and", "the", "products", "product", "women", "men", "daily", "items"):
            self.assertNotIn(generic, nlp["extracted_keywords"])
        for domain_term in ("skincare", "hydration", "cleansers", "moisturizers", "skin", "barrier"):
            self.assertIn(domain_term, nlp["extracted_keywords"])

        skincare_creator = adapt_instagram_creator({
            "id": 9201,
            "handle": "skincare.demo",
            "display_name": "Skincare Demo",
            "niche": "Clean Skincare & Beauty",
            "bio": "Hydration, cleansers, moisturizers, and skin barrier care routines.",
            "follower_count": 60000,
            "engagement_rate": 0.045,
            "audience_age": {"18-24": 40, "25-34": 45, "35-44": 15},
            "audience_gender_distribution": {"female": 80, "male": 20},
            "audience_location": {"India": 90},
            "contents": [{"category": "skincare_routine", "caption": "Daily cleanser moisturizer skin barrier guide", "likes": 2500, "comments_count": 90, "views": 30000}],
        })
        food_creator = adapt_instagram_creator({
            "id": 9202,
            "handle": "food.demo",
            "display_name": "Food Demo",
            "niche": "Healthy Food & Nutrition",
            "bio": "High-protein millet recipes and balanced home cooking.",
            "follower_count": 60000,
            "engagement_rate": 0.045,
            "audience_age": {"18-24": 40, "25-34": 45, "35-44": 15},
            "audience_gender_distribution": {"female": 80, "male": 20},
            "audience_location": {"India": 90},
            "contents": [{"category": "meal_prep", "caption": "Quick dinner bowls", "likes": 2500, "comments_count": 90, "views": 30000}],
        })
        tech_creator = adapt_instagram_creator({
            "id": 9203,
            "handle": "tech.demo",
            "display_name": "Tech Demo",
            "niche": "Tech & Student Productivity",
            "bio": "Mechanical keyboards, desk setups, and coding tools.",
            "follower_count": 60000,
            "engagement_rate": 0.045,
            "audience_age": {"18-24": 40, "25-34": 45, "35-44": 15},
            "audience_gender_distribution": {"female": 80, "male": 20},
            "audience_location": {"India": 90},
            "contents": [{"category": "desk_setup", "caption": "Study workflow lamp review", "likes": 2500, "comments_count": 90, "views": 30000}],
        })

        self.assertEqual(skincare_creator["content_niche"], "Clean Skincare & Beauty")
        self.assertEqual(skincare_creator["canonical_niche"], "Beauty & Skincare")
        self.assertEqual(skincare_creator["audience_interests"], ["skincare routine"])

        product_profile = {
            **nlp,
            "product_description": "Hydration, cleansers, moisturizers, and skin barrier care.",
            "target_customer_interests": nlp["target_audience_interests"],
        }
        recs = self.engine.recommend(
            product_profile,
            top_k=3,
            candidate_source="instagram_backend",
            external_candidates=[skincare_creator, food_creator, tech_creator],
        )
        self.assertEqual(recs[0]["instagram_handle"], "@skincare.demo")
        self.assertEqual(recs[0]["content_niche"], "Clean Skincare & Beauty")
        self.assertGreaterEqual(recs[0]["niche_score"], 65.0)
        self.assertLess(recs[1]["niche_score"], 30.0)
        self.assertLess(recs[2]["niche_score"], 30.0)
        self.assertGreater(recs[0]["match_score"], recs[1]["match_score"] + 15.0)

    def test_phase2_er_consistency_cohort_trust_radar_neutral_wording_and_completeness(self) -> None:
        from ai_engine.intelligence.engagement_analyzer import analyze_engagement_health
        from ai_engine.intelligence.fraud_detector import InfluencerAnomalyDetector
        from ai_engine.intelligence.influencer_analyzer import build_trust_radar
        from ai_engine.preprocessing.influencer_preprocessing import evaluate_data_completeness

        # 1. Reported vs calculated ER consistency & single non-duplicate ER flag
        divergent = adapt_instagram_creator({
            "id": 9301,
            "handle": "meera.ercheck",
            "display_name": "Meera ER",
            "niche": "Clean Skincare & Beauty",
            "bio": "Gentle skincare routines and ingredient checks.",
            "follower_count": 92300,
            "engagement_rate": 0.047,  # reported 4.7% vs calculated 3.85%
            "audience_age": {"18-24": 40, "25-34": 45, "35-44": 15},
            "audience_gender_distribution": {"female": 82, "male": 18},
            "audience_location": {"India": 90},
            "previous_brand_collaborations": ["Minimalist"],
            "contents": [
                {"category": "skincare_routine", "caption": "Ceramide serum guide", "likes": 3554, "comments_count": 3, "views": 42850}
            ],
        })
        self.assertAlmostEqual(divergent["engagement_rate"], 3.85, places=2)
        self.assertAlmostEqual(divergent["reported_engagement_rate"], 4.7, places=2)
        self.assertEqual(divergent["data_completeness"], "high")
        self.assertEqual(divergent["missing_core_fields"], [])
        self.assertEqual(
            set(divergent["missing_optional_telemetry"]),
            {"fake_followers_pct", "estimated_collaboration_price"},
        )

        # Build a realistic 12-creator Instagram reel cohort (where views ~40-55% of followers)
        cohort = [divergent]
        for idx in range(1, 12):
            cohort.append(
                adapt_instagram_creator({
                    "id": 9310 + idx,
                    "handle": f"ig.cohort{idx}",
                    "display_name": f"Cohort {idx}",
                    "niche": "Clean Skincare & Beauty",
                    "bio": "Daily hydration, cleansers, moisturizers, and skin barrier care.",
                    "follower_count": 50000 + idx * 4000,
                    "engagement_rate": 0.045,
                    "audience_age": {"18-24": 40, "25-34": 45, "35-44": 15},
                    "audience_gender_distribution": {"female": 80, "male": 20},
                    "audience_location": {"India": 90},
                    "previous_brand_collaborations": ["DotAndKey"],
                    "contents": [
                        {
                            "category": "skincare_routine",
                            "caption": "Morning barrier moisturizer routine",
                            "likes": 2200 + idx * 150,
                            "comments_count": 4,
                            "views": 25000 + idx * 1500,
                        }
                    ],
                })
            )

        cohort_detector = InfluencerAnomalyDetector().fit(cohort)
        rep_norm = cohort_detector.analyze(cohort[0])
        eh_norm = analyze_engagement_health(cohort[0])
        tr_norm = build_trust_radar(cohort[0], eng_health=eh_norm, anomaly_report=rep_norm)

        self.assertLess(rep_norm["anomaly_risk_score"], 25.0)
        self.assertEqual(rep_norm["anomaly_status"], "Normal Pattern")
        self.assertFalse(tr_norm["risk_level"].startswith("High Caution"))
        er_flags = [f for f in tr_norm["anomaly_flags"] if "differs from calculated" in f.lower()]
        self.assertEqual(len(er_flags), 1)
        c2l_flags = [f for f in tr_norm["anomaly_flags"] if "comment" in f.lower()]
        self.assertLessEqual(len(c2l_flags), 1)

        # Genuine extreme outlier in the same cohort still triggers manual review with neutral wording
        extreme_outlier = dict(
            cohort[1],
            influencer_id="ig_sim_9399",
            instagram_handle="@outlier.probe",
            average_likes=12000,
            average_comments=1,
            average_views=400,
            engagement_rate=12.0,
            reported_engagement_rate=1.1,
            fake_followers_pct=33.0,
        )
        rep_out = cohort_detector.analyze(extreme_outlier)
        tr_out = build_trust_radar(extreme_outlier, eng_health=analyze_engagement_health(extreme_outlier), anomaly_report=rep_out)
        self.assertGreaterEqual(rep_out["anomaly_risk_score"], 55.0)
        self.assertEqual(rep_out["anomaly_status"], "High Review Priority")
        self.assertTrue(tr_out["risk_level"].startswith("High Caution"))
        self.assertIn("do not prove", tr_out["anomaly_disclaimer"].lower())

        # Verify neutral terminology everywhere (no accusatory "engagement pod" or "suspicious engagement")
        _, _, _, pre_flags = evaluate_data_completeness(extreme_outlier)
        combined_text = " ".join(
            [tr_out["risk_level"]] + tr_out["anomaly_flags"] + pre_flags + rep_out["suspicious_patterns"]
        ).lower()
        self.assertNotIn("potential engagement pod", combined_text)
        self.assertNotIn("suspicious engagement", combined_text)

        # 3. Completeness & optional telemetry vs missing core profile separation
        product = {
            "product_name": "Hydrating Barrier Cream",
            "product_category": "Beauty & Skincare",
            "product_description": "Gentle hydration cleanser and barrier moisturizer.",
            "marketing_budget": 30000.0,
        }
        recs = self.engine.recommend(
            product,
            top_k=5,
            candidate_source="instagram_backend",
            external_candidates=cohort,
        )
        top_rec = recs[0]
        self.assertEqual(top_rec["match_autopsy"]["confidence_penalty"], 0.0)
        self.assertTrue(top_rec["price_is_estimated"])
        self.assertLessEqual(top_rec["match_score"], 93.0)
        self.assertFalse(top_rec["trust_radar"]["risk_level"].startswith("High Caution"))

        missing_core = dict(cohort[1], audience_age=None, missing_fields=["audience_age", "fake_followers_pct", "estimated_collaboration_price"], missing_core_fields=["audience_age"])
        recs_core_gap = self.engine.recommend(
            product,
            top_k=1,
            candidate_source="instagram_backend",
            external_candidates=[missing_core],
        )
        self.assertGreater(recs_core_gap[0]["match_autopsy"]["confidence_penalty"], 0.0)
        self.assertLessEqual(recs_core_gap[0]["match_score"], 88.0)

    def test_phase3_five_category_ranking_weights_and_benchmark_execution(self) -> None:
        from ai_engine.evaluation.performance_testing import benchmark_multimode_latency
        from ai_engine.intelligence.product_analyzer import analyze_product_requirements
        from ai_engine.recommendation.matching_engine import _DEFAULT_WEIGHTS

        # Relevance (niche + audience) has clear majority weight over hygiene factors
        self.assertGreaterEqual(
            _DEFAULT_WEIGHTS["niche_weight"] + _DEFAULT_WEIGHTS["audience_weight"], 0.60
        )

        # Build 5 domain-distinct Instagram creators across Skincare, Tech, Fitness, Food, Home
        specs = [
            ("skincare", "Clean Skincare & Beauty", "Beauty & Skincare", "Hydrating ceramide cleanser and barrier serum routines.", "skincare routine"),
            ("tech", "Tech & Student Productivity", "Technology & Gadgets", "Smartwatch wearable, AMOLED laptop accessories, and Bluetooth desk setup reviews.", "desk setup"),
            ("fitness", "Home Fitness & Strength", "Fitness & Health", "Home resistance band workouts and mobility recovery routines.", "home workout"),
            ("food", "Healthy Food & Nutrition", "Food & Culinary", "Sprouted millet breakfast bowls and protein nutrition recipes.", "meal prep"),
            ("home", "Sustainable Home & Decor", "Home & Interior", "Eco-friendly linen storage baskets and minimalist room styling.", "room styling"),
        ]
        ext_pool = [
            adapt_instagram_creator({
                "id": 9400 + idx,
                "handle": f"phase3.{key}",
                "display_name": f"Phase3 {key.title()}",
                "niche": ig_niche,
                "bio": bio,
                "follower_count": 40000,
                "engagement_rate": 0.045,
                "audience_age": {"18-24": 40, "25-34": 45, "35-44": 15},
                "audience_gender_distribution": {"female": 55, "male": 45},
                "audience_location": {"India": 90},
                "previous_brand_collaborations": ["BrandX"],
                "contents": [{"category": tag, "caption": bio, "likes": 1750, "comments_count": 60, "views": 20000}],
            })
            for idx, (key, ig_niche, _canon, bio, tag) in enumerate(specs)
        ]

        for key, ig_niche, canon_cat, desc, tag in specs:
            raw_prod = {
                "product_name": f"Phase3 {key.title()} Item",
                "product_category": canon_cat,
                "product_description": desc,
                "brand_name": "TestBrand",
                "target_customer_age": "18-34",
                "target_customer_gender": "all",
                "target_customer_interests": [tag],
                "target_location": "India",
                "marketing_budget": 30000.0,
            }
            nlp = analyze_product_requirements(raw_prod)
            prod = {
                **raw_prod,
                "cleaned_search_text": nlp["cleaned_search_text"],
                "primary_influencer_niche": nlp["primary_influencer_niche"],
                "related_niches": nlp["related_niches"],
                "extracted_keywords": nlp["extracted_keywords"],
                "target_customer_interests": nlp["target_audience_interests"],
            }
            ig_recs = self.engine.recommend(
                prod,
                top_k=5,
                candidate_source="instagram_backend",
                external_candidates=ext_pool,
            )
            self.assertEqual(ig_recs[0]["instagram_handle"], f"@phase3.{key}")
            self.assertEqual(ig_recs[0]["content_niche"], ig_niche)
            self.assertGreater(ig_recs[0]["niche_score"], ig_recs[1]["niche_score"])
            self.assertGreater(ig_recs[0]["match_score"], ig_recs[1]["match_score"])

            synth_recs = self.engine.recommend(prod, top_k=3, candidate_source="synthetic_dataset")
            self.assertEqual(synth_recs[0]["content_niche"], canon_cat)

            comb_recs = self.engine.recommend(
                prod,
                top_k=5,
                candidate_source="combined",
                external_candidates=ext_pool,
            )
            self.assertIn(comb_recs[0]["content_niche"], {ig_niche, canon_cat})

        # Benchmark execution smoke verification across all 3 modes
        bench = benchmark_multimode_latency(
            external_candidates=ext_pool,
            products=[{
                "product_name": "Bench Serum",
                "product_category": "Beauty & Skincare",
                "product_description": "Hydrating barrier serum.",
                "marketing_budget": 30000.0,
            }],
            warm_rounds=2,
            engine=self.engine,
        )
        for m in ("synthetic_dataset", "instagram_backend", "combined"):
            self.assertIn(m, bench["modes"])
            self.assertGreater(bench["modes"][m]["warm_throughput_req_per_sec"], 0.0)
            self.assertGreaterEqual(bench["modes"][m]["warm_latency_ms"]["average_ms"], 0.0)

    def test_phase4_cross_source_fairness_determinism_and_missing_data_bounds(self) -> None:
        # 1. Higher-merit synthetic outranks weaker Instagram, and higher-merit Instagram outranks weaker synthetic
        product = {
            "product_name": "Hydrating Ceramide Barrier Serum",
            "product_category": "Beauty & Skincare",
            "product_description": "Clean ceramide hydration barrier serum for sensitive skin routines.",
            "target_customer_age": "18-34",
            "target_customer_gender": "female",
            "target_customer_interests": ["skincare", "clean beauty", "hydrating"],
            "target_location": "India",
            "marketing_budget": 25000.0,
        }
        weak_ig = adapt_instagram_creator({
            "id": 9501,
            "handle": "weak.tech.ig",
            "display_name": "Weak Tech IG",
            "niche": "Tech & Student Productivity",
            "bio": "Coding laptops and desk gear.",
            "follower_count": 30000,
            "engagement_rate": 0.032,
            "audience_age": {"18-24": 40, "25-34": 45, "35-44": 15},
            "audience_gender_distribution": {"male": 80, "female": 20},
            "audience_location": {"India": 90},
            "contents": [{"category": "desk_setup", "caption": "Desk setup", "likes": 900, "comments_count": 20, "views": 12000}],
        })
        strong_ig = adapt_instagram_creator({
            "id": 9502,
            "handle": "elite.barrier.ig",
            "display_name": "Elite Barrier IG",
            "niche": "Clean Skincare & Beauty",
            "bio": "Dermatology-guided ceramide barrier serum, clean beauty, and hydrating skincare routines.",
            "follower_count": 32000,
            "engagement_rate": 0.055,
            "estimated_collaboration_price": 15000,
            "price_is_estimated": False,
            "fake_followers_pct": 1.8,
            "audience_age": {"18-24": 50, "25-34": 40, "35-44": 10},
            "audience_gender_distribution": {"female": 90, "male": 10},
            "audience_location": {"India": 95},
            "previous_brand_collaborations": ["Minimalist", "Cetaphil"],
            "contents": [
                {"category": "skincare_routine", "caption": "Hydrating ceramide barrier serum routine for clean beauty glow", "likes": 1700, "comments_count": 60, "views": 22000}
            ],
        })

        recs_synth_wins = self.engine.recommend(
            product,
            top_k=5,
            candidate_source="combined",
            external_candidates=[weak_ig],
        )
        self.assertEqual(recs_synth_wins[0]["candidate_source"], "synthetic_dataset")

        recs_ig_wins = self.engine.recommend(
            product,
            top_k=5,
            candidate_source="combined",
            external_candidates=[strong_ig, weak_ig],
        )
        self.assertEqual(recs_ig_wins[0]["instagram_handle"], "@elite.barrier.ig")
        self.assertEqual(recs_ig_wins[0]["candidate_source"], "instagram_backend")

        # 2. Repeated identical requests produce identical rankings and scores
        run1 = [(r["influencer_id"], r["match_score"], r["candidate_source"]) for r in recs_ig_wins]
        run2 = [
            (r["influencer_id"], r["match_score"], r["candidate_source"])
            for r in self.engine.recommend(
                product,
                top_k=5,
                candidate_source="combined",
                external_candidates=[strong_ig, weak_ig],
            )
        ]
        self.assertEqual(run1, run2)

        # 3. Missing data never gives an unfair ranking advantage over complete profile
        complete_c = dict(strong_ig)
        est_c = dict(
            strong_ig,
            influencer_id="est_only",
            instagram_handle="@est_only",
            estimated_collaboration_price=None,
            price_is_estimated=True,
            missing_fields=["estimated_collaboration_price"],
            missing_core_fields=[],
            missing_optional_telemetry=["estimated_collaboration_price"],
        )
        core_gap_c = dict(
            strong_ig,
            influencer_id="core_gap",
            instagram_handle="@core_gap",
            audience_age=None,
            audience_gender_distribution=None,
            missing_fields=["audience_age", "audience_gender_distribution"],
            missing_core_fields=["audience_age", "audience_gender_distribution"],
            evidence_confidence_score=62.0,
            data_completeness="medium",
        )
        comp_recs = self.engine.recommend(
            product,
            top_k=3,
            candidate_source="instagram_backend",
            external_candidates=[complete_c, est_c, core_gap_c],
        )
        by_handle = {r["instagram_handle"]: r for r in comp_recs}
        self.assertGreaterEqual(by_handle["@elite.barrier.ig"]["match_score"], by_handle["@est_only"]["match_score"])
        self.assertGreater(by_handle["@est_only"]["match_score"], by_handle["@core_gap"]["match_score"])
        self.assertLessEqual(by_handle["@est_only"]["match_score"], 93.0)
        self.assertLessEqual(by_handle["@core_gap"]["match_score"], 88.0)

    def test_phase4_budget_tiers_reliability_and_concurrency(self) -> None:
        optimizer = CampaignOptimizer(matching_engine=self.engine)
        prod = _make_sample_product()
        ext_creators = adapt_instagram_creators(_make_orm_like_creators())

        # Verify budgets across 10k, 25k, 50k, 100k never exceed ceiling and handle insufficient budget
        for b in (10000.0, 25000.0, 50000.0, 100000.0):
            plan = optimizer.optimize_campaign(
                product_profile=prod,
                marketing_budget=b,
                preferred_influencer_count=3,
                min_influencers=1,
                tier_diversity=True,
                candidate_source="synthetic_dataset",
            )
            self.assertEqual(plan["status"], "optimized")
            self.assertLessEqual(plan["total_allocated_budget"], b)
            for alt in plan["alternative_combinations"]:
                self.assertLessEqual(alt["total_allocated_budget"], b)

        tiny_plan = optimizer.optimize_campaign(
            product_profile=prod,
            marketing_budget=100.0,
            preferred_influencer_count=3,
            candidate_source="combined",
            external_candidates=ext_creators,
        )
        self.assertEqual(tiny_plan["status"], "no_feasible_combination")
        self.assertEqual(tiny_plan["total_allocated_budget"], 0.0)
        self.assertTrue(len(tiny_plan["warnings"]) > 0)

        # Warm external cache & run 18 concurrent multi-mode requests verifying exact sequential parity
        warm_info = self.engine.warm_external_cache(external_candidates=ext_creators)
        self.assertEqual(warm_info["warmed_external_candidates"], len(ext_creators))

        seq_expected = {
            src: [
                (r["influencer_id"], r["match_score"], r["candidate_source"])
                for r in self.engine.recommend(
                    prod,
                    top_k=5,
                    candidate_source=src,
                    external_candidates=(ext_creators if src != "synthetic_dataset" else None),
                )
            ]
            for src in ("synthetic_dataset", "instagram_backend", "combined")
        }

        def _worker(idx: int):
            src = ("synthetic_dataset", "instagram_backend", "combined")[idx % 3]
            recs = self.engine.recommend(
                prod,
                top_k=5,
                candidate_source=src,
                external_candidates=(ext_creators if src != "synthetic_dataset" else None),
            )
            return src, [(r["influencer_id"], r["match_score"], r["candidate_source"]) for r in recs]

        with ThreadPoolExecutor(max_workers=6) as pool:
            outputs = list(pool.map(_worker, range(18)))
        self.assertEqual(len(outputs), 18)
        for src, result in outputs:
            self.assertEqual(result, seq_expected[src])


if __name__ == "__main__":
    unittest.main()
