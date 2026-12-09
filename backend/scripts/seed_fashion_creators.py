"""Idempotent, additive seeder adding 20 simulated Fashion creators to dealsense_sim.db.

Preserves all existing 100 creators verbatim, adds 20 Fashion & Lifestyle creators
with `data_source = "simulated_instagram"`, audience demographics, brand collabs,
historical SimContent posts, and SimComment entries without duplicates.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.database.sim_db import SessionLocal, init_sim_db
from backend.models.sim_models import SimActivityLog, SimComment, SimContent, SimCreator

FASHION_FIRST_NAMES = [
    "Aanya", "Ishita", "Meher", "Riya", "Zoya",
    "Karan", "Reyansh", "Nandini", "Tanvi", "Aryan",
    "Suhana", "Vedant", "Khushi", "Devika", "Rohan",
    "Niharika", "Pranav", "Simran", "Aditi", "Yash",
]

FASHION_LAST_NAMES = [
    "Kapoor", "Malhotra", "Mehta", "Bhatia", "Sethi",
    "Sharma", "Kulkarni", "Joshi", "Agarwal", "Chopra",
    "Bansal", "Arora", "Tandon", "Deshmukh", "Khurana",
    "Oberoi", "Sood", "Gill", "Nanda", "Bajaj",
]

FASHION_BIOS = [
    "Minimalist capsule wardrobes, breathable linen outfits, and everyday Indian streetwear styling.",
    "Sustainable cotton kurtis, festive ethnic looks, and versatile workwear wardrobe essentials.",
    "Affordable menswear streetwear layers, sneaker styling notes, and weekend outfit lookbooks.",
    "Handloom saree draping, indie apparel labels, and classic Indo-western fashion combinations.",
    "Seasonal wardrobe edits, neutral outerwear pairings, and functional accessories for daily wear.",
]

FASHION_COLLAB_BRANDS = [
    "Fabindia", "Myntra", "Nykaa Fashion", "Westside", "Ajio",
    "Jaypore", "Snitch", "Rare Rabbit", "Zara India", "H&M India",
]

FASHION_POST_TEMPLATES = [
    (
        "reel",
        "fashion_capsule",
        "Five effortless linen outfit combinations from three timeless wardrobe staples.",
        ["Love the linen drape!", "Where is the beige trouser from?", "Saving this capsule edit for workwear."],
        ["general", "purchase_intent", "general"],
    ),
    (
        "post",
        "ethnic_wear",
        "Handloom cotton kurta styled with silver accents for comfortable festive wear.",
        ["Such a wearable festive look!", "Does this brand restock smaller sizes?", "Clean styling without overdoing it."],
        ["general", "purchase_intent", "general"],
    ),
    (
        "video",
        "streetwear_haul",
        "Honest fabric, stitching, and fit breakdown of everyday cotton shirts and streetwear jackets.",
        ["Appreciate the close-up stitching check.", "Is the fabric breathable for summer?", "Very helpful fit review!"],
        ["general", "product_question", "general"],
    ),
    (
        "reel",
        "wardrobe_essentials",
        "Three versatile apparel swaps to take casual denim and loafers from daytime errands to evening dinners.",
        ["That jacket layering works really well.", "Link for the tote bag please?", "Practical outfit inspiration!"],
        ["general", "purchase_intent", "general"],
    ),
]


def seed_fashion_creators(
    sim_db: Optional[Session] = None,
    count: int = 20,
    seed: int = 2027,
) -> Dict[str, Any]:
    """Idempotently add simulated Fashion creators without altering existing creators."""
    owns_db = sim_db is None
    if owns_db:
        init_sim_db()
        db = SessionLocal()
    else:
        db = sim_db

    try:
        existing_handles = {
            row[0].lower()
            for row in db.query(SimCreator.handle).all()
            if row and row[0]
        }
        existing_slugs = {
            row[0]
            for row in db.query(SimContent.content_slug).all()
            if row and row[0]
        }

        rng = random.Random(seed)
        added_creators = 0
        added_contents = 0
        added_comments = 0
        base_anchor = datetime(2026, 11, 20, 12, 0, 0)

        for idx in range(1, count + 1):
            handle = f"@community.fashion{idx:02d}"
            if handle.lower() in existing_handles:
                # Guarantee consistent label even if already present
                existing_obj = (
                    db.query(SimCreator)
                    .filter(SimCreator.handle == handle)
                    .first()
                )
                if existing_obj is not None and not existing_obj.data_source:
                    existing_obj.data_source = "simulated_instagram"
                continue

            first = FASHION_FIRST_NAMES[(idx - 1) % len(FASHION_FIRST_NAMES)]
            last = FASHION_LAST_NAMES[(idx - 1) % len(FASHION_LAST_NAMES)]
            bio = FASHION_BIOS[(idx - 1) % len(FASHION_BIOS)]

            # Spread across nano (<10k), micro (10k-100k), and macro (100k-250k) tiers
            if idx <= 6:
                followers = rng.randint(4500, 9500)
            elif idx <= 17:
                followers = rng.randint(15000, 88000)
            else:
                followers = rng.randint(110000, 195000)

            reported_er = round(rng.uniform(0.024, 0.068), 4)
            age_18_24 = rng.randint(28, 46)
            age_25_34 = rng.randint(32, 46)
            age_35_44 = max(6, 100 - age_18_24 - age_25_34 - 5)
            age_45_plus = max(2, 100 - age_18_24 - age_25_34 - age_35_44)

            female_pct = rng.randint(42, 82)
            male_pct = max(14, 98 - female_pct)
            other_pct = max(1, 100 - female_pct - male_pct)

            india_pct = rng.randint(74, 90)
            uae_pct = rng.randint(4, 14)
            uk_pct = max(2, 100 - india_pct - uae_pct)

            collabs = rng.sample(FASHION_COLLAB_BRANDS, k=rng.randint(1, 3))

            creator = SimCreator(
                handle=handle,
                display_name=f"{first} {last}",
                login_email=f"community.fashion{idx:02d}@example.com",
                niche="Fashion & Lifestyle",
                platform="instagram",
                bio=bio,
                avatar_url=None,
                follower_count=followers,
                engagement_rate=reported_er,
                is_demo_creator=False,
                data_source="simulated_instagram",
                audience_age={
                    "18-24": age_18_24,
                    "25-34": age_25_34,
                    "35-44": age_35_44,
                    "45+": age_45_plus,
                },
                audience_gender_distribution={
                    "female": female_pct,
                    "male": male_pct,
                    "other": other_pct,
                },
                audience_location={
                    "India": india_pct,
                    "UAE": uae_pct,
                    "UK": uk_pct,
                },
                previous_brand_collaborations=collabs,
            )
            db.add(creator)
            db.flush()
            existing_handles.add(handle.lower())
            added_creators += 1

            num_posts = rng.randint(3, 4)
            base_post_interactions = max(60, int(round(followers * reported_er)))
            for p_idx in range(1, num_posts + 1):
                tpl = FASHION_POST_TEMPLATES[(idx + p_idx - 2) % len(FASHION_POST_TEMPLATES)]
                media_type, category, caption, comment_texts, comment_intents = tpl
                content_slug = f"fashion_sim_{idx:02d}_{p_idx:02d}_{category}"
                if content_slug in existing_slugs:
                    continue

                var_mult = rng.uniform(0.68, 1.38)
                interactions = max(35, int(round(base_post_interactions * var_mult)))
                comments_n = len(comment_texts)
                likes = max(20, interactions - comments_n)
                views = max(likes * 4, int(round(followers * rng.uniform(0.14, 0.36))))

                content = SimContent(
                    creator_id=creator.id,
                    content_slug=content_slug,
                    media_type=media_type,
                    category=category,
                    thumbnail_path=f"/static/media/thumbnails/{content_slug}.jpg",
                    video_path=(
                        f"/static/media/reels/{content_slug}.mp4"
                        if media_type in ("reel", "video")
                        else None
                    ),
                    caption=caption,
                    views=views,
                    likes=likes,
                    comments_count=comments_n,
                    posted_at=base_anchor - timedelta(days=(num_posts - p_idx) * 6 + idx % 4),
                )
                db.add(content)
                db.flush()
                existing_slugs.add(content_slug)
                added_contents += 1

                for c_num, (c_text, c_intent) in enumerate(
                    zip(comment_texts, comment_intents), start=1
                ):
                    db.add(
                        SimComment(
                            content_id=content.id,
                            author_handle=f"@stylefollower_{idx:02d}_{p_idx}_{c_num}",
                            text=c_text,
                            intent_label=c_intent,
                        )
                    )
                    added_comments += 1

        if added_creators > 0:
            db.add(
                SimActivityLog(
                    event_type="fashion_seed_completed",
                    description=(
                        f"Added {added_creators} simulated Fashion creators "
                        f"(data_source=simulated_instagram) with {added_contents} posts."
                    ),
                )
            )
        db.commit()

        return {
            "added_creators": added_creators,
            "added_contents": added_contents,
            "added_comments": added_comments,
            "total_creators": db.query(SimCreator).count(),
            "fashion_creators": db.query(SimCreator)
            .filter(SimCreator.niche == "Fashion & Lifestyle")
            .count(),
        }
    finally:
        if owns_db:
            db.close()


if __name__ == "__main__":
    import json

    print(json.dumps(seed_fashion_creators()))
