import random

from backend.database.creator_identity import approved_identities
from backend.database.creator_roster import roster_by_seed_handle
from backend.database.sim_db import SessionLocal, init_sim_db
from backend.models.sim_models import SimActivityLog, SimComment, SimContent, SimCreator, SimUsername
from backend.scripts.demo_data import DEMO_CREATORS


BACKGROUND_NICHES = {
    "Healthy Food & Nutrition": (
        "food",
        "simple recipes and thoughtful pantry finds",
    ),
    "Clean Skincare & Beauty": (
        "beauty",
        "gentle skincare routines and ingredient notes",
    ),
    "Home Fitness & Strength": (
        "fitness",
        "mobility, home workouts, and recovery gear",
    ),
    "Tech & Student Productivity": (
        "tech",
        "budget desk setups and practical study tools",
    ),
    "Sustainable Home & Decor": (
        "home",
        "secondhand finds and lower-waste home styling",
    ),
}

BACKGROUND_COLLAB_BRANDS = {
    "Healthy Food & Nutrition": ["Yoga Bar", "Whole Truth Foods", "Slurrp Farm", "Farmley"],
    "Clean Skincare & Beauty": ["Minimalist", "Simple Skincare", "Plum", "Dot & Key"],
    "Home Fitness & Strength": ["Boldfit", "Decathlon India", "MuscleBlaze", "Cult.fit"],
    "Tech & Student Productivity": ["Keychron", "BenQ", "Logitech", "Notion"],
    "Sustainable Home & Decor": ["Ellementry", "Bare Necessities", "Fabindia", "Nicobar"],
}

FIRST_NAMES = [
    "Aarav", "Aditi", "Aisha", "Arjun", "Dev", "Diya", "Ira", "Ishaan",
    "Kabir", "Kavya", "Kiran", "Maya", "Neel", "Nisha", "Priya", "Rhea",
    "Samar", "Sana", "Tara", "Vihaan",
]

LAST_NAMES = [
    "Bhat", "Chandra", "Das", "Desai", "Ghosh", "Iyer", "Jain", "Kapoor",
    "Khanna", "Menon", "Nair", "Patel", "Rao", "Reddy", "Saxena", "Shah",
    "Singh", "Suri", "Verma", "Wadhwa",
]


def seed_database():
    db = SessionLocal()
    try:
        if db.query(SimCreator).count() > 0:
            print("Database already seeded")
            return

        roster = roster_by_seed_handle()
        approved = approved_identities()
        for creator_data in DEMO_CREATORS:
            identity = roster[creator_data["handle"]]
            public = approved[identity.creator_id]
            creator = SimCreator(
                id=identity.creator_id,
                handle=public.handle,
                display_name=public.display_name,
                login_email=creator_data["login_email"],
                niche=creator_data["niche"],
                platform=creator_data["platform"],
                bio=public.bio,
                avatar_url=creator_data["avatar_url"],
                follower_count=creator_data["follower_count"],
                engagement_rate=creator_data["engagement_rate"],
                is_demo_creator=True,
                is_active=True,
                spotlight_order=identity.spotlight_order,
                audience_age=creator_data.get("audience_age"),
                audience_gender_distribution=creator_data.get("audience_gender_distribution"),
                audience_location=creator_data.get("audience_location"),
                previous_brand_collaborations=creator_data.get("previous_brand_collaborations"),
            )
            db.add(creator)
            db.flush()
            db.add_all(SimUsername(username_key=key, creator_id=cid, canonical=canonical, provenance=source)
                       for key, cid, canonical, source in public.claims(identity))

            for item in creator_data["contents"]:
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
                db.add(content)
                db.flush()

                for comment_data in comments:
                    db.add(
                        SimComment(
                            content_id=content.id,
                            author_handle=comment_data["author_handle"],
                            text=comment_data["text"],
                            intent_label=comment_data["intent_label"],
                        )
                    )

        content_pools = {
            niche: [
                item
                for creator_data in DEMO_CREATORS
                if creator_data["niche"] == niche
                for item in creator_data["contents"]
            ]
            for niche in BACKGROUND_NICHES
        }
        rng = random.Random(2026)
        meta_rng = random.Random(2026)
        creator_number = 0

        for niche, (handle_prefix, _) in BACKGROUND_NICHES.items():
            brand_pool = BACKGROUND_COLLAB_BRANDS.get(niche, [])
            for niche_creator_number in range(1, 20):
                creator_number += 1
                name_index = creator_number - 1
                display_name = (
                    f"{FIRST_NAMES[name_index % len(FIRST_NAMES)]} "
                    f"{LAST_NAMES[(name_index // len(FIRST_NAMES)) % len(LAST_NAMES)]}"
                )
                identity = roster[f"@community.{handle_prefix}{niche_creator_number:02d}"]
                if (identity.full_name, identity.niche) != (display_name, niche):
                    raise ValueError("Background seed no longer matches the reviewed identities")
                age_18_24 = meta_rng.randint(24, 46)
                age_25_34 = meta_rng.randint(32, 48)
                age_35_44 = max(6, 100 - age_18_24 - age_25_34 - 4)
                age_45_plus = max(2, 100 - age_18_24 - age_25_34 - age_35_44)
                female_pct = meta_rng.randint(25, 80)
                male_pct = max(15, 97 - female_pct)
                other_pct = max(1, 100 - female_pct - male_pct)
                india_pct = meta_rng.randint(72, 90)
                uae_pct = meta_rng.randint(4, 12)
                uk_pct = max(2, 100 - india_pct - uae_pct)
                collabs = meta_rng.sample(brand_pool, k=min(2, len(brand_pool))) if meta_rng.random() > 0.25 else []
                public = approved[identity.creator_id]
                creator = SimCreator(
                    id=identity.creator_id,
                    handle=public.handle,
                    previous_handle=identity.previous_handle,
                    display_name=public.display_name,
                    login_email=f"community.{handle_prefix}{niche_creator_number:02d}@example.com",
                    niche=niche,
                    platform="instagram",
                    bio=public.bio,
                    avatar_url=None,
                    follower_count=rng.randint(1200, 48000),
                    engagement_rate=round(rng.uniform(0.025, 0.085), 4),
                    is_demo_creator=False,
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
                db.add_all(SimUsername(username_key=key, creator_id=cid, canonical=canonical, provenance=source)
                           for key, cid, canonical, source in public.claims(identity))

                pool = content_pools[niche]
                for content_number, source_item in enumerate(
                    rng.sample(pool, rng.randint(2, 3)),
                    start=1,
                ):
                    content_slug = (
                        f"background_{creator_number:03d}_{content_number:02d}_"
                        f"{source_item['content_slug']}"
                    )
                    views = max(
                        300,
                        int(source_item["views"] * rng.uniform(0.08, 0.55)),
                    )
                    comment_data_list = rng.sample(
                        source_item["comments"],
                        rng.randint(2, 3),
                    )
                    content = SimContent(
                        creator_id=creator.id,
                        content_slug=content_slug,
                        media_type=source_item["media_type"],
                        category=source_item["category"],
                        thumbnail_path=source_item["thumbnail_path"],
                        video_path=source_item["video_path"],
                        caption=source_item["caption"],
                        views=views,
                        likes=max(1, int(views * rng.uniform(0.035, 0.11))),
                        comments_count=len(comment_data_list),
                    )
                    db.add(content)
                    db.flush()

                    for comment_data in comment_data_list:
                        db.add(
                            SimComment(
                                content_id=content.id,
                                author_handle=comment_data["author_handle"],
                                text=comment_data["text"],
                                intent_label=comment_data["intent_label"],
                            )
                        )

        db.add(
            SimActivityLog(
                event_type="seed_completed",
                description=(
                    "Seeded 5 demo creators and 95 background creators with "
                    "content and comments."
                ),
            )
        )
        db.commit()

        demo_creator_count = (
            db.query(SimCreator).filter_by(is_demo_creator=True).count()
        )
        total_creator_count = db.query(SimCreator).count()
        total_content_count = db.query(SimContent).count()
        total_comment_count = db.query(SimComment).count()
        print(f"Demo creators: {demo_creator_count}")
        print(f"Total creators: {total_creator_count}")
        print(f"Total contents: {total_content_count}")
        print(f"Total comments: {total_comment_count}")
    finally:
        db.close()


if __name__ == "__main__":
    init_sim_db()
    seed_database()
