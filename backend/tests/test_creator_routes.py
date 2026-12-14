import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.api.creator_routes import PromotionResponse, respond_to_promotion
from backend.database.core_db import CoreBase
from backend.database.sim_db import Base
from backend.models.core_models import CreatorPromotionListing, DealPromotion, Enterprise
from backend.models.sim_models import SimActivityLog, SimCreator


class CreatorPromotionResponseTests(unittest.TestCase):
    def setUp(self):
        self.sim_engine = create_engine("sqlite://")
        self.core_engine = create_engine("sqlite://")
        Base.metadata.create_all(bind=self.sim_engine)
        CoreBase.metadata.create_all(bind=self.core_engine)
        self.sim_session = sessionmaker(bind=self.sim_engine)()
        self.core_session = sessionmaker(bind=self.core_engine)()

        creator = SimCreator(
            handle="@response.creator",
            display_name="Response Creator",
            niche="Food",
        )
        self.sim_session.add(creator)
        self.sim_session.flush()
        self.creator_id = creator.id

        enterprise = Enterprise(company_name="Response Enterprise", industry="Food")
        self.core_session.add(enterprise)
        self.core_session.flush()
        promotion = DealPromotion(
            enterprise_id=enterprise.id,
            title="Response Promotion",
            product_name="Response Product",
            category="Food",
        )
        self.core_session.add(promotion)
        self.core_session.flush()
        self.core_session.add(
            CreatorPromotionListing(
                sim_creator_id=self.creator_id,
                creator_handle=creator.handle,
                creator_name=creator.display_name,
                niche=creator.niche,
                enterprise_id=enterprise.id,
                promotion_id=promotion.id,
                promotion_status="assigned",
            )
        )
        self.core_session.commit()

    def tearDown(self):
        self.sim_session.close()
        self.core_session.close()
        self.sim_engine.dispose()
        self.core_engine.dispose()

    def test_accept_updates_listing_and_logs_once(self):
        response = respond_to_promotion(
            self.creator_id,
            PromotionResponse(response="accept"),
            self.sim_session,
            self.core_session,
        )

        self.assertEqual(response["promotion_status"], "accepted")
        self.assertFalse(response["available_for_promo"])
        self.assertEqual(
            self.sim_session.query(SimActivityLog)
            .filter_by(event_type="promotion_accepted")
            .count(),
            1,
        )

        repeated = respond_to_promotion(
            self.creator_id,
            PromotionResponse(response="accept"),
            self.sim_session,
            self.core_session,
        )
        self.assertEqual(repeated["promotion_status"], "accepted")
        self.assertEqual(
            self.sim_session.query(SimActivityLog)
            .filter_by(event_type="promotion_accepted")
            .count(),
            1,
        )
        with self.assertRaises(HTTPException) as error:
            respond_to_promotion(
                self.creator_id,
                PromotionResponse(response="decline"),
                self.sim_session,
                self.core_session,
            )
        self.assertEqual(error.exception.status_code, 409)

    def test_inactive_creator_cannot_respond_to_offer(self):
        creator = self.sim_session.get(SimCreator, self.creator_id)
        creator.is_active = False
        self.sim_session.commit()

        with self.assertRaises(HTTPException) as error:
            respond_to_promotion(
                self.creator_id,
                PromotionResponse(response="accept"),
                self.sim_session,
                self.core_session,
            )

        self.assertEqual(error.exception.status_code, 404)
        listing = self.core_session.query(CreatorPromotionListing).filter_by(
            sim_creator_id=self.creator_id
        ).one()
        self.assertEqual(listing.promotion_status, "assigned")
        self.assertEqual(self.sim_session.query(SimActivityLog).count(), 0)


if __name__ == "__main__":
    unittest.main()
