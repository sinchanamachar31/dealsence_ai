import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.core_db import CoreBase
from backend.database.sim_db import Base
from backend.models.core_models import CreatorPromotionListing, Enterprise
from backend.models.sim_models import SimComment, SimContent, SimCreator
from backend.services.matching import category_baseline, rank_creators


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.sim_engine = create_engine("sqlite://")
        self.core_engine = create_engine("sqlite://")
        Base.metadata.create_all(bind=self.sim_engine)
        CoreBase.metadata.create_all(bind=self.core_engine)
        self.sim_db = sessionmaker(bind=self.sim_engine)()
        self.core_db = sessionmaker(bind=self.core_engine)()
        enterprise = Enterprise(company_name="Match Test Co.", industry="Food")
        self.core_db.add(enterprise)
        self.core_db.flush()

        self.creator_ids = {}
        self.add_creator(
            "reach",
            followers=1_000_000,
            engagement_rate=0.05,
            fee=25_000,
            bio=None,
        )
        self.add_creator(
            "cost",
            followers=2_500,
            engagement_rate=0.05,
            fee=50,
        )
        for number in range(12):
            self.add_creator(
                f"regular{number:02d}",
                followers=8_000 + number * 1_000,
                engagement_rate=0.05,
                fee=2_500 + number * 500,
            )
        self.add_creator(
            "spike",
            followers=10_000,
            engagement_rate=0.90,
            fee=50_000,
        )
        stale_listing_updated = (
            self.core_db.query(CreatorPromotionListing)
            .filter_by(creator_handle="@match.regular00")
            .update(
                {
                    "updated_at": (
                        datetime.now(timezone.utc).replace(tzinfo=None)
                        - timedelta(days=120)
                    )
                }
            )
        )
        self.assertEqual(stale_listing_updated, 1)
        self.core_db.commit()

    def tearDown(self):
        self.sim_db.close()
        self.core_db.close()
        self.sim_engine.dispose()
        self.core_engine.dispose()

    def add_creator(
        self,
        suffix,
        followers,
        engagement_rate,
        fee,
        bio: str | None = "Food creator",
    ):
        creator = SimCreator(
            handle=f"@match.{suffix}",
            display_name=f"Match {suffix}",
            niche="Healthy Food & Nutrition",
            bio=bio,
            follower_count=followers,
            engagement_rate=engagement_rate,
        )
        self.sim_db.add(creator)
        self.sim_db.flush()
        content = SimContent(
            creator_id=creator.id,
            content_slug=f"match-{suffix}",
            media_type="post",
            category=creator.niche,
            thumbnail_path="/test.jpg",
            caption="A thoughtful millet bowl recommendation.",
            views=max(followers, 1000),
            likes=int(max(followers, 1000) * engagement_rate),
        )
        self.sim_db.add(content)
        self.sim_db.flush()
        self.sim_db.add(
            SimComment(
                content_id=content.id,
                author_handle=f"@audience.{suffix}",
                text="Where can I get this millet bowl? Please share the link.",
            )
        )
        listing = CreatorPromotionListing(
            sim_creator_id=creator.id,
            creator_handle=creator.handle,
            creator_name=creator.display_name,
            niche=creator.niche,
            followers=followers,
            engagement_rate=engagement_rate,
            promotion_fit_score=60.0,
            recommended_fee=fee,
        )
        self.core_db.add(listing)
        self.core_db.flush()
        self.creator_ids[suffix] = creator.id

    def rank(self, objective):
        return rank_creators(
            product_name="Millet Bowl",
            category="Healthy Food & Nutrition",
            description="A convenient, nourishing meal for busy students.",
            budget=1_000,
            objective=objective,
            top_k=50,
            core_db=self.core_db,
            sim_db=self.sim_db,
        )

    @patch.dict("os.environ", {"DEALSENSE_SENTENCE_MODEL": "D:/__missing_dealsense_model__"})
    def test_objective_switch_changes_top_creator_and_reports_evidence(self):
        reach_result = self.rank("max_reach")
        cost_result = self.rank("min_cost_per_click")
        self.assertEqual(
            reach_result["results"][0]["sim_creator_id"],
            self.creator_ids["reach"],
        )
        self.assertEqual(
            cost_result["results"][0]["sim_creator_id"],
            self.creator_ids["cost"],
        )
        self.assertEqual(reach_result["embedding_engine"], "tfidf_cosine")

        by_handle = {item["creator_handle"]: item for item in reach_result["results"]}
        spike = by_handle["@match.spike"]
        self.assertEqual(spike["evidence"]["evidence_confidence"], "low")
        self.assertEqual(spike["evidence"]["anomaly_flags"][0]["type"], "engagement_z_score")
        stale = by_handle["@match.regular00"]
        self.assertEqual(stale["evidence"]["evidence_confidence"], "low")
        self.assertTrue(any("more than 30 days old" in item for item in stale["missing_evidence"]))
        self.assertNotIn("evidence_confidence", [row["factor"] for row in spike["breakdown"]])
        self.assertAlmostEqual(
            spike["match_score"],
            sum(row["contribution"] for row in spike["breakdown"]),
            places=2,
        )

    def test_category_baseline_uses_only_category_relevance(self):
        baseline = category_baseline("Healthy Food & Nutrition", 3, self.core_db)
        self.assertTrue(all(result["category_relevant"] for result in baseline["results"]))
        self.assertEqual(
            [result["rank"] for result in baseline["results"]],
            [1, 2, 3],
        )


if __name__ == "__main__":
    unittest.main()
