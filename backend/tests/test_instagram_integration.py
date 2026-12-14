"""Backend and end-to-end Instagram-to-AI integration tests."""

from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from backend.database.core_db import CoreBase, get_core_db
from backend.database.sim_db import Base, get_sim_db, init_sim_db, migrate_sim_db
from backend.main import app
from backend.models import core_models  # noqa: F401
from backend.models.sim_models import SimComment, SimContent, SimCreator
from backend.scripts.demo_data import DEMO_CREATORS


def _seed_sample_instagram_creators(sim_session) -> None:
    for creator_data in DEMO_CREATORS:
        creator = SimCreator(
            handle=creator_data["handle"],
            display_name=creator_data["display_name"],
            login_email=creator_data["login_email"],
            niche=creator_data["niche"],
            platform=creator_data["platform"],
            bio=creator_data["bio"],
            avatar_url=creator_data["avatar_url"],
            follower_count=creator_data["follower_count"],
            engagement_rate=creator_data["engagement_rate"],
            is_demo_creator=True,
            audience_age=creator_data.get("audience_age"),
            audience_gender_distribution=creator_data.get("audience_gender_distribution"),
            audience_location=creator_data.get("audience_location"),
            previous_brand_collaborations=creator_data.get("previous_brand_collaborations"),
        )
        sim_session.add(creator)
        sim_session.flush()

        for item in creator_data["contents"][:3]:
            comments = item["comments"]
            content = SimContent(
                creator_id=creator.id,
                content_slug=item["content_slug"],
                media_type=item["media_type"],
                category=item["category"],
                thumbnail_path=item["thumbnail_path"],
                video_path=item["video_path"],
                caption=item["caption"],
                views=item["views"],
                likes=item["likes"],
                comments_count=len(comments),
            )
            sim_session.add(content)
            sim_session.flush()

            for comment_data in comments:
                sim_session.add(
                    SimComment(
                        content_id=content.id,
                        author_handle=comment_data["author_handle"],
                        text=comment_data["text"],
                        intent_label=comment_data["intent_label"],
                    )
                )
    sim_session.commit()


class TestInstagramMigrationAndIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        tmp_path = Path(self._tmpdir.name)

        self.sim_engine = create_engine(
            f"sqlite:///{(tmp_path / 'test_sim.db').as_posix()}",
            connect_args={"check_same_thread": False},
        )
        self.core_engine = create_engine(
            f"sqlite:///{(tmp_path / 'test_core.db').as_posix()}",
            connect_args={"check_same_thread": False},
        )

        self.SimSession = sessionmaker(autocommit=False, autoflush=False, bind=self.sim_engine)
        self.CoreSession = sessionmaker(autocommit=False, autoflush=False, bind=self.core_engine)

        init_sim_db(self.sim_engine)
        CoreBase.metadata.create_all(bind=self.core_engine)

        def override_sim_db():
            db = self.SimSession()
            try:
                yield db
            finally:
                db.close()

        def override_core_db():
            db = self.CoreSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_sim_db] = override_sim_db
        app.dependency_overrides[get_core_db] = override_core_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.client.close()
        self.sim_engine.dispose()
        self.core_engine.dispose()
        self._tmpdir.cleanup()

    def _seed(self) -> None:
        db = self.SimSession()
        try:
            _seed_sample_instagram_creators(db)
        finally:
            db.close()

    def test_safe_migration_adds_missing_columns_and_preserves_data(self) -> None:
        tmp_path = Path(self._tmpdir.name)
        legacy_engine = create_engine(
            f"sqlite:///{(tmp_path / 'legacy_sim.db').as_posix()}",
            connect_args={"check_same_thread": False},
        )
        try:
            with legacy_engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        CREATE TABLE sim_creators (
                            id INTEGER PRIMARY KEY,
                            handle VARCHAR NOT NULL UNIQUE,
                            display_name VARCHAR NOT NULL,
                            login_email VARCHAR UNIQUE,
                            niche VARCHAR NOT NULL,
                            platform VARCHAR,
                            bio TEXT,
                            avatar_url VARCHAR,
                            follower_count INTEGER,
                            engagement_rate FLOAT,
                            is_demo_creator BOOLEAN,
                            created_at DATETIME
                        )
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        INSERT INTO sim_creators (
                            id, handle, display_name, niche, platform, follower_count, engagement_rate, is_demo_creator
                        ) VALUES (
                            1, '@legacy.creator', 'Legacy Creator', 'Clean Skincare & Beauty', 'instagram', 15000, 0.045, 1
                        )
                        """
                    )
                )

            init_sim_db(legacy_engine)
            cols = {c["name"] for c in inspect(legacy_engine).get_columns("sim_creators")}
            for expected_col in (
                "audience_age",
                "audience_gender_distribution",
                "audience_location",
                "previous_brand_collaborations",
            ):
                self.assertIn(expected_col, cols)

            # Second migration pass must be an idempotent no-op.
            self.assertEqual(migrate_sim_db(legacy_engine), [])

            LegacySession = sessionmaker(bind=legacy_engine)
            db = LegacySession()
            try:
                row = db.query(SimCreator).filter(SimCreator.handle == "@legacy.creator").first()
                self.assertIsNotNone(row)
                self.assertEqual(row.display_name, "Legacy Creator")
                self.assertIsNone(row.audience_age)
            finally:
                db.close()
        finally:
            legacy_engine.dispose()

    def test_sim_creators_endpoint_includes_new_metadata_fields(self) -> None:
        self._seed()
        resp = self.client.get("/api/sim/creators?demo_only=true")
        self.assertEqual(resp.status_code, 200)
        creators = resp.json()
        self.assertEqual(len(creators), 5)
        first = creators[0]
        self.assertIn("audience_age", first)
        self.assertIn("audience_gender_distribution", first)
        self.assertIn("audience_location", first)
        self.assertIn("previous_brand_collaborations", first)
        self.assertIsInstance(first["audience_age"], dict)

    def test_instagram_health_and_adapted_creators_endpoints(self) -> None:
        self._seed()
        health = self.client.get("/api/instagram/health")
        self.assertEqual(health.status_code, 200)
        h_data = health.json()
        self.assertEqual(h_data["status"], "ok")
        self.assertEqual(h_data["instagram_creators"], 5)
        self.assertGreater(h_data["dataset_influencers"], 0)

        listed = self.client.get("/api/instagram/creators")
        self.assertEqual(listed.status_code, 200)
        l_data = listed.json()
        self.assertEqual(l_data["candidate_source"], "instagram_backend")
        self.assertEqual(l_data["count"], 5)

        meera = next(c for c in l_data["creators"] if c["instagram_handle"] == "@meera.glowlab")
        self.assertTrue(meera["influencer_id"].startswith("ig_sim_"))
        expected_meera_er = round(((meera["average_likes"] + meera["average_comments"]) / meera["followers"]) * 100.0, 2)
        self.assertAlmostEqual(meera["engagement_rate"], expected_meera_er, places=2)
        self.assertAlmostEqual(meera["reported_engagement_rate"], 4.7, places=2)
        self.assertAlmostEqual(sum(meera["audience_age"].values()), 1.0, places=3)
        self.assertTrue(meera["price_is_estimated"])
        self.assertEqual(meera["post_count"], 3)
        self.assertEqual(meera["comment_count"], 9)

        single_by_handle = self.client.get("/api/instagram/creators/meera.glowlab")
        self.assertEqual(single_by_handle.status_code, 200)
        self.assertEqual(single_by_handle.json()["instagram_handle"], "@meera.glowlab")

        single_by_id = self.client.get(f"/api/instagram/creators/{meera['external_creator_id']}")
        self.assertEqual(single_by_id.status_code, 200)
        self.assertEqual(single_by_id.json()["instagram_handle"], "@meera.glowlab")

        missing = self.client.get("/api/instagram/creators/nonexistent_handle")
        self.assertEqual(missing.status_code, 404)

    def test_instagram_creator_ai_analysis_endpoint(self) -> None:
        self._seed()
        resp = self.client.post("/api/instagram/creators/@meera.glowlab/analyze")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["creator"]["instagram_handle"], "@meera.glowlab")
        self.assertIn("trust_radar", data["profile_analysis"])
        self.assertIn("overall_audience_quality", data["audience_quality"]["scores"])

        bad_weights = self.client.post(
            "/api/instagram/creators/@meera.glowlab/analyze",
            json={"weights": {"unknown_key": 1.0}},
        )
        self.assertEqual(bad_weights.status_code, 400)

    def test_end_to_end_instagram_to_ai_recommendation_skincare_and_tech(self) -> None:
        self._seed()

        skincare_payload = {
            "product": {
                "product_name": "BarrierCalm Ceramide Moisturizer",
                "product_category": "Clean Skincare & Beauty",
                "product_description": (
                    "Gentle fragrance-free ceramide and hyaluronic barrier repair moisturizer "
                    "for sensitive skin in India."
                ),
                "brand_name": "DermPure",
                "target_customer_age": "18-34",
                "target_customer_gender": "female",
                "target_customer_interests": ["skincare", "ceramide", "barrier repair", "cleanser"],
                "target_location": "India",
                "marketing_budget": 35000,
            },
            "candidate_source": "instagram_backend",
            "top_k": 5,
        }
        skincare_resp = self.client.post("/api/instagram/recommend", json=skincare_payload)
        self.assertEqual(skincare_resp.status_code, 200)
        skincare_data = skincare_resp.json()
        self.assertEqual(skincare_data["candidate_source"], "instagram_backend")
        self.assertEqual(skincare_data["instagram_candidates_evaluated"], 5)
        self.assertEqual(skincare_data["recommendations_count"], 5)
        top_skincare = skincare_data["recommendations"][0]
        self.assertEqual(top_skincare["instagram_handle"], "@meera.glowlab")
        self.assertEqual(top_skincare["candidate_source"], "instagram_backend")
        self.assertIn("match_autopsy", top_skincare)
        self.assertIn("trust_radar", top_skincare)

        tech_payload = {
            "product": {
                "product_name": "StudyBeam USB-C Desk Lamp & Mechanical Keypad",
                "product_category": "Tech & Student Productivity",
                "product_description": (
                    "Minimal budget desk setup lamp and study workflow gear for students."
                ),
                "brand_name": "DeskCraft",
                "target_customer_age": "18-24",
                "target_customer_gender": "all",
                "target_customer_interests": ["desk setup", "study", "productivity", "keyboard"],
                "target_location": "India",
                "marketing_budget": 30000,
            },
            "candidate_source": "instagram_backend",
            "top_k": 5,
        }
        tech_resp = self.client.post("/api/instagram/recommend", json=tech_payload)
        self.assertEqual(tech_resp.status_code, 200)
        tech_data = tech_resp.json()
        self.assertEqual(tech_data["recommendations"][0]["instagram_handle"], "@kabir.desksetup")

    def test_end_to_end_combined_and_empty_instagram_modes(self) -> None:
        empty_resp = self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "Ragi Millet Breakfast Pack",
                    "product_category": "Healthy Food & Nutrition",
                    "product_description": "Clean ingredient millet breakfast pack.",
                },
                "candidate_source": "instagram_backend",
                "top_k": 5,
            },
        )
        self.assertEqual(empty_resp.status_code, 200)
        self.assertEqual(empty_resp.json()["recommendations"], [])

        self._seed()
        combined_resp = self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "Ragi Millet Breakfast Pack",
                    "product_category": "Healthy Food & Nutrition",
                    "product_description": "Wholesome ragi porridge and clean ingredient snack pack.",
                    "target_customer_interests": ["ragi", "millet", "healthy food", "recipes"],
                    "target_location": "India",
                },
                "candidate_source": "combined",
                "top_k": 20,
            },
        )
        self.assertEqual(combined_resp.status_code, 200)
        c_data = combined_resp.json()
        handles = [r["instagram_handle"].lower() for r in c_data["recommendations"]]
        self.assertEqual(len(handles), len(set(handles)))
        self.assertEqual(c_data["instagram_candidates_evaluated"], 5)
        self.assertGreater(c_data["total_candidates_evaluated"], 5)

    def test_seed_database_populates_creator_metadata_end_to_end(self) -> None:
        from unittest.mock import patch
        from backend.scripts import seed_sim_db

        with patch.object(seed_sim_db, "SessionLocal", self.SimSession):
            seed_sim_db.seed_database()

        db = self.SimSession()
        try:
            self.assertEqual(db.query(SimCreator).count(), 100)
            self.assertEqual(db.query(SimCreator).filter_by(is_demo_creator=True).count(), 5)
            sample = db.query(SimCreator).filter_by(is_demo_creator=False).first()
            self.assertIsNotNone(sample)
            self.assertIsInstance(sample.audience_age, dict)
            self.assertIsInstance(sample.audience_gender_distribution, dict)
            self.assertIsInstance(sample.audience_location, dict)
            self.assertIsInstance(sample.previous_brand_collaborations, list)
        finally:
            db.close()

        resp = self.client.get("/api/instagram/creators?limit=100")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["count"], 100)

    def test_health_lazy_does_not_load_engine_and_creators_not_truncated_at_120(self) -> None:
        from unittest.mock import patch
        from backend.services import instagram_ai_bridge

        with patch.object(instagram_ai_bridge, "_MATCHING_ENGINE", None), patch.object(
            instagram_ai_bridge, "get_matching_engine", side_effect=AssertionError("Should not load on /health")
        ):
            lazy_health = self.client.get("/api/instagram/health")
            self.assertEqual(lazy_health.status_code, 200)
            lh_data = lazy_health.json()
            self.assertEqual(lh_data["status"], "ok")
            self.assertFalse(lh_data["engine_initialized"])
            self.assertEqual(lh_data["semantic_model_status"], "lazy_unloaded")

        # Insert 130 creators (> 120) and verify recommendation & list evaluate all 130 without silent truncation
        db = self.SimSession()
        try:
            for idx in range(1, 131):
                db.add(
                    SimCreator(
                        handle=f"@bulk.creator{idx:03d}",
                        display_name=f"Bulk Creator {idx}",
                        niche="Clean Skincare & Beauty" if idx == 130 else "General Lifestyle",
                        platform="instagram",
                        bio=(
                            "Ceramide barrier serum skincare dermatologist guide."
                            if idx == 130
                            else f"Everyday lifestyle vlog {idx}"
                        ),
                        follower_count=20000 - idx,
                        engagement_rate=0.045,
                        is_demo_creator=(idx <= 5),
                    )
                )
            db.commit()
        finally:
            db.close()

        all_listed = self.client.get("/api/instagram/creators")
        self.assertEqual(all_listed.status_code, 200)
        self.assertEqual(all_listed.json()["count"], 130)

        # Verify demo_only=False selects ONLY non-demo creators (125 of 130)
        non_demo_rec = self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "BarrierCalm Serum",
                    "product_category": "Clean Skincare & Beauty",
                    "product_description": "Ceramide barrier serum for sensitive skin.",
                },
                "candidate_source": "instagram_backend",
                "demo_only": False,
                "top_k": 5,
            },
        )
        self.assertEqual(non_demo_rec.status_code, 200)
        nd_data = non_demo_rec.json()
        self.assertEqual(nd_data["instagram_candidates_evaluated"], 125)
        self.assertEqual(nd_data["recommendations"][0]["instagram_handle"], "@bulk.creator130")

    def test_full_ai_endpoints_product_compare_optimize_predict_and_errors(self) -> None:
        self._seed()

        # 1. Analyze product
        prod_resp = self.client.post(
            "/api/instagram/analyze-product",
            json={
                "product_name": "BarrierCalm Ceramide Moisturizer",
                "product_category": "Clean Skincare & Beauty",
                "product_description": "Fragrance-free ceramide serum for sensitive skin in India.",
                "marketing_budget": 45000,
            },
        )
        self.assertEqual(prod_resp.status_code, 200)
        self.assertIn("primary_influencer_niche", prod_resp.json())
        self.assertGreater(len(prod_resp.json()["extracted_keywords"]), 0)

        # 2. Analyze creator includes predicted_performance_score
        analyze_resp = self.client.post("/api/instagram/creators/ig_sim_2/analyze")
        self.assertEqual(analyze_resp.status_code, 200)
        a_data = analyze_resp.json()
        self.assertIn("predicted_performance_score", a_data)
        self.assertIn("predicted_performance_score", a_data["profile_analysis"])
        self.assertIn("anomaly_status", a_data["profile_analysis"]["trust_radar"])

        # 3. Synthetic mode + candidate_ids + strict_budget
        synth_resp = self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "Ceramide Serum",
                    "product_category": "Beauty & Skincare",
                    "product_description": "Brightening skincare serum.",
                    "marketing_budget": 50000,
                },
                "candidate_source": "synthetic_dataset",
                "candidate_ids": ["inf_1001", "inf_1002"],
                "strict_budget": True,
                "top_k": 5,
            },
        )
        self.assertEqual(synth_resp.status_code, 200)
        s_data = synth_resp.json()
        self.assertEqual(s_data["candidate_source"], "synthetic_dataset")
        self.assertTrue(
            all(r["influencer_id"] in {"inf_1001", "inf_1002"} for r in s_data["recommendations"])
        )

        # 4. Head-to-head comparison
        cmp_resp = self.client.post(
            "/api/instagram/compare",
            json={
                "creator_a": "@meera.glowlab",
                "creator_b": "@kabir.desksetup",
                "product": {
                    "product_name": "Ceramide Serum",
                    "product_category": "Clean Skincare & Beauty",
                    "product_description": "Gentle daily barrier serum for sensitive skin.",
                },
                "candidate_source": "instagram_backend",
            },
        )
        self.assertEqual(cmp_resp.status_code, 200)
        cmp_data = cmp_resp.json()
        self.assertEqual(cmp_data["candidate_source"], "instagram_backend")
        self.assertIn("comparison_verdict", cmp_data)
        self.assertGreater(cmp_data["influencer_a"]["match_score"], cmp_data["influencer_b"]["match_score"])

        # Same-creator compare -> 400; missing creator -> 404
        self.assertEqual(
            self.client.post(
                "/api/instagram/compare",
                json={
                    "creator_a": "@meera.glowlab",
                    "creator_b": "@meera.glowlab",
                    "product": {
                        "product_name": "Serum",
                        "product_category": "Beauty",
                        "product_description": "Skincare serum",
                    },
                },
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/instagram/compare",
                json={
                    "creator_a": "@meera.glowlab",
                    "creator_b": "@does_not_exist",
                    "product": {
                        "product_name": "Serum",
                        "product_category": "Beauty",
                        "product_description": "Skincare serum",
                    },
                },
            ).status_code,
            404,
        )

        # 5. Campaign Optimization (Instagram-only & combined)
        opt_resp = self.client.post(
            "/api/instagram/optimize-campaign",
            json={
                "product": {
                    "product_name": "BarrierCalm Moisturizer",
                    "product_category": "Clean Skincare & Beauty",
                    "product_description": "Gentle ceramide barrier moisturizer.",
                    "target_location": "India",
                },
                "marketing_budget": 100000,
                "preferred_influencer_count": 2,
                "min_influencers": 1,
                "max_influencers": 2,
                "candidate_source": "instagram_backend",
            },
        )
        self.assertEqual(opt_resp.status_code, 200)
        opt_data = opt_resp.json()
        self.assertEqual(opt_data["status"], "optimized")
        self.assertEqual(opt_data["candidate_source"], "instagram_backend")
        self.assertGreaterEqual(opt_data["selected_count"], 1)
        self.assertTrue(
            all(a["candidate_source"] == "instagram_backend" for a in opt_data["influencer_allocations"])
        )

        # 6. Predict campaign (Instagram creator + error cases)
        pred_resp = self.client.post(
            "/api/instagram/predict-campaign",
            json={"handle_or_id": "@meera.glowlab", "campaign_budget": 30000},
        )
        self.assertEqual(pred_resp.status_code, 200)
        p_data = pred_resp.json()
        self.assertEqual(p_data["instagram_handle"], "@meera.glowlab")
        self.assertEqual(p_data["candidate_source"], "instagram_backend")
        self.assertIn("estimated_metrics", p_data)
        self.assertIn("predicted_performance_score", p_data)

        self.assertEqual(
            self.client.post(
                "/api/instagram/predict-campaign",
                json={"handle_or_id": "@unknown_user"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                "/api/instagram/predict-campaign",
                json={"handle_or_id": "@meera.glowlab", "campaign_budget": -50},
            ).status_code,
            400,
        )

    def test_missing_null_data_fraud_and_concurrent_requests(self) -> None:
        from concurrent.futures import ThreadPoolExecutor

        db = self.SimSession()
        try:
            c1 = SimCreator(
                handle="@rich.skincare",
                display_name="Rich Skincare",
                niche="Clean Skincare & Beauty",
                platform="instagram",
                bio="Ceramide barrier routines and sunscreen tests.",
                follower_count=45000,
                engagement_rate=0.055,
                is_demo_creator=True,
                audience_age={"18-24": 40, "25-34": 45, "35-44": 15},
                audience_gender_distribution={"female": 82, "male": 15, "other": 3},
                audience_location={"India": 85, "UAE": 10, "UK": 5},
                previous_brand_collaborations=["Minimalist", "Simple Skincare"],
            )
            c2 = SimCreator(
                handle="@sparse.outlier",
                display_name="Sparse Outlier",
                niche="Clean Skincare & Beauty",
                platform="instagram",
                bio=None,
                follower_count=1000,
                engagement_rate=None,
                is_demo_creator=False,
                audience_age=None,
                audience_gender_distribution=None,
                audience_location=None,
                previous_brand_collaborations=None,
            )
            db.add_all([c1, c2])
            db.flush()
            p1 = SimContent(
                creator_id=c1.id,
                content_slug="rich_post_1",
                media_type="reel",
                category="Skincare",
                thumbnail_path="/static/t1.jpg",
                video_path="/static/v1.mp4",
                caption="Daily ceramide serum review",
                views=20000,
                likes=1800,
                comments_count=2,
            )
            p2 = SimContent(
                creator_id=c2.id,
                content_slug="sparse_post_1",
                media_type="post",
                category="Skincare",
                thumbnail_path="/static/t2.jpg",
                video_path=None,
                caption="Post",
                views=500,
                likes=5000,
                comments_count=0,
            )
            db.add_all([p1, p2])
            db.flush()
            db.add(SimComment(content_id=p1.id, author_handle="@buyer", text="Where to buy?", intent_label="purchase_intent"))
            db.commit()
        finally:
            db.close()

        sparse_resp = self.client.post("/api/instagram/creators/@sparse.outlier/analyze")
        self.assertEqual(sparse_resp.status_code, 200)
        s_json = sparse_resp.json()
        self.assertIsNone(s_json["creator"]["audience_age"])
        self.assertEqual(s_json["creator"]["previous_brand_collaborations"], [])
        self.assertIn("audience_age", s_json["creator"]["missing_fields"])
        self.assertIn("anomaly_status", s_json["profile_analysis"]["trust_radar"])

        rec_payload = {
            "product": {
                "product_name": "Ceramide Barrier Serum",
                "product_category": "Clean Skincare & Beauty",
                "product_description": "Gentle daily ceramide serum for sensitive skin in India.",
                "target_customer_interests": ["ceramide", "skincare", "serum"],
                "target_location": "India",
            },
            "candidate_source": "instagram_backend",
            "top_k": 5,
        }

        def _worker(idx: int) -> str:
            if idx % 2 == 0:
                r = self.client.post("/api/instagram/recommend", json=rec_payload)
                self.assertEqual(r.status_code, 200)
                return r.json()["recommendations"][0]["instagram_handle"]
            r = self.client.get("/api/instagram/creators")
            self.assertEqual(r.status_code, 200)
            return str(r.json()["count"])

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(_worker, range(8)))
        self.assertEqual(len(results), 8)
        self.assertEqual(results[0], "@rich.skincare")

    def test_phase1_skincare_stopwords_niche_ranking_empty_category_and_modes(self) -> None:
        from backend.services.instagram_ai_bridge import recommend_instagram_creators

        self._seed()

        # 1. Generic stopwords removed on /api/instagram/analyze-product while keeping skincare terms
        prod_resp = self.client.post(
            "/api/instagram/analyze-product",
            json={
                "product_name": "Skincare products for women",
                "product_category": "Clean Skincare & Beauty",
                "product_description": (
                    "Daily skincare products for women and men with hydration, cleansers, "
                    "moisturizers, and skin barrier items."
                ),
                "marketing_budget": 30000,
            },
        )
        self.assertEqual(prod_resp.status_code, 200)
        prod_data = prod_resp.json()
        self.assertEqual(prod_data["primary_influencer_niche"], "Beauty & Skincare")
        for generic in ("for", "and", "products", "women", "men", "daily", "items"):
            self.assertNotIn(generic, prod_data["extracted_keywords"])
        for kept in ("skincare", "hydration", "cleansers", "moisturizers", "skin", "barrier"):
            self.assertIn(kept, prod_data["extracted_keywords"])

        # 2. Skincare demo creator (@meera.glowlab) scores strongly and ranks #1 above tech/food/home
        rec_resp = self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "Skincare products for women",
                    "product_category": "Beauty & Skincare",
                    "product_description": "Hydration, cleansers, moisturizers, and skin barrier skincare products for women.",
                    "brand_name": "DermPure",
                    "marketing_budget": 25000,
                },
                "candidate_source": "instagram_backend",
                "top_k": 5,
            },
        )
        self.assertEqual(rec_resp.status_code, 200)
        rec_data = rec_resp.json()
        recs = rec_data["recommendations"]
        self.assertEqual(recs[0]["instagram_handle"], "@meera.glowlab")
        self.assertEqual(recs[0]["content_niche"], "Clean Skincare & Beauty")
        self.assertGreaterEqual(recs[0]["niche_score"], 70.0)
        for unrelated in recs[1:]:
            self.assertLess(unrelated["niche_score"], 25.0)
            self.assertGreater(recs[0]["match_score"], unrelated["match_score"])

        # 3. Empty product_category bridge fallback infers Beauty & Skincare without ValueError
        db = self.SimSession()
        try:
            fallback_res = recommend_instagram_creators(
                sim_db=db,
                product_data={
                    "product_name": "Skincare products for women",
                    "product_category": "",
                    "product_description": "Hydrating cleansers, moisturizers and skin barrier skincare products for women.",
                    "brand_name": "DermPure",
                    "marketing_budget": 25000,
                },
                candidate_source="instagram_backend",
                top_k=5,
            )
            self.assertEqual(fallback_res["category"], "Beauty & Skincare")
            self.assertEqual(fallback_res["total_candidates_evaluated"], 5)
            self.assertEqual(fallback_res["recommendations"][0]["instagram_handle"], "@meera.glowlab")

            synth_res = recommend_instagram_creators(
                sim_db=db,
                product_data={
                    "product_name": "Skincare products for women",
                    "product_category": "Beauty & Skincare",
                    "product_description": "Hydrating cleansers and moisturizers for skin barrier.",
                    "brand_name": "DermPure",
                    "marketing_budget": 25000,
                },
                candidate_source="synthetic_dataset",
                top_k=5,
            )
            comb_res = recommend_instagram_creators(
                sim_db=db,
                product_data={
                    "product_name": "Skincare products for women",
                    "product_category": "Beauty & Skincare",
                    "product_description": "Hydrating cleansers and moisturizers for skin barrier.",
                    "brand_name": "DermPure",
                    "marketing_budget": 25000,
                },
                candidate_source="combined",
                top_k=5,
            )
            self.assertEqual(synth_res["total_candidates_evaluated"], 1200)
            self.assertEqual(comb_res["total_candidates_evaluated"], 1205)
        finally:
            db.close()

    def test_phase2_er_trust_radar_calibration_completeness_and_api_compatibility(self) -> None:
        self._seed()

        # Analyze creator and recommend endpoints share cohort-calibrated Trust Radar & authoritative ER
        analyze_resp = self.client.post("/api/instagram/creators/@meera.glowlab/analyze")
        self.assertEqual(analyze_resp.status_code, 200)
        a_data = analyze_resp.json()
        meera_creator = a_data["creator"]
        meera_prof = a_data["profile_analysis"]
        expected_meera_er = round(
            ((meera_creator["average_likes"] + meera_creator["average_comments"]) / meera_creator["followers"]) * 100.0,
            2,
        )
        self.assertAlmostEqual(meera_creator["engagement_rate"], expected_meera_er, places=2)
        self.assertAlmostEqual(meera_creator["reported_engagement_rate"], 4.7, places=2)
        self.assertAlmostEqual(meera_prof["calculated_er"], expected_meera_er, places=2)
        self.assertEqual(meera_creator["data_completeness"], "high")
        self.assertEqual(meera_creator["missing_core_fields"], [])
        self.assertFalse(meera_prof["trust_radar"]["risk_level"].startswith("High Caution"))
        self.assertLess(meera_prof["trust_radar"]["anomaly_risk_score"], 55.0)
        self.assertNotIn("suspicious engagement", meera_prof["trust_radar"]["risk_level"].lower())

        rec_resp = self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "Hydrating Barrier Ceramide Cream",
                    "product_category": "Beauty & Skincare",
                    "product_description": "Hydration, cleansers, moisturizers and skin barrier care.",
                    "brand_name": "DermPure",
                    "marketing_budget": 25000,
                },
                "candidate_source": "instagram_backend",
                "top_k": 5,
            },
        )
        self.assertEqual(rec_resp.status_code, 200)
        rec_data = rec_resp.json()
        meera_rec = next(r for r in rec_data["recommendations"] if r["instagram_handle"] == "@meera.glowlab")
        self.assertAlmostEqual(meera_rec["engagement_rate"], expected_meera_er, places=2)
        self.assertEqual(
            meera_rec["trust_radar"]["anomaly_risk_score"],
            meera_prof["trust_radar"]["anomaly_risk_score"],
        )
        self.assertEqual(meera_rec["match_autopsy"]["confidence_penalty"], 0.0)
        self.assertTrue(meera_rec["price_is_estimated"])
        self.assertLessEqual(meera_rec["match_score"], 93.0)

    def test_phase3_five_categories_combined_merit_and_optimizer_quality(self) -> None:
        self._seed()

        category_expectations = [
            ("Beauty & Skincare", "Hydrating cleansers, moisturizers and skin barrier care.", "@meera.glowlab", "Clean Skincare & Beauty"),
            ("Technology & Gadgets", "Mechanical keypad, USB-C desk lamp and student coding desk setup.", "@kabir.desksetup", "Tech & Student Productivity"),
            ("Fitness & Health", "Home resistance bands, bodyweight strength and mobility mat.", "@rohan.movewell", "Home Fitness & Strength"),
            ("Food & Culinary", "Whole-grain millet recipes, clean nutrition and healthy meal prep.", "@ananya.nourish", "Healthy Food & Nutrition"),
            ("Home & Interior", "Sustainable linen baskets and minimalist eco-friendly home decor.", "@tara.earthhome", "Sustainable Home & Decor"),
        ]
        for cat, desc, expected_handle, ig_niche in category_expectations:
            resp = self.client.post(
                "/api/instagram/recommend",
                json={
                    "product": {
                        "product_name": f"Phase3 {cat} Product",
                        "product_category": cat,
                        "product_description": desc,
                        "marketing_budget": 35000,
                    },
                    "candidate_source": "instagram_backend",
                    "top_k": 5,
                },
            )
            self.assertEqual(resp.status_code, 200)
            top = resp.json()["recommendations"][0]
            self.assertEqual(top["instagram_handle"], expected_handle)
            self.assertEqual(top["content_niche"], ig_niche)

            comb = self.client.post(
                "/api/instagram/recommend",
                json={
                    "product": {
                        "product_name": f"Phase3 {cat} Product",
                        "product_category": cat,
                        "product_description": desc,
                        "marketing_budget": 35000,
                    },
                    "candidate_source": "combined",
                    "top_k": 5,
                },
            )
            self.assertEqual(comb.status_code, 200)
            self.assertIn(comb.json()["recommendations"][0]["content_niche"], {cat, ig_niche})

        # Campaign optimizer enforces budget ceiling, tier diversity, and unverified ROI disclaimer
        opt_resp = self.client.post(
            "/api/instagram/optimize-campaign",
            json={
                "product": {
                    "product_name": "Hydrating Ceramide Serum",
                    "product_category": "Beauty & Skincare",
                    "product_description": "Gentle hydration cleanser and barrier moisturizer.",
                    "marketing_budget": 45000,
                },
                "marketing_budget": 45000,
                "preferred_influencer_count": 3,
                "tier_diversity": True,
                "candidate_source": "combined",
            },
        )
        self.assertEqual(opt_resp.status_code, 200)
        opt_data = opt_resp.json()
        self.assertEqual(opt_data["status"], "optimized")
        self.assertLessEqual(opt_data["total_allocated_budget"], 45000.0)
        self.assertGreaterEqual(len(opt_data["tier_distribution"]), 2)
        self.assertEqual(
            opt_data["estimated_campaign_metrics"]["actual_roi_and_conversions"],
            "CANNOT_ACCURATELY_PREDICT",
        )
        for alloc in opt_data["influencer_allocations"]:
            self.assertIn(alloc["content_niche"], {"Beauty & Skincare", "Clean Skincare & Beauty"})

    def test_phase4_preload_cross_source_budgets_and_trust_radar_validation(self) -> None:
        from backend.services.instagram_ai_bridge import preload_ai_engine

        self._seed()

        db = self.SimSession()
        try:
            warm_stats = preload_ai_engine(preload_instagram_cache=True, sim_db=db)
            self.assertTrue(warm_stats["engine_initialized"])
            self.assertEqual(warm_stats["dataset_influencers"], 1200)
            self.assertEqual(warm_stats["warmed_external_candidates"], 5)
        finally:
            db.close()

        # Verify budget reliability across 10k (insufficient for min=2 demo creators -> min=1), 25k, 50k, 100k, and 100
        for b in (25000.0, 50000.0, 100000.0):
            resp = self.client.post(
                "/api/instagram/optimize-campaign",
                json={
                    "product": {
                        "product_name": "Hydrating Ceramide Serum",
                        "product_category": "Beauty & Skincare",
                        "product_description": "Gentle hydration cleanser and barrier moisturizer.",
                        "marketing_budget": b,
                    },
                    "marketing_budget": b,
                    "preferred_influencer_count": 3,
                    "min_influencers": 1,
                    "tier_diversity": True,
                    "candidate_source": "combined",
                },
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertEqual(data["status"], "optimized")
            self.assertLessEqual(data["total_allocated_budget"], b)
            for alt in data["alternative_combinations"]:
                self.assertLessEqual(alt["total_allocated_budget"], b)

        low_budget_resp = self.client.post(
            "/api/instagram/optimize-campaign",
            json={
                "product": {
                    "product_name": "Hydrating Ceramide Serum",
                    "product_category": "Beauty & Skincare",
                    "product_description": "Gentle hydration cleanser and barrier moisturizer.",
                    "marketing_budget": 100.0,
                },
                "marketing_budget": 100.0,
                "preferred_influencer_count": 3,
                "candidate_source": "combined",
            },
        )
        self.assertEqual(low_budget_resp.status_code, 200)
        low_data = low_budget_resp.json()
        self.assertEqual(low_data["status"], "no_feasible_combination")
        self.assertEqual(low_data["total_allocated_budget"], 0.0)
        self.assertTrue(len(low_data["warnings"]) > 0)

        # Verify Trust Radar on /analyze has no duplicate anomaly flags or contradictory warnings
        analyze_resp = self.client.post("/api/instagram/creators/@meera.glowlab/analyze")
        self.assertEqual(analyze_resp.status_code, 200)
        radar = analyze_resp.json()["profile_analysis"]["trust_radar"]
        flags = radar["anomaly_flags"]
        self.assertEqual(len(flags), len(set(flags)))
        self.assertIn("do not prove", radar["anomaly_disclaimer"].lower())

    def test_phase5_performance_intelligence_endpoints(self) -> None:
        self._seed()

        # 1. Add a 2nd post to @meera.glowlab so post-level consistency CV runs end-to-end on SimContent
        db = self.SimSession()
        try:
            meera = db.query(SimCreator).filter(SimCreator.handle == "@meera.glowlab").first()
            self.assertIsNotNone(meera)
            db.add(
                SimContent(
                    creator_id=meera.id,
                    content_slug="meera_post_2",
                    media_type="reel",
                    category="Clean Skincare",
                    thumbnail_path="/static/thumbs/meera_2.jpg",
                    video_path="/static/videos/meera_2.mp4",
                    caption="Hydrating ceramide barrier serum morning wear test",
                    views=25000,
                    likes=2600,
                    comments_count=200,
                )
            )
            db.commit()
        finally:
            db.close()

        perf_resp = self.client.post(
            "/api/instagram/creators/@meera.glowlab/performance-intelligence",
            json={
                "product": {
                    "product_name": "Hydrating Ceramide Barrier Serum",
                    "product_category": "Clean Skincare & Beauty",
                    "product_description": "Gentle ceramide hydration serum for sensitive skincare routines.",
                    "target_audience_age": "18-34",
                    "target_audience_gender": "Female",
                    "target_location": "India",
                },
                "roi_assumptions": {
                    "ctr": 0.015,
                    "conversion_rate": 0.025,
                    "average_order_value": 1200.0,
                    "profit_margin": 0.35,
                },
                "campaign_cost": 18000.0,
                "candidate_source": "instagram_backend",
            },
        )
        self.assertEqual(perf_resp.status_code, 200)
        p_data = perf_resp.json()
        self.assertEqual(p_data["instagram_handle"], "@meera.glowlab")
        self.assertEqual(p_data["candidate_source"], "instagram_backend")
        self.assertEqual(len(p_data["metrics"]), 8)
        self.assertIsNotNone(p_data["metrics"]["consistency"]["score"])
        self.assertGreaterEqual(p_data["metrics"]["consistency"]["post_count_evaluated"], 2)
        self.assertIsNotNone(p_data["metrics"]["content_relevance"]["score"])
        self.assertEqual(p_data["metrics"]["estimated_campaign_roi"]["status"], "scenario_estimated")
        self.assertEqual(p_data["metrics"]["estimated_campaign_roi"]["roi_type"], "scenario_based_roi")

        # 2. Combined pool ranking + canonical niche filtering (Instagram-only & combined) + missing ROI check
        ig_niche_resp = self.client.post(
            "/api/instagram/performance-intelligence",
            json={
                "product": {
                    "product_name": "Hydrating Ceramide Barrier Serum",
                    "product_category": "Beauty & Skincare",
                    "product_description": "Gentle ceramide hydration serum for sensitive skin.",
                },
                "candidate_source": "instagram_backend",
                "niche": "Beauty & Skincare",
                "top_n": 3,
            },
        )
        self.assertEqual(ig_niche_resp.status_code, 200)
        ig_niche_data = ig_niche_resp.json()
        self.assertEqual(ig_niche_data["candidate_source"], "instagram_backend")
        self.assertGreaterEqual(ig_niche_data["instagram_candidates_count"], 1)
        self.assertGreaterEqual(len(ig_niche_data["results"]), 1)
        self.assertEqual(ig_niche_data["results"][0]["candidate_source"], "instagram_backend")
        self.assertEqual(ig_niche_data["results"][0]["canonical_niche"], "Beauty & Skincare")
        self.assertTrue(ig_niche_data["results"][0]["metrics"]["content_relevance"]["matched_keywords"])

        pool_resp = self.client.post(
            "/api/instagram/performance-intelligence",
            json={
                "product": {
                    "product_name": "Hydrating Ceramide Barrier Serum",
                    "product_category": "Clean Skincare & Beauty",
                    "product_description": "Gentle ceramide hydration serum for sensitive skin.",
                },
                "candidate_source": "combined",
                "niche": "Beauty & Skincare",
                "top_n": 5,
            },
        )
        self.assertEqual(pool_resp.status_code, 200)
        pool_data = pool_resp.json()
        self.assertEqual(pool_data["candidate_source"], "combined")
        self.assertGreater(pool_data["total_candidates_evaluated"], 5)
        self.assertGreaterEqual(pool_data["synthetic_candidates_count"], 1)
        self.assertGreaterEqual(pool_data["instagram_candidates_count"], 1)
        self.assertEqual(pool_data["returned_count"], 5)
        scores = [r["overall_performance_score"] for r in pool_data["results"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(
            pool_data["results"][0]["metrics"]["estimated_campaign_roi"]["status"],
            "insufficient_data",
        )

        # 3. Error validation checks (404 unknown creator, 400 invalid ROI weight / negative cost)
        self.assertEqual(
            self.client.post(
                "/api/instagram/creators/@does_not_exist/performance-intelligence",
                json={"candidate_source": "instagram_backend"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                "/api/instagram/performance-intelligence",
                json={
                    "handle_or_id": "@meera.glowlab",
                    "weights": {"estimated_roi": 0.3},
                    "candidate_source": "instagram_backend",
                },
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/instagram/performance-intelligence",
                json={
                    "handle_or_id": "@meera.glowlab",
                    "campaign_cost": -250.0,
                    "candidate_source": "instagram_backend",
                },
            ).status_code,
            400,
        )

    def test_phase6_1a_fashion_coverage_and_source_isolation(self) -> None:
        from unittest.mock import patch
        from backend.scripts import seed_sim_db
        from backend.scripts.seed_fashion_creators import seed_fashion_creators

        with patch.object(seed_sim_db, "SessionLocal", self.SimSession):
            seed_sim_db.seed_database()

        db = self.SimSession()
        try:
            self.assertEqual(db.query(SimCreator).count(), 100)
            pass1 = seed_fashion_creators(sim_db=db)
            self.assertEqual(pass1["added_creators"], 20)
            self.assertEqual(pass1["total_creators"], 120)
            self.assertEqual(pass1["fashion_creators"], 20)

            # Idempotent second run adds 0 duplicates
            pass2 = seed_fashion_creators(sim_db=db)
            self.assertEqual(pass2["added_creators"], 0)
            self.assertEqual(pass2["added_contents"], 0)
            self.assertEqual(pass2["total_creators"], 120)

            # Original 5 demo + 95 background + 20 fashion verified distinct
            all_rows = db.query(SimCreator).all()
            self.assertEqual(len({r.id for r in all_rows}), 120)
            self.assertEqual(len({r.handle.lower() for r in all_rows}), 120)
            fashion_rows = [r for r in all_rows if r.niche == "Fashion & Lifestyle"]
            self.assertEqual(len(fashion_rows), 20)
            self.assertTrue(all(r.data_source == "simulated_instagram" for r in fashion_rows))
            self.assertTrue(all(not r.is_active and len(r.contents) >= 3 for r in fashion_rows))
            self.assertTrue(all(not r.handle.startswith("@community.") for r in all_rows))
        finally:
            db.close()

        # Archived fashion stays in SQLite and out of public discovery.
        listed = self.client.get("/api/instagram/creators?limit=150").json()
        self.assertEqual(listed["count"], 100)
        self.assertTrue(all(c["canonical_niche"] != "Fashion & Lifestyle" for c in listed["creators"]))
        self.assertEqual(self.client.get("/api/instagram/creators/ig_sim_101").status_code, 404)

        fashion_product = {
            "product_name": "LinenBlend Everyday Kurtis & Streetwear Capsule",
            "product_category": "Fashion & Lifestyle",
            "product_description": "Breathable cotton kurtis, streetwear outerwear, and capsule wardrobe outfits.",
            "target_customer_age": "18-34",
            "target_customer_gender": "all",
            "target_location": "India",
            "marketing_budget": 35000,
        }

        # Verify all 3 modes on /api/instagram/recommend
        for mode in ("instagram_backend", "synthetic_dataset", "combined"):
            rec_resp = self.client.post(
                "/api/instagram/recommend",
                json={"product": fashion_product, "candidate_source": mode, "top_k": 10},
            )
            self.assertEqual(rec_resp.status_code, 200)
            recs = rec_resp.json()["recommendations"]
            self.assertGreaterEqual(len(recs), 5)
            handles = [r["instagram_handle"].lower() for r in recs]
            self.assertEqual(len(handles), len(set(handles)))
            if mode == "instagram_backend":
                self.assertTrue(all(r["candidate_source"] == "instagram_backend" for r in recs))
                self.assertTrue(all(r["data_source"] == "simulated_instagram" for r in recs))
                self.assertTrue(all(r["content_niche"] != "Fashion & Lifestyle" for r in recs))
            elif mode == "synthetic_dataset":
                self.assertTrue(all(r["candidate_source"] == "synthetic_dataset" for r in recs))
                self.assertTrue(all(r["data_source"] == "synthetic" for r in recs))
            else:
                for r in recs:
                    if r["candidate_source"] == "instagram_backend":
                        self.assertEqual(r["data_source"], "simulated_instagram")
                    else:
                        self.assertEqual(r["data_source"], "synthetic")

        # Verify Fashion Performance Intelligence pool across all 3 modes + separated consistency sources
        for mode in ("instagram_backend", "synthetic_dataset", "combined"):
            perf_resp = self.client.post(
                "/api/instagram/performance-intelligence",
                json={
                    "product": fashion_product,
                    "candidate_source": mode,
                    "niche": "Fashion & Lifestyle",
                    "top_n": 10,
                    "limit": 10 if mode == "synthetic_dataset" else None,
                },
            )
            self.assertEqual(perf_resp.status_code, 200)
            pdata = perf_resp.json()
            if mode == "instagram_backend":
                self.assertEqual(pdata["results"], [])
            else:
                self.assertGreaterEqual(len(pdata["results"]), 5)
                self.assertTrue(all(r["candidate_source"] == "synthetic_dataset" for r in pdata["results"]))
            for item in pdata["results"]:
                self.assertIsNotNone(item["metrics"]["consistency"]["score"])
                if item["candidate_source"] == "instagram_backend":
                    self.assertEqual(item["data_source"], "simulated_instagram")
                    self.assertEqual(
                        item["metrics"]["consistency"]["post_history_source"],
                        "simulated_instagram_posts",
                    )
                else:
                    self.assertEqual(item["data_source"], "synthetic")
                    self.assertEqual(
                        item["metrics"]["consistency"]["post_history_source"],
                        "synthetic_post_history_v1",
                    )

        # Verify other niches (Skincare) still work cleanly
        skin_resp = self.client.post(
            "/api/instagram/recommend",
            json={
                "product": {
                    "product_name": "BarrierCalm Ceramide Moisturizer",
                    "product_category": "Clean Skincare & Beauty",
                    "product_description": "Gentle ceramide barrier hydration cleanser and moisturizer.",
                    "marketing_budget": 30000,
                },
                "candidate_source": "instagram_backend",
                "top_k": 5,
            },
        )
        self.assertEqual(skin_resp.status_code, 200)
        self.assertEqual(skin_resp.json()["recommendations"][0]["content_niche"], "Clean Skincare & Beauty")

    def test_phase6_1b_batch_parity_cache_invalidation_and_thread_safety(self) -> None:
        from concurrent.futures import ThreadPoolExecutor
        from backend.scripts.seed_fashion_creators import seed_fashion_creators
        from backend.services.instagram_ai_bridge import (
            adapt_creators_for_ai,
            build_instagram_cohort_detector,
            evaluate_performance_intelligence_pool,
            get_matching_engine,
            load_instagram_creators,
            prepare_enriched_product,
        )
        from ai_engine.intelligence.performance_intelligence import (
            analyze_influencer_performance_intelligence,
        )

        self._seed()
        db = self.SimSession()
        try:
            seed_fashion_creators(sim_db=db)
            ig_cohort = adapt_creators_for_ai(load_instagram_creators(db))
            engine = get_matching_engine()
            prod = {
                "product_name": "Ceramide Skin Barrier Serum",
                "product_category": "Beauty & Skincare",
                "product_description": "Gentle ceramide hydration cleanser and facial moisturizer.",
            }
            enriched_prod, _ = prepare_enriched_product(prod)

            # 1. Parity with product_data and without product_data on instagram_backend pool
            batch_with_prod = evaluate_performance_intelligence_pool(
                db, product_data=prod, candidate_source="instagram_backend", top_n=25
            )
            batch_no_prod = evaluate_performance_intelligence_pool(
                db, product_data=None, candidate_source="instagram_backend", top_n=25
            )
            detector = build_instagram_cohort_detector(db, preloaded_adapted=ig_cohort)
            for item in batch_with_prod["results"]:
                creator = next(c for c in ig_cohort if c["influencer_id"] == item["influencer_id"])
                ref = analyze_influencer_performance_intelligence(
                    creator,
                    product=enriched_prod,
                    matching_engine=engine,
                    cohort_influencers=ig_cohort,
                    anomaly_report=detector.analyze(creator),
                )
                self.assertEqual(item["overall_performance_score"], ref["overall_performance_score"])
                self.assertEqual(item["component_scores"], ref["component_scores"])

            for item in batch_no_prod["results"]:
                creator = next(c for c in ig_cohort if c["influencer_id"] == item["influencer_id"])
                ref = analyze_influencer_performance_intelligence(
                    creator,
                    product=None,
                    matching_engine=engine,
                    cohort_influencers=ig_cohort,
                    anomaly_report=detector.analyze(creator),
                )
                self.assertEqual(item["overall_performance_score"], ref["overall_performance_score"])
                self.assertEqual(item["component_scores"], ref["component_scores"])

            # 2. Mutating DB metrics must invalidate detector & pool caches (zero stale results)
            target = db.query(SimCreator).filter(SimCreator.handle == "@meera.glowlab").first()
            before_score = next(
                r["overall_performance_score"]
                for r in batch_with_prod["results"]
                if r["instagram_handle"] == "@meera.glowlab"
            )
            target.follower_count = 5000000
            target.engagement_rate = 0.001
            db.commit()

            after_batch = evaluate_performance_intelligence_pool(
                db, product_data=prod, candidate_source="instagram_backend", top_n=25
            )
            after_score = next(
                r["overall_performance_score"]
                for r in after_batch["results"]
                if r["instagram_handle"] == "@meera.glowlab"
            )
            self.assertNotEqual(before_score, after_score)
        finally:
            db.close()

        # 3. Concurrent HTTP calls remain thread-safe and deterministic
        def _worker(_idx: int):
            r = self.client.post(
                "/api/instagram/performance-intelligence",
                json={
                    "product": {
                        "product_name": "Ceramide Skin Barrier Serum",
                        "product_category": "Beauty & Skincare",
                        "product_description": "Gentle ceramide hydration cleanser.",
                    },
                    "candidate_source": "instagram_backend",
                    "top_n": 10,
                },
            )
            self.assertEqual(r.status_code, 200)
            return [x["influencer_id"] for x in r.json()["results"]]

        with ThreadPoolExecutor(max_workers=4) as pool:
            runs = list(pool.map(_worker, range(4)))
        for run_ids in runs[1:]:
            self.assertEqual(run_ids, runs[0])


if __name__ == "__main__":
    unittest.main()
