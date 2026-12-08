import json
import re
from datetime import datetime, timedelta, timezone
from typing import Protocol, cast

from backend.api.internal_bridge import recompute_creator_scores, sync_comments
from backend.database.core_db import CoreBase, CoreSessionLocal, core_engine
from backend.database.sim_db import Base, SessionLocal, engine
from backend.models.core_models import CreatorPromotionListing, DealPromotion, Enterprise
from backend.models.sim_models import SimComment, SimContent, SimCreator


NICHES = [
    {
        "name": "Healthy Food & Nutrition",
        "slug": "food",
        "thumbnail": "food_demo_01_ragi_bowl.jpg",
        "enterprise": "Demo Foods Co.",
        "industry": "Food & Beverage",
        "product": "Everyday Millet Bowl",
        "title": "Millet Bowl Launch",
    },
    {
        "name": "Clean Skincare & Beauty",
        "slug": "beauty",
        "thumbnail": "beauty_demo_01_gentle_cleanser_review.jpg",
        "enterprise": "Demo Beauty Lab",
        "industry": "Personal Care",
        "product": "Gentle Daily Cleanser",
        "title": "Cleanser Review Campaign",
    },
    {
        "name": "Home Fitness & Strength",
        "slug": "fitness",
        "thumbnail": "fitness_demo_01_desk_mobility_flow.jpg",
        "enterprise": "Demo Foods Co.",
        "industry": "Food & Beverage",
        "product": "Everyday Resistance Band",
        "title": "At-Home Movement Campaign",
    },
    {
        "name": "Tech & Student Productivity",
        "slug": "tech",
        "thumbnail": "tech_demo_01_budget_desk_lamp.jpg",
        "enterprise": "Demo Beauty Lab",
        "industry": "Personal Care",
        "product": "Focus Desk Lamp",
        "title": "Study Desk Essentials",
    },
    {
        "name": "Sustainable Home & Decor",
        "slug": "home",
        "thumbnail": "home_demo_01_brass_lamp_corner.jpg",
        "enterprise": "Demo Everyday Goods",
        "industry": "Home & Lifestyle",
        "product": "Reclaimed Brass Table Lamp",
        "title": "Thoughtful Home Refresh",
    },
]


class MutableSeedListing(Protocol):
    recommended_fee: float
    updated_at: datetime


COMMENTS = [
    "Where can I get this? Please share the link.",
    "Could you share more details about how you use this?",
    "This is helpful, thanks for the thoughtful recommendation.",
]

ENTERPRISES = [
    ("Demo Foods Co.", "Food & Beverage", 75000.0),
    ("Demo Beauty Lab", "Personal Care", 65000.0),
    ("Demo Everyday Goods", "Home & Lifestyle", 50000.0),
]


def seed_creators(sim_db):
    for niche in NICHES:
        for creator_number in range(1, 9):
            creator_slug = f"{niche['slug']}{creator_number:02d}"
            handle = f"@seed.{creator_slug}"
            follower_count = 5000 + creator_number * 1250
            bio = f"Demo creator sharing practical ideas about {niche['name'].lower()}."
            views = 1200 + creator_number * 275
            likes = int(views * (0.04 + creator_number * 0.001))

            if creator_slug == "food01":
                follower_count = 1_000_000
                bio = None
                views, likes = 1_000_000, 50_000
            elif creator_slug == "food02":
                follower_count = 2_500
                views, likes = 1_500, 120
            elif creator_slug == "fitness07":
                views, likes = 300_000, 270_000
            elif creator_slug == "beauty03":
                bio = None

            creator = (
                sim_db.query(SimCreator)
                .filter(SimCreator.handle == handle)
                .first()
            )
            if creator is None:
                creator = SimCreator(
                    handle=handle,
                    display_name=f"{niche['slug'].title()} Creator {creator_number:02d}",
                    login_email=f"{creator_slug}@example.com",
                    niche=niche["name"],
                    platform="social",
                    bio=bio,
                    follower_count=follower_count,
                    engagement_rate=0.0,
                    is_demo_creator=False,
                )
                sim_db.add(creator)
                sim_db.flush()
            else:
                creator.display_name = f"{niche['slug'].title()} Creator {creator_number:02d}"
                creator.niche = niche["name"]
                creator.platform = "social"
                creator.bio = bio
                creator.follower_count = follower_count

            content_slug = f"phase0_{creator_slug}_post"
            content = (
                sim_db.query(SimContent)
                .filter(SimContent.content_slug == content_slug)
                .first()
            )
            if content is None:
                content = SimContent(
                    creator_id=creator.id,
                    content_slug=content_slug,
                    media_type="post",
                    category=niche["name"],
                    thumbnail_path=f"/static/media/thumbnails/{niche['thumbnail']}",
                    caption=f"A practical recommendation for {niche['name'].lower()}.",
                    views=views,
                    likes=likes,
                    comments_count=0,
                )
                sim_db.add(content)
                sim_db.flush()
            elif content.creator_id != creator.id:
                raise ValueError(f"Seed content slug is already in use: {content_slug}")
            else:
                content.category = niche["name"]
                content.caption = f"A practical recommendation for {niche['name'].lower()}."
                content.views = views
                content.likes = likes

            for comment_number, text in enumerate(COMMENTS, start=1):
                author_handle = f"@audience.{creator_slug}.{comment_number}"
                comment_exists = (
                    sim_db.query(SimComment.id)
                    .filter(
                        SimComment.content_id == content.id,
                        SimComment.author_handle == author_handle,
                        SimComment.text == text,
                    )
                    .first()
                )
                if comment_exists is None:
                    sim_db.add(
                        SimComment(
                            content_id=content.id,
                            author_handle=author_handle,
                            text=text,
                        )
                    )


def seed_enterprises_and_promotions(core_db):
    enterprises_by_name = {}
    for company_name, industry, monthly_budget in ENTERPRISES:
        enterprise = (
            core_db.query(Enterprise)
            .filter(Enterprise.company_name == company_name)
            .first()
        )
        if enterprise is None:
            target_categories = ",".join(
                niche["name"]
                for niche in NICHES
                if niche["enterprise"] == company_name
            )
            enterprise = Enterprise(
                company_name=company_name,
                industry=industry,
                target_categories=target_categories,
                monthly_budget=monthly_budget,
                contact_email=f"partnerships@{re.sub(r'[^a-z]+', '', company_name.lower())}.example.com",
            )
            core_db.add(enterprise)
            core_db.flush()
        enterprises_by_name[company_name] = enterprise

    for niche in NICHES:
        enterprise = enterprises_by_name[niche["enterprise"]]
        promotion = (
            core_db.query(DealPromotion)
            .filter(
                DealPromotion.enterprise_id == enterprise.id,
                DealPromotion.title == niche["title"],
            )
            .first()
        )
        if promotion is None:
            core_db.add(
                DealPromotion(
                    enterprise_id=enterprise.id,
                    title=niche["title"],
                    product_name=niche["product"],
                    category=niche["name"],
                    compensation_model="hybrid",
                    flat_fee=2500.0,
                    commission_pct=10.0,
                    min_demand_score=0.0,
                    status="active",
                )
            )


def main():
    Base.metadata.create_all(bind=engine)
    CoreBase.metadata.create_all(bind=core_engine)

    sim_db = SessionLocal()
    core_db = CoreSessionLocal()
    try:
        seed_creators(sim_db)
        sim_db.commit()
        seed_enterprises_and_promotions(core_db)
        core_db.commit()

        sync_result = sync_comments(sim_db, core_db)
        recompute_result = recompute_creator_scores(sim_db, core_db)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        for creator_slug, age_days in (("beauty03", 120), ("tech04", 95)):
            listing = (
                core_db.query(CreatorPromotionListing)
                .filter(CreatorPromotionListing.creator_handle == f"@seed.{creator_slug}")
                .first()
            )
            if listing is not None:
                cast(MutableSeedListing, listing).updated_at = now - timedelta(days=age_days)

        low_cost_listing = (
            core_db.query(CreatorPromotionListing)
            .filter(CreatorPromotionListing.creator_handle == "@seed.food02")
            .first()
        )
        if low_cost_listing is not None:
            cast(MutableSeedListing, low_cost_listing).recommended_fee = 50.0
        core_db.commit()
        print(
            json.dumps(
                {
                    "seeded_creators": 40,
                    "enterprises": len(ENTERPRISES),
                    "promotions": len(NICHES),
                    "sync": sync_result,
                    "recompute": recompute_result,
                },
                indent=2,
            )
        )
    except Exception:
        sim_db.rollback()
        core_db.rollback()
        raise
    finally:
        sim_db.close()
        core_db.close()


if __name__ == "__main__":
    main()
