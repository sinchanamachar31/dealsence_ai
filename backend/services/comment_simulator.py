
import random
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy.orm import Session

from backend.models.sim_models import (
    SimContent,
    SimComment,
    SimActivityLog,
)
from backend.services.demand_scoring import (
    record_comment_signal_and_rollup,
    score_comment_text,
)


FOOD_COMMENTS = [
    "Where can I buy this ragi/millet mix? Drop the link please!",
    "How much protein per serving does this bowl have?",
    "Do you have a discount code for this pantry brand?",
    "Can you share the exact gram measurements for this recipe?",
    "Is this oil good for high-heat Indian cooking too?",
    "Where to get clean oats without added sugar? Need this!",
    "Please make a lunchbox prep version of this next week!",
    "What is the price of this pack and do they ship pan-India?",
    "Can I swap dahi with Greek yogurt or hung curd here?",
    "Stock keeps running out on this—any restock update?",
    "Loved how quick this looked, definitely trying this tomorrow morning.",
    "Does this stay fresh in the fridge for 3 days for meal prep?",
]

BEAUTY_COMMENTS = [
    "Where to buy this cleanser? Link please!",
    "Is this fragrance-free enough for sensitive skin?",
    "What is the price and is there any coupon code?",
    "Can you do a texture test for oily skin in humid weather?",
]

FITNESS_COMMENTS = [
    "Where can I order these resistance bands? Drop the link!",
    "How heavy are these dumbbells and what is the price?",
    "Can you show a beginner modification for this mobility drill?",
    "Any discount code available on this recovery gear?",
]

HOME_COMMENTS = [
    "Where to get this brass lamp or ceramic piece? Link please!",
    "What is the price and do they deliver safely without breakage?",
    "Would this size fit a small study corner or shelf?",
    "Please share the care routine to keep brass shining!",
]

TECH_COMMENTS = [
    "Link for this desk lamp / keyboard under budget please!",
    "What is the price and is it available on sale right now?",
    "Does this work smoothly with Mac and Windows both?",
    "Can you share your full study setup checklist?",
]

COMMENT_POOLS = {
    "food": FOOD_COMMENTS,
    "healthy food & nutrition": FOOD_COMMENTS,
    "nutrition": FOOD_COMMENTS,
    "beauty": BEAUTY_COMMENTS,
    "skincare": BEAUTY_COMMENTS,
    "beauty & skincare": BEAUTY_COMMENTS,
    "fitness": FITNESS_COMMENTS,
    "wellness": FITNESS_COMMENTS,
    "fitness & wellness": FITNESS_COMMENTS,
    "home": HOME_COMMENTS,
    "lifestyle": HOME_COMMENTS,
    "home & lifestyle": HOME_COMMENTS,
    "tech": TECH_COMMENTS,
    "productivity": TECH_COMMENTS,
    "tech & productivity": TECH_COMMENTS,
}

VIEWER_HANDLES = [
    "@aarav_kulkarni",
    "@meera_nair",
    "@rohan_desai",
    "@ananya_iyer",
    "@kabir_malhotra",
    "@tanya_menon",
    "@dev_patil",
    "@shruti_hegde",
    "@arjun_rao",
    "@neha_kapoor",
    "@aditya_joshi",
    "@kavya_shetty",
]


def _category_for_content(content: SimContent) -> str:
    category = (
        content.category
        or (content.creator.niche if content.creator else None)
        or "general"
    )

    return str(category).strip().lower() or "general"


def _pool_for_content(content: SimContent) -> List[str]:
    """Return comments appropriate for the content category."""

    category = _category_for_content(content)

    for key, pool in COMMENT_POOLS.items():
        if key in category:
            return pool

    # Use neutral comments for unknown categories rather than
    # generating unrelated category-specific comments.
    return [
        "Loved this post!",
        "This is really helpful.",
        "Thanks for sharing this.",
        "Can you share more details?",
        "Great content!",
        "Looking forward to more posts like this.",
    ]


def _normalize_handle(handle: Optional[str]) -> str:
    if not handle or not handle.strip():
        return random.choice(VIEWER_HANDLES)

    normalized = handle.strip()

    if len(normalized) > 100:
        raise ValueError("Author handle cannot exceed 100 characters.")

    return normalized


def _validate_comment_text(text: str) -> str:
    cleaned = text.strip()

    if not cleaned:
        raise ValueError("Comment text cannot be empty.")

    if len(cleaned) > 2000:
        raise ValueError("Comment text cannot exceed 2000 characters.")

    return cleaned


def generate_live_comment(
    sim_db: Session,
    core_db: Optional[Session] = None,
    category: Optional[str] = None,
    content_id: Optional[int] = None,
    custom_text: Optional[str] = None,
    author_handle: Optional[str] = None,
) -> Optional[dict]:
    """
    Generate and save a comment for a matching post.

    If a content ID or category is supplied, only matching
    content is selected.
    """

    if content_id is not None and content_id <= 0:
        raise ValueError("Content ID must be a positive integer.")

    if category is not None and not category.strip():
        raise ValueError("Category cannot be empty.")

    query = sim_db.query(SimContent)

    if content_id is not None:
        query = query.filter(SimContent.id == content_id)

    elif category:
        category_clean = category.strip().lower()

        query = query.filter(
            SimContent.category.ilike(f"%{category_clean}%")
            | SimContent.content_slug.ilike(f"%{category_clean}%")
            | SimContent.caption.ilike(f"%{category_clean}%")
        )

    candidates = query.all()

    if not candidates:
        return None

    content = random.choice(candidates)

    if custom_text is not None:
        text = _validate_comment_text(custom_text)
    else:
        text = random.choice(_pool_for_content(content))

    handle = _normalize_handle(author_handle)

    comment = SimComment(
        content_id=content.id,
        author_handle=handle,
        text=text,
        intent_label="general",
        created_at=datetime.utcnow(),
    )

    try:
        sim_db.add(comment)
        sim_db.flush()

        intent_label, _, _ = score_comment_text(text)
        comment.intent_label = intent_label

        content.comments_count = (
            sim_db.query(SimComment)
            .filter(SimComment.content_id == content.id)
            .count()
        )

        sim_db.add(
            SimActivityLog(
                creator_id=content.creator_id,
                event_type="live_comment",
                description=(
                    f"{handle} commented on "
                    f"{content.content_slug}: {text}"
                ),
            )
        )

        # If a core database session is supplied, record its
        # signal before committing the simulation database.
        rollup = None

        if core_db is not None:
            rollup = record_comment_signal_and_rollup(
                sim_db,
                core_db,
                comment,
                content,
            )
        else:
            sim_db.commit()

        sim_db.refresh(comment)

        return {
            "comment_id": comment.id,
            "content_id": content.id,
            "content_slug": content.content_slug,
            "creator_id": content.creator_id,
            "category": content.category,
            "author_handle": comment.author_handle,
            "text": comment.text,
            "created_at": (
                comment.created_at.isoformat()
                if comment.created_at
                else None
            ),
            "rollup": rollup,
        }

    except Exception:
        sim_db.rollback()

        if core_db is not None:
            core_db.rollback()

        raise


def seed_realistic_food_and_feed_comments(
    sim_db: Session,
    core_db: Optional[Session] = None,
    comments_per_food_post: int = 5,
    comments_per_other_post: int = 2,
) -> dict:
    """
    Seed realistic comments across food and other content.

    Existing comments are preserved. Only the number of comments
    needed to reach the requested target is generated.
    """

    if comments_per_food_post < 0 or comments_per_other_post < 0:
        raise ValueError("Comment counts cannot be negative.")

    posts = (
        sim_db.query(SimContent)
        .order_by(SimContent.id.asc())
        .all()
    )

    added = 0
    food_posts_touched = 0

    try:
        for post in posts:
            category = _category_for_content(post)
            slug = (post.content_slug or "").lower()

            is_food = (
                "food" in category
                or "nutrition" in category
                or "food" in slug
                or "nutrition" in slug
            )

            target_count = (
                comments_per_food_post
                if is_food
                else comments_per_other_post
            )

            if is_food:
                food_posts_touched += 1

            pool = _pool_for_content(post)

            existing_count = (
                sim_db.query(SimComment)
                .filter(SimComment.content_id == post.id)
                .count()
            )

            needed = max(0, target_count - existing_count)

            for index in range(needed):
                minutes_ago = (
                    (needed - index) * random.randint(2, 18)
                )

                comment_text = random.choice(pool)
                intent_label, _, _ = score_comment_text(comment_text)

                comment = SimComment(
                    content_id=post.id,
                    author_handle=random.choice(VIEWER_HANDLES),
                    text=comment_text,
                    intent_label=intent_label,
                    created_at=(
                        datetime.utcnow()
                        - timedelta(minutes=minutes_ago)
                    ),
                )

                sim_db.add(comment)
                sim_db.flush()

                added += 1

                if core_db is not None:
                    record_comment_signal_and_rollup(
                        sim_db,
                        core_db,
                        comment,
                        post,
                    )

            post.comments_count = (
                sim_db.query(SimComment)
                .filter(SimComment.content_id == post.id)
                .count()
            )

        if core_db is None:
            sim_db.commit()

        return {
            "posts_scanned": len(posts),
            "food_posts_touched": food_posts_touched,
            "new_comments_added": added,
        }

    except Exception:
        sim_db.rollback()

        if core_db is not None:
            core_db.rollback()

        raise
